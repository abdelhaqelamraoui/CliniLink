"""Forwards HTTP requests to the internal services.

- Bounded timeout per attempt (UPSTREAM_TIMEOUT_SECONDS, 2 s by default).
- Safe methods (GET, HEAD, OPTIONS) are retried up to UPSTREAM_MAX_RETRIES times on timeouts,
  connection errors and 502/503/504, with exponential backoff and jitter. Other methods are never
  retried by the gateway: the client retries them with its Idempotency-Key.
- When no answer arrives, the client gets a Problem Details 502, 503 or 504.
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
from typing import Any

import httpx
from starlette.requests import HTTPConnection, Request
from starlette.responses import Response

from app.config import Settings
from app.correlation import HEADER_NAME
from app.problems import GatewayError
from app.routing import Service, service_base_url

logger = logging.getLogger(__name__)

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
RETRYABLE_STATUSES = frozenset({502, 503, 504})

# Hop-by-hop headers (RFC 9110 section 7.6.1) are never forwarded, in either direction.
HOP_BY_HOP_HEADERS = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "proxy-connection",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
    }
)
# Set again by the gateway or by httpx for the new connection.
_REQUEST_HEADERS_REPLACED = frozenset(
    {
        "host",
        "content-length",
        HEADER_NAME.lower(),
        "x-forwarded-for",
        "x-forwarded-proto",
        "x-forwarded-host",
    }
)
# The caller's identity, set by the gateway from a validated token (never taken from the client).
USER_ID_HEADER = "X-User-Id"
USER_ROLES_HEADER = "X-User-Roles"
_IDENTITY_HEADERS = frozenset({USER_ID_HEADER.lower(), USER_ROLES_HEADER.lower()})
_ROLE_NAME = re.compile(r"[A-Za-z0-9_.:-]+")
# httpx already decoded the body, and the length is recomputed.
_RESPONSE_HEADERS_DROPPED = frozenset({"content-length", "content-encoding"})


def client_ip(connection: HTTPConnection) -> str:
    return connection.client.host if connection.client else "unknown"


def identity_headers(claims: dict[str, Any] | None) -> list[tuple[str, str]]:
    """X-User-Id (token subject) and X-User-Roles (Keycloak realm roles, comma-separated) for a
    validated token; nothing for an anonymous caller. Services that do not check the token
    themselves (notification-service) rely on these headers."""
    if not claims:
        return []
    realm_access = claims.get("realm_access")
    raw_roles = realm_access.get("roles", []) if isinstance(realm_access, dict) else []
    roles = sorted(
        {role for role in raw_roles if isinstance(role, str) and _ROLE_NAME.fullmatch(role)}
    )
    return [(USER_ID_HEADER, str(claims["sub"])), (USER_ROLES_HEADER, ",".join(roles))]


def forward_headers(
    request: Request,
    correlation_id: str,
    *,
    drop_authorization: bool = False,
    claims: dict[str, Any] | None = None,
) -> list[tuple[str, str]]:
    """The client's headers for the service. The token is forwarded: services validate it too.
    Identity headers sent by the client are always dropped and set again from ``claims``."""
    headers = [
        (name, value)
        for name, value in request.headers.items()
        if name not in HOP_BY_HOP_HEADERS
        and name not in _REQUEST_HEADERS_REPLACED
        and name not in _IDENTITY_HEADERS
        and not (drop_authorization and name == "authorization")
    ]
    previous = request.headers.get("x-forwarded-for")
    ip = client_ip(request)
    headers += [
        (HEADER_NAME, correlation_id),
        ("X-Forwarded-For", f"{previous}, {ip}" if previous else ip),
        ("X-Forwarded-Proto", request.headers.get("x-forwarded-proto", request.url.scheme)),
        (
            "X-Forwarded-Host",
            request.headers.get("x-forwarded-host", request.headers.get("host", "")),
        ),
    ]
    headers += identity_headers(claims)
    return headers


def upstream_url(settings: Settings, service: Service, path: str, query: str) -> httpx.URL:
    base = httpx.URL(service_base_url(settings, service))
    return base.copy_with(path=base.path.rstrip("/") + path, query=query.encode() or None)


class UpstreamClient:
    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._settings = settings
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.upstream_timeout_seconds),
            follow_redirects=False,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def forward(
        self,
        request: Request,
        *,
        service: Service,
        path: str,
        body: bytes,
        correlation_id: str,
        drop_authorization: bool = False,
        claims: dict[str, Any] | None = None,
    ) -> Response:
        method = request.method.upper()
        url = upstream_url(self._settings, service, path, request.url.query)
        headers = forward_headers(
            request, correlation_id, drop_authorization=drop_authorization, claims=claims
        )

        attempts = 1 + (self._settings.upstream_max_retries if method in SAFE_METHODS else 0)
        error: GatewayError | None = None
        for attempt in range(attempts):
            if attempt:
                await asyncio.sleep(self._backoff(attempt))
            try:
                upstream = await self._client.request(method, url, headers=headers, content=body)
            except httpx.TimeoutException:
                error = GatewayError(
                    504, "GATEWAY_TIMEOUT", f"{service} did not answer in time. Try again later."
                )
            except httpx.ConnectError:
                error = GatewayError(
                    503, "SERVICE_UNAVAILABLE", f"{service} is unavailable. Try again later."
                )
            except httpx.TransportError:
                error = GatewayError(502, "BAD_GATEWAY", f"{service} returned an invalid response.")
            else:
                if upstream.status_code in RETRYABLE_STATUSES and attempt + 1 < attempts:
                    logger.warning(
                        "upstream answered %d, retrying",
                        upstream.status_code,
                        extra={"fields": {"service": str(service), "attempt": attempt + 1}},
                    )
                    continue
                # The service's own answer (including its own 502/503/504 Problem Details).
                return self._to_response(upstream)
            logger.warning(
                "upstream call failed: %s",
                error.code,
                extra={"fields": {"service": str(service), "attempt": attempt + 1}},
            )
        assert error is not None
        raise error

    def _backoff(self, attempt: int) -> float:
        base = self._settings.upstream_retry_backoff_seconds
        return base * (2 ** (attempt - 1)) + random.uniform(0, base)

    @staticmethod
    def _to_response(upstream: httpx.Response) -> Response:
        response = Response(content=upstream.content, status_code=upstream.status_code)
        for name, value in upstream.headers.multi_items():
            lowered = name.lower()
            if lowered in HOP_BY_HOP_HEADERS or lowered in _RESPONSE_HEADERS_DROPPED:
                continue
            if lowered == HEADER_NAME.lower():
                continue  # the gateway's own id is set by the correlation middleware
            response.headers.append(name, value)
        return response
