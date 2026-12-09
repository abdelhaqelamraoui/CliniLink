# API Gateway

Single public entry point for the Patient Web/Mobile App, the Doctor Portal and the Back-office.
Clients reach the services only through the gateway, under `/api/v1` (REST) and `/api/v1/ws`
(WebSocket). The gateway holds no business logic: roles, ownership and business rules stay in the
services, which also receive and check the token.

Each request goes through these steps, in order:

| Step | Refusal |
|---|---|
| 1. Route: find the service for the path | `404 NOT_FOUND` |
| 2. Authentication: Keycloak JWT (signature via JWKS, issuer, audience, expiration), unless the route is public | `401 UNAUTHENTICATED` (`503 IDENTITY_PROVIDER_UNAVAILABLE` if the keys cannot be fetched) |
| 3. Rate limit: per token subject, or per client IP without a valid token | `429 RATE_LIMITED` + `Retry-After` |
| 4. Request validation: body size, `application/json` (or `+json`), well-formed JSON | `413 PAYLOAD_TOO_LARGE`, `415 UNSUPPORTED_MEDIA_TYPE`, `400 VALIDATION_FAILED` |
| 5. Forward to the service (2 s timeout; GET/HEAD/OPTIONS retried up to 2 times with backoff and jitter on timeouts, connection errors and 502/503/504) | `502 BAD_GATEWAY`, `503 SERVICE_UNAVAILABLE`, `504 GATEWAY_TIMEOUT` |

Every response carries an `X-Correlation-ID` (the client's when valid, otherwise a new UUID v4),
which is also sent to the service. Errors use RFC 7807 Problem Details with a CliniLink `code`:

```json
{
  "type": "https://clinilink.com/errors/unauthenticated",
  "title": "Unauthenticated",
  "status": 401,
  "code": "UNAUTHENTICATED",
  "detail": "An access token is required.",
  "instance": "/api/v1/appointments/42",
  "correlation_id": "6c1f2e8a-9b0d-4e7a-a3f1-2d5c8b9e0f14"
}
```

Errors produced by a service (e.g. `409 SLOT_ALREADY_BOOKED`) are passed through unchanged.

## Routes

Paths are relative to `/api/v1`. The first matching rule wins.

| Public path | Service |
|---|---|
| `/auth/**`, `/users/**`, `/admin/users/**`, `/admin/staff/**` | MS1 user-auth-service |
| `/doctors/{id}/appointments/**`, `/patients/{id}/appointments/**`, `/appointments/**` | MS3 appointment-service |
| `/doctors/{id}/ratings/**`, `/ratings/**`, `/feedback/**` | MS6 feedback-service |
| `/doctors/**`, `/facilities/**` | MS2 doctor-availability-service |
| `/patients/{id}/reports/**`, `/reports/**` | MS5 medical-records-service |
| `/queues/**`, `/resources/**`, `/ws/queues/**` | MS4 queue-resource-service |
| `/notifications/**`, `/admin/notifications/**` | MS7 notification-service |

Paths with `.`, `..` or empty segments are never forwarded.

### Public routes (no token needed)

| Method | Path |
|---|---|
| GET | `/auth/login`, `/auth/register` |
| POST | `/auth/register` |
| GET | `/doctors`, `/doctors/{id}`, `/doctors/{id}/availability`, `/doctors/{id}/slots`, `/doctors/{id}/ratings` |
| GET | `/facilities`, `/facilities/{id}` |
| GET | `/resources`, `/resources/{id}` |
| WebSocket | `/ws/queues/doctors/{id}`, `/ws/queues/resources/{id}` (anonymized live queues) |

`{id}` never matches `me`: `/doctors/me/...` is always protected. On a public route a missing or bad
token is not an error: the caller is anonymous, and a bad token is not forwarded.

### WebSocket

Browsers cannot set headers on a WebSocket, so the token may be sent as `?access_token=<jwt>`. The
gateway passes it to the service as an `Authorization` header and removes it from the URL. A refused
handshake gets the same Problem Details as HTTP (as the HTTP response of the handshake).

```js
new WebSocket(`ws://localhost:8090/api/v1/ws/queues/doctors/${doctorId}?date=2026-12-01`);
```

## Endpoints of the gateway itself

| Path | Meaning |
|---|---|
| `GET /health`, `GET /health/live` | Liveness: the process runs |
| `GET /health/ready` | Readiness: Keycloak's signing keys are loaded (503 otherwise) |

The gateway does not probe the services: each service has its own health checks.

## Run

```bash
cp .env.example .env
docker compose up -d --build          # alone: every route answers 503 (no services to reach)
# whole platform, from the repository root:
docker compose up -d --build
```

Settings are environment variables, listed with their defaults in [`.env.example`](.env.example).
The gateway needs no secrets; never commit a `.env`.

The rate limiter counts in memory: with several gateway instances, each counts on its own.

## Tests

```bash
docker build --target test -t clinilink/api-gateway:test . && docker run --rm clinilink/api-gateway:test
# or locally (Python 3.12):
pip install -r requirements-dev.txt && pytest -q
```
