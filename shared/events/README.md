# CliniLink Event Contracts

This directory is the source of truth for asynchronous event contracts. It is language- and framework-independent: services implement these contracts; they do not import a shared runtime library from here.

## Layout

```text
shared/events/
├── README.md                     this file
├── event-catalog.md              approved events, publishers, consumers and payloads
├── event-subscriptions.md        publisher/subscriber matrix, queues and bindings
├── validate.py                   local validation (schemas + RabbitMQ topology)
└── schemas/
    ├── common/
    │   └── event-envelope.schema.json
    ├── appointment/
    │   ├── appointment-booked.schema.json
    │   ├── appointment-rescheduled.schema.json
    │   ├── appointment-cancelled.schema.json
    │   ├── appointment-checked-in.schema.json
    │   ├── appointment-completed.schema.json
    │   ├── appointment-auto-cancelled-late.schema.json
    │   └── appointment-cancelled-doctor-absent.schema.json
    ├── doctor/
    │   ├── doctor-absence-recorded.schema.json
    │   └── doctor-rated.schema.json
    └── user/
        └── user-registered.schema.json
```

There are intentionally no `availability/`, `feedback/`, `medical-record/` or `queue/` schema directories: those services publish no events in the current design. `doctor.rated` is filed under `doctor/` because that is its event domain, even though feedback-service publishes it.

## Contract rules

- Every event uses the common envelope in `schemas/common/event-envelope.schema.json`.
- The event type is the routing key and follows `<domain>.<action>`.
- The payload is `data` and contains only what subscribers need. Do not copy database entities into events.
- No PII (names, emails, phone numbers, free-text medical data) in envelopes or payloads.
- Identifiers are opaque strings. Only `eventId` is required to be a UUID.
- Timestamps use RFC 3339 with an offset. Absence dates use `date` and are clinic-local.
- A breaking change increments `eventVersion`; compatible additions keep the current version and are optional fields.
- Events describe facts that already happened. They are not commands.

## For publishers

1. Perform the business change in your own database.
2. Write the event to a transactional outbox in the same transaction (recommended; see `docs/messaging/reliability.md`).
3. A relay publishes the envelope to `clinilink.events` with the event type as routing key, `content_type=application/json`, `delivery_mode=2`, `message_id=eventId`, and `correlation_id`.
4. Use publisher confirms and wait for the broker acknowledgement before marking the outbox row as sent.
5. Validate the payload against the event schema before publishing.

## For consumers

1. Consume only from your service's queue.
2. Validate the envelope and `eventType` before processing.
3. Deduplicate by `eventId` (unique constraint or inbox table) before applying side effects.
4. Acknowledge manually only after the local transaction commits.
5. On a transient failure, nack with requeue so the delivery limit can apply; on a permanent failure, route to the DLQ according to the error policy in `docs/messaging/conventions.md`.
6. Tolerate unknown optional fields and unknown event versions; do not crash the consumer on a new version.

## Validation

Run from the repository root:

```bash
python3 shared/events/validate.py
```

The script uses the Python standard library for JSON and topology checks and, when available, the `jsonschema` package for Draft 2020-12 validation. If `jsonschema` is not installed, install it in a temporary environment; it is not a project runtime dependency:

```bash
python3 -m venv /tmp/clinilink-schema-venv
/tmp/clinilink-schema-venv/bin/pip install jsonschema
/tmp/clinilink-schema-venv/bin/python shared/events/validate.py
```

The script checks:

- All JSON files parse.
- Every schema is a valid Draft 2020-12 schema.
- Every schema's `examples` validate against that schema.
- Every queue/exchange referenced by a binding exists.
- Every dead-lettered queue has a matching DLX binding and `.dlq` queue.
- No duplicate bindings.
- All exchanges and queues are durable and not auto-delete.

## Related documents

- [Event catalog](event-catalog.md)
- [Event subscriptions](event-subscriptions.md)
- [Messaging architecture](../../docs/messaging/architecture.md)
- [RabbitMQ topology](../../docs/messaging/rabbitmq-topology.md)
- [Reliability](../../docs/messaging/reliability.md)
- [Security](../../docs/messaging/security.md)
- [Conventions](../../docs/messaging/conventions.md)
