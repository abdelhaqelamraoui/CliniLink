"""Validates events against shared/events/schemas (needs the repository checkout)."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

SCHEMAS = Path(__file__).resolve().parents[2] / "shared" / "events" / "schemas"


def _registry() -> Registry:
    resources = []
    for path in SCHEMAS.rglob("*.schema.json"):
        schema = json.loads(path.read_text())
        resources.append((schema["$id"], Resource.from_contents(schema)))
    return Registry().with_resources(resources)


def validate(envelope: dict, schema_file: str) -> None:
    schema = json.loads((SCHEMAS / schema_file).read_text())
    Draft202012Validator(schema, registry=_registry()).validate(envelope)
