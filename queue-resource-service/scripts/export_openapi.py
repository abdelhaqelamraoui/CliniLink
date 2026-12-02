"""Writes contracts/openapi.yaml from the running code. tests/test_contracts.py fails when they differ.
Run in the test image:
  docker compose -f compose.test.yaml run --rm --no-deps -v "$PWD/contracts:/app/contracts" tests \
    python -m scripts.export_openapi"""
from pathlib import Path

import yaml

from app.main import app

OUT = Path(__file__).resolve().parent.parent / "contracts" / "openapi.yaml"


def render() -> str:
    return yaml.safe_dump(app.openapi(), sort_keys=False, allow_unicode=True, width=120)


if __name__ == "__main__":
    OUT.write_text(render())
    print(f"Wrote {OUT}")
