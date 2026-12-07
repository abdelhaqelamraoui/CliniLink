#!/usr/bin/env python3
"""Validate Clinilink event schemas and the RabbitMQ topology.

Run from the repository root:

    python3 shared/events/validate.py

Schema validation uses the optional `jsonschema` package (Draft 2020-12). If it is
not installed, the script still performs JSON and topology checks and prints a
warning. The package is not a runtime dependency of any service.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVENTS_DIR = ROOT / "shared" / "events"
SCHEMAS_DIR = EVENTS_DIR / "schemas"
DEFINITIONS = ROOT / "infra" / "rabbitmq" / "definitions.json"
CATALOG = EVENTS_DIR / "event-catalog.md"
SUBSCRIPTIONS = EVENTS_DIR / "event-subscriptions.md"

errors: list[str] = []
warnings: list[str] = []


def add_error(message: str) -> None:
    errors.append(message)


def add_warning(message: str) -> None:
    warnings.append(message)


def load_json(path: Path):
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        add_error(f"missing file: {path.relative_to(ROOT)}")
    except json.JSONDecodeError as exc:
        add_error(f"invalid JSON in {path.relative_to(ROOT)}: {exc}")
    return None


def table_rows(text: str, start_heading: str, end_heading: str) -> list[list[str]]:
    """Extract Markdown table rows between two headings."""
    start = text.find(start_heading)
    if start == -1:
        return []
    end = text.find(end_heading, start + len(start_heading))
    section = text[start:end if end != -1 else len(text)]

    rows: list[list[str]] = []
    for line in section.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells if cell):
            continue
        rows.append(cells)
    return rows[1:]  # drop the header row


def strip_code(value: str) -> str:
    return value.strip().strip("`").strip()


ROUTING_KEY = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+")
ENVELOPE_REQUIRED = {
    "event_id", "event_type", "event_version", "aggregate_id", "aggregate_version",
    "occurred_at", "correlation_id", "producer", "payload",
}


def pascal_case(routing_key: str) -> str:
    """appointment.cancelled_doctor_absent -> AppointmentCancelledDoctorAbsent (report section 6.5)."""
    return "".join(part.capitalize() for part in routing_key.replace(".", "_").split("_"))


def validate_schemas():
    raw_schemas = {}
    for path in sorted(SCHEMAS_DIR.rglob("*.schema.json")):
        schema = load_json(path)
        if schema is not None:
            raw_schemas[path] = schema

    if not raw_schemas:
        add_error("no event schemas found")
        return

    event_types: dict[str, Path] = {}
    expected_files: dict[str, Path] = {}

    for path, schema in raw_schemas.items():
        rel = path.relative_to(ROOT)

        if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
            add_error(f"{rel}: $schema must be JSON Schema Draft 2020-12")

        if "event-envelope" in path.name:
            missing = ENVELOPE_REQUIRED - set(schema.get("required", []))
            if missing:
                add_error(f"{rel}: envelope must require {sorted(missing)}")
            continue

        # The schema is an allOf of the envelope plus event-specific constraints.
        all_of = schema.get("allOf")
        if not isinstance(all_of, list) or len(all_of) < 2:
            add_error(f"{rel}: expected allOf with the envelope and the event-specific schema")
            continue

        refs = [item.get("$ref") for item in all_of if isinstance(item, dict)]
        if "../common/event-envelope.schema.json" not in refs:
            add_error(f"{rel}: must $ref the common event envelope")

        event_props = next(
            (
                item.get("properties", {})
                for item in all_of
                if isinstance(item, dict) and "event_type" in item.get("properties", {})
            ),
            None,
        )
        if event_props is None:
            add_error(f"{rel}: no event_type/event_version/producer constraints found")
            continue

        # The routing key identifies the event; event_type is its PascalCase name.
        event_type = schema.get("x-routing-key")
        type_name = event_props.get("event_type", {}).get("const")
        event_version = event_props.get("event_version", {}).get("const")
        producer = event_props.get("producer", {}).get("const")
        data = event_props.get("payload")

        if not isinstance(event_type, str) or not ROUTING_KEY.fullmatch(event_type):
            add_error(f"{rel}: x-routing-key must be a <domain>.<action> routing key")
            continue
        if schema.get("title") != event_type:
            add_error(f"{rel}: title should be the routing key {event_type!r}")
        if type_name != pascal_case(event_type):
            add_error(f"{rel}: event_type const should be {pascal_case(event_type)!r} for {event_type}, got {type_name!r}")
        if not isinstance(event_version, int) or event_version < 1:
            add_error(f"{rel}: event_version const must be an integer >= 1")
        if not isinstance(producer, str) or not producer:
            add_error(f"{rel}: producer const is missing")
        if not isinstance(data, dict):
            add_error(f"{rel}: event-specific payload schema is missing")
        else:
            if data.get("type") != "object":
                add_error(f"{rel}: payload.type must be 'object'")
            if data.get("additionalProperties") is not False:
                add_error(f"{rel}: payload.additionalProperties must be false")
            if not data.get("required"):
                add_error(f"{rel}: payload.required must list the required payload fields")
            for field, field_schema in data.get("properties", {}).items():
                if not isinstance(field_schema, dict) or "description" not in field_schema:
                    add_error(f"{rel}: payload property '{field}' needs a description")
                if field != field.lower():
                    add_error(f"{rel}: payload property '{field}' must be snake_case")

        if event_type in event_types:
            add_error(f"duplicate routing key {event_type!r} in {rel} and {event_types[event_type]}")
        else:
            event_types[event_type] = rel

        expected = f"{event_type.split('.')[0]}/{event_type.replace('.', '-').replace('_', '-')}.schema.json"
        expected_files[event_type] = SCHEMAS_DIR / expected
        if path.relative_to(SCHEMAS_DIR).as_posix() != expected:
            add_error(f"{rel}: filename should be schemas/{expected} for {event_type}")

    # Every approved event in the catalog summary must have a schema.
    if CATALOG.exists():
        text = CATALOG.read_text(encoding="utf-8")
        rows = table_rows(text, "## Catalog summary", "## Event details")
        catalog_events = []
        for row in rows:
            if not row:
                continue
            candidate = strip_code(row[0])
            if "." in candidate and re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", candidate):
                catalog_events.append(candidate)
        for event in sorted(set(catalog_events)):
            if event not in event_types:
                add_error(f"event-catalog.md lists {event!r} but no schema defines it")
        for event in sorted(set(event_types) - set(catalog_events)):
            add_warning(f"schema defines {event!r} but the catalog summary does not list it")
    else:
        add_error("event-catalog.md is missing")

    # Optional Draft 2020-12 validation and example checks.
    try:
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource
    except ImportError:
        add_warning(
            "jsonschema is not installed: Draft 2020-12 schema/example validation skipped "
            "(see shared/events/README.md)"
        )
        return

    resources = []
    for schema in raw_schemas.values():
        schema_id = schema.get("$id")
        if not schema_id:
            add_error("every schema needs an absolute $id for reference resolution")
            continue
        resources.append((schema_id, Resource.from_contents(schema)))
    registry = Registry().with_resources(resources)

    for path, schema in raw_schemas.items():
        rel = path.relative_to(ROOT)
        try:
            Draft202012Validator.check_schema(schema)
        except Exception as exc:  # jsonschema raises SchemaError
            add_error(f"{rel}: invalid Draft 2020-12 schema: {exc}")
            continue

        validator = Draft202012Validator(
            schema,
            registry=registry,
            format_checker=Draft202012Validator.FORMAT_CHECKER,
        )
        for index, example in enumerate(schema.get("examples", [])):
            for exc in validator.iter_errors(example):
                location = "/".join(str(part) for part in exc.absolute_path) or "<root>"
                add_error(f"{rel}: example {index} fails at {location}: {exc.message}")


def validate_topology():
    definitions = load_json(DEFINITIONS)
    if definitions is None:
        return

    vhost = "clinilink"
    if not any(item.get("name") == vhost for item in definitions.get("vhosts", [])):
        add_error(f"vhost {vhost!r} is missing")

    exchanges = {item["name"]: item for item in definitions.get("exchanges", [])}
    queues = {item["name"]: item for item in definitions.get("queues", [])}
    bindings = definitions.get("bindings", [])

    if "clinilink.events" not in exchanges:
        add_error("exchange clinilink.events is missing")
    if "clinilink.dlx" not in exchanges:
        add_error("exchange clinilink.dlx is missing")

    if exchanges.get("clinilink.events", {}).get("type") != "topic":
        add_error("clinilink.events must be a topic exchange")
    if exchanges.get("clinilink.dlx", {}).get("type") != "direct":
        add_error("clinilink.dlx must be a direct exchange")

    for name, exchange in exchanges.items():
        if not exchange.get("durable"):
            add_error(f"exchange {name} must be durable")
        if exchange.get("auto_delete"):
            add_error(f"exchange {name} must not auto-delete")
        if exchange.get("vhost") != vhost:
            add_error(f"exchange {name} is not in vhost {vhost}")

    for name, queue in queues.items():
        if not queue.get("durable"):
            add_error(f"queue {name} must be durable")
        if queue.get("auto_delete"):
            add_error(f"queue {name} must not auto-delete")
        if queue.get("vhost") != vhost:
            add_error(f"queue {name} is not in vhost {vhost}")
        if queue.get("arguments", {}).get("x-queue-type") != "quorum":
            add_error(f"queue {name} must be a quorum queue")

    seen_bindings = set()
    application_targets = set()
    dead_letter_targets = set()
    for binding in bindings:
        key = (
            binding.get("source"),
            binding.get("destination"),
            binding.get("destination_type"),
            binding.get("routing_key"),
            binding.get("vhost"),
        )
        if key in seen_bindings:
            add_error(f"duplicate binding: {key}")
        seen_bindings.add(key)

        source = binding.get("source")
        destination = binding.get("destination")
        routing_key = binding.get("routing_key")

        if source not in exchanges:
            add_error(f"binding source exchange {source!r} does not exist")
        if destination not in queues:
            add_error(f"binding destination queue {destination!r} does not exist")
        if binding.get("destination_type") != "queue":
            add_error(f"binding {source} -> {destination} is not a queue binding")
        if binding.get("vhost") != vhost:
            add_error(f"binding {source} -> {destination} is not in vhost {vhost}")
        if not routing_key:
            add_error(f"binding {source} -> {destination} has no routing key")

        if source == "clinilink.events":
            application_targets.add(destination)
            if destination.endswith(".dlq"):
                add_error(f"domain exchange binding targets a DLQ: {destination}")
        elif source == "clinilink.dlx":
            dead_letter_targets.add(destination)
            if not destination.endswith(".dlq"):
                add_error(f"DLX binding targets a non-DLQ queue: {destination}")
        else:
            add_error(f"binding uses unexpected exchange {source!r}")

    for name, queue in queues.items():
        args = queue.get("arguments", {})
        dlx = args.get("x-dead-letter-exchange")
        dlq_key = args.get("x-dead-letter-routing-key")

        if name.endswith(".dlq"):
            if dlx:
                add_error(f"DLQ {name} must not dead-letter to another exchange")
            if name not in dead_letter_targets:
                add_error(f"DLQ {name} has no binding from clinilink.dlx")
            if not any(
                binding.get("source") == "clinilink.dlx"
                and binding.get("destination") == name
                and binding.get("routing_key") == name.removesuffix(".dlq")
                for binding in bindings
            ):
                add_error(f"DLQ {name} must be bound with routing key {name.removesuffix('.dlq')!r}")
            continue

        if not dlx:
            add_error(f"queue {name} has no x-dead-letter-exchange")
            continue
        if dlx != "clinilink.dlx":
            add_error(f"queue {name} uses unexpected dead-letter exchange {dlx!r}")
        if not dlq_key:
            add_error(f"queue {name} has no x-dead-letter-routing-key")
            continue
        if dlq_key != name:
            add_error(f"queue {name} dead-letter routing key should be its own name, got {dlq_key!r}")
        expected_dlq = f"{name}.dlq"
        if expected_dlq not in queues:
            add_error(f"queue {name} is missing its DLQ {expected_dlq}")
        if not any(
            binding.get("source") == "clinilink.dlx"
            and binding.get("destination") == expected_dlq
            and binding.get("routing_key") == name
            for binding in bindings
        ):
            add_error(f"queue {name} is missing the DLX binding to {expected_dlq}")
        if name not in application_targets:
            add_error(f"queue {name} has no binding from clinilink.events")

    # Subscription matrix consistency.
    if SUBSCRIPTIONS.exists():
        text = SUBSCRIPTIONS.read_text(encoding="utf-8")
        rows = table_rows(text, "## Subscription matrix", "## Queue ownership")
        matrix_queues = set()
        for row in rows:
            if len(row) < 7:
                continue
            event = strip_code(row[0])
            published_key = strip_code(row[1])
            subscriber = strip_code(row[3])
            queue = strip_code(row[5])
            binding_key = strip_code(row[6])

            if subscriber in {"—", "-", "none", "None"} or not queue:
                continue

            matrix_queues.add(queue)
            if published_key != event:
                add_error(f"subscription for {event}: published routing key {published_key!r} != event type")
            if queue not in queues:
                add_error(f"subscription for {event}: queue {queue!r} does not exist")
                continue
            if not any(
                binding.get("source") == "clinilink.events"
                and binding.get("destination") == queue
                and binding.get("routing_key") == binding_key
                for binding in bindings
            ):
                add_error(
                    f"subscription for {event}: no binding {binding_key!r} "
                    f"from clinilink.events to {queue}"
                )

        for name in queues:
            if name.endswith(".dlq"):
                continue
            if name not in matrix_queues:
                add_error(f"queue {name} has no consumer/subscription in event-subscriptions.md")
    else:
        add_error("event-subscriptions.md is missing")


def main() -> int:
    validate_schemas()
    validate_topology()

    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")

    if errors:
        print(f"\nValidation failed: {len(errors)} error(s), {len(warnings)} warning(s).")
        return 1

    print(f"Validation passed: schemas and RabbitMQ topology are consistent ({len(warnings)} warning(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
