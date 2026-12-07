"""Export the FastAPI OpenAPI 3.x specification to JSON."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from unittest.mock import MagicMock

from src.interfaces.api.app import create_app
from src.interfaces.api.dependencies import Container

_DEFAULT_ENV_DEFAULTS: dict[str, str] = {
    "MS1_DATABASE_URL": "postgresql+asyncpg://clinilink:clinilink@localhost:5432/clinilink_ms1",
    "KEYCLOAK_ISSUER": "http://localhost:8080/realms/clinilink",
    "KEYCLOAK_JWKS_URL": "http://localhost:8080/realms/clinilink/protocol/openid-connect/certs",
    "KEYCLOAK_BASE_URL": "http://localhost:8080",
    "MS1_KC_ADMIN_CLIENT_SECRET": "export-only-placeholder-secret",
    "MS1_INTERNAL_API_KEY": "export-only-placeholder-internal-key-24ch",
    "POLICY_FILE": "/workspace/shared/policy/role-permissions.yaml",
    "APP_ENV": "dev",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export MS1 OpenAPI specification")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/openapi.json"),
        help="Destination JSON file path",
    )
    args = parser.parse_args(argv)

    for key, val in _DEFAULT_ENV_DEFAULTS.items():
        os.environ.setdefault(key, val)

    app = create_app(container=MagicMock(spec=Container))
    schema = app.openapi()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote OpenAPI schema to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())