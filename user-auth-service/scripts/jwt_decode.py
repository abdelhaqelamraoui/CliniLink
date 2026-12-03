"""Decodes a JWT for INSPECTION ONLY. The signature is NOT verified here.

The token is read from the environment variable TOKEN (never from the command line).

  docker compose -f infra/docker-compose.yml run --rm -e TOKEN=$tok dev-tools python scripts/jwt_decode.py
  ... python scripts/jwt_decode.py --summary
  ... python scripts/jwt_decode.py --jwks http://keycloak:8080/realms/clinilink/protocol/openid-connect/certs
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.request
from datetime import UTC, datetime
from typing import Any


def decode_part(token: str, index: int) -> dict[str, Any]:
    part = token.split(".")[index]
    part += "=" * (-len(part) % 4)
    decoded: dict[str, Any] = json.loads(base64.urlsafe_b64decode(part))
    return decoded


def utc(timestamp: object) -> str:
    return datetime.fromtimestamp(int(str(timestamp)), tz=UTC).isoformat()


def main() -> int:
    parser = argparse.ArgumentParser(description="Decode a JWT from env TOKEN (no signature check)")
    parser.add_argument("--summary", action="store_true", help="print one line only")
    parser.add_argument(
        "--jwks", help="JWKS URL: also report whether the token's kid is published there"
    )
    args = parser.parse_args()

    token = os.environ.get("TOKEN", "").strip()
    if token.count(".") != 2:
        print(
            "error: set the TOKEN environment variable to a JWT (header.payload.signature)",
            file=sys.stderr,
        )
        return 1

    header = decode_part(token, 0)
    payload = decode_part(token, 1)
    expires_in = int(payload.get("exp", 0)) - int(time.time())
    roles = payload.get("realm_access", {}).get("roles", [])

    if args.summary:
        print(
            f"{payload.get('preferred_username', payload.get('azp'))} | sub={payload.get('sub')} | "
            f"roles={roles} | aud={payload.get('aud')} | iss={payload.get('iss')} | "
            f"expires_in={expires_in}s"
        )
    else:
        print("# header")
        print(json.dumps(header, indent=2))
        print("# payload")
        print(json.dumps(payload, indent=2))
        print("# derived")
        print(f"iat (UTC)  : {utc(payload['iat'])}")
        print(f"exp (UTC)  : {utc(payload['exp'])}")
        print(f"lifetime   : {int(payload['exp']) - int(payload['iat'])} s")
        print(f"expires_in : {expires_in} s {'(EXPIRED)' if expires_in <= 0 else ''}")
        print("signature  : NOT verified by this tool")

    if args.jwks:
        with urllib.request.urlopen(args.jwks, timeout=10) as response:
            keys = json.loads(response.read())["keys"]
        match = [key for key in keys if key.get("kid") == header.get("kid")]
        print(
            f"jwks       : kid {header.get('kid')} {'FOUND' if match else 'NOT FOUND'} "
            f"(alg={match[0].get('alg') if match else '-'}, use={match[0].get('use') if match else '-'})"
        )
        return 0 if match else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
