"""Manual Authorization Code + PKCE (S256) flow against the clinilink realm.

  docker compose -f infra/docker-compose.yml run --rm dev-tools python scripts/pkce_flow.py

The script prints a login URL. Open it in your browser, sign in, and paste back the full URL
the browser ends on (http://localhost:5173/callback?code=...; the page itself will not load,
that is expected). The script then exchanges the code, and checks code reuse and
refresh-token rotation.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

BACKCHANNEL = os.environ.get("KEYCLOAK_URL", "http://keycloak:8080")
PUBLIC = os.environ.get("KEYCLOAK_PUBLIC_URL", "http://localhost:8080")
REALM_PATH = "/realms/clinilink/protocol/openid-connect"
CLIENT_ID = "clinilink-web"
REDIRECT_URI = "http://localhost:5173/callback"

failures = 0


def report(ok: bool, label: str, detail: object = "") -> None:
    global failures
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + ("" if ok or not detail else f"   ({detail})"))


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def post_token(form: dict[str, str]) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(
        f"{BACKCHANNEL}{REALM_PATH}/token",
        data=urllib.parse.urlencode(form).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"{}")


def claims(token: str) -> dict[str, Any]:
    part = token.split(".")[1]
    part += "=" * (-len(part) % 4)
    decoded: dict[str, Any] = json.loads(base64.urlsafe_b64decode(part))
    return decoded


def main() -> int:
    verifier = b64url(secrets.token_bytes(48))
    challenge = b64url(hashlib.sha256(verifier.encode()).digest())
    state, nonce = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
    url = f"{PUBLIC}{REALM_PATH}/auth?" + urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "scope": "openid",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    print("1) Open this URL in your browser and sign in (e.g. patient@clinilink.test):\n")
    print(url, "\n")
    redirected = input("2) Paste the full URL the browser ended on, then press Enter:\n> ").strip()

    query = urllib.parse.parse_qs(urllib.parse.urlparse(redirected).query)
    report("error" not in query, "no error parameter in the redirect", query.get("error"))
    report(query.get("state") == [state], "state matches")
    code = (query.get("code") or [""])[0]
    report(bool(code), "authorization code present")
    if not code:
        return 1

    exchange = {
        "grant_type": "authorization_code",
        "client_id": CLIENT_ID,
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "code_verifier": verifier,
    }
    status, tokens = post_token(exchange)
    report(status == 200, "code + code_verifier exchanged for tokens", status)
    if status != 200:
        return 1
    access = claims(tokens["access_token"])
    print(f"      access token expires_in={tokens['expires_in']}s, refresh_expires_in={tokens.get('refresh_expires_in')}s")
    report(access.get("iss") == f"{PUBLIC}/realms/clinilink", "iss is the public issuer", access.get("iss"))
    report("clinilink-api" in ([access["aud"]] if isinstance(access["aud"], str) else access["aud"]), "aud contains clinilink-api")
    report(bool(access.get("realm_access", {}).get("roles")), "realm_access.roles present", access.get("realm_access"))
    print(f"      sub={access.get('sub')} email={access.get('email')} roles={access.get('realm_access', {}).get('roles')}")
    report(claims(tokens["id_token"]).get("nonce") == nonce, "id_token nonce matches")

    status, body = post_token(exchange)
    report(status == 400 and body.get("error") == "invalid_grant", "authorization code cannot be reused", (status, body.get("error")))

    refresh_1 = tokens["refresh_token"]
    status, rotated = post_token({"grant_type": "refresh_token", "client_id": CLIENT_ID, "refresh_token": refresh_1})
    report(status == 200 and rotated.get("refresh_token") != refresh_1, "refresh token rotates on use", status)
    status, body = post_token({"grant_type": "refresh_token", "client_id": CLIENT_ID, "refresh_token": refresh_1})
    report(status == 400 and body.get("error") == "invalid_grant", "the OLD refresh token is rejected (reuse detection)", (status, body.get("error")))

    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else str(failures) + ' CHECK(S) FAILED'}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())