"""Validates published envelopes against shared/events/schemas (the event contracts)."""

import json
from pathlib import Path

import pytest

SCHEMAS = Path(__file__).resolve().parents[2] / "shared" / "events" / "schemas"


def validate(routing_key: str, envelope: dict) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    referencing = pytest.importorskip("referencing")
    if not SCHEMAS.is_dir():
        pytest.skip("shared/events/schemas is not available")
    resources = []
    target = None
    for path in SCHEMAS.rglob("*.schema.json"):
        schema = json.loads(path.read_text())
        resources.append((schema["$id"], referencing.Resource.from_contents(schema)))
        if schema.get("x-routing-key") == routing_key:
            target = schema
    assert target is not None, f"no schema for {routing_key}"
    registry = referencing.Registry().with_resources(resources)
    validator = jsonschema.Draft202012Validator(
        target, registry=registry, format_checker=jsonschema.FormatChecker()
    )
    errors = sorted(validator.iter_errors(envelope), key=lambda e: list(e.path))
    assert not errors, [f"{list(e.path)}: {e.message}" for e in errors]
