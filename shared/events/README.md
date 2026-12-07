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
    │   ├── appointment-cancelled-doctor-absent.schema.json
    │   ├── appointment-no-show.schema.json
    │   └── appointment-expired.schema.json
    ├── doctor/
    │   ├── doctor-absence-recorded.schema.json
    │   └── doctor-rated.schema.json
    ├── report/
    │   └── report-created.schema.json
    └── user/
        └── user-registered.schema.json
```

Schemas are filed by event domain (the first word of the routing key), not by publisher: `doctor.rated`
is under `doctor/` although feedback-service publishes it, and `report.created` is published by
medical-records-service. availability, feedback and queue publish no other events.

## Contract rules

- Every event uses the common envelope of report section 6.5, in `schemas/common/event-envelope.schema.json`:
  `event_id`, `event_type`, `event_version`, `aggregate_id`, `aggregate_version`, `occurred_at`,
  `correlation_id`, `producer`, `payload`. All field names are snake_case.
- The routing key is `<domain>.<action>` (`appointment.booked`) and is given in each schema's
  `x-routing-key`. `event_type` is the same name in PascalCase (`AppointmentBooked`).
- `aggregate_version` is the version of the entity after the change (1 when created, +1 per change).
  It is what lets consumers ignore an event that arrives after a newer one.
- The `payload` contains only what subscribers need. Do not copy database entities into events.
- No PII (names, emails, phone numbers, free-text medical data) in envelopes or payloads.
- Identifiers are UUIDs.
- `occurred_at` is an RFC 3339 instant with an offset. Appointment days and times are clinic-local
  wall-clock values (`appointment_date` + `start_time`/`end_time`, Europe/Paris), as in the report;
  absence dates are clinic-local dates.
- A breaking change increments `event_version`; compatible additions keep the current version and are optional fields.
- Events describe facts that already happened. They are not commands.

## For publishers

1. Perform the business change in your own database.
2. Write the event to a transactional outbox in the same transaction (recommended; see `docs/messaging/reliability.md`).
3. A relay publishes the envelope to `clinilink.events` with the schema's `x-routing-key` as routing key, `content_type=application/json`, `delivery_mode=2`, `message_id=event_id`, `correlation_id=correlation_id` and `type=event_type`.
4. Use publisher confirms and wait for the broker acknowledgement before marking the outbox row as sent.
5. Set `aggregate_version` from the entity's version column in the same transaction.
6. Validate the payload against the event schema before publishing.

## For consumers

1. Consume only from your service's queue.
2. Validate the envelope and `event_type` before processing.
3. Deduplicate by `event_id` (unique constraint or inbox table) before applying side effects.
4. Store the last applied `aggregate_version` per `aggregate_id` and ignore an event whose version is
   not higher: it is a late or replayed copy of an older change.
5. Acknowledge manually only after the local transaction commits.
6. On a transient failure, nack with requeue so the delivery limit can apply; on a permanent failure, route to the DLQ according to the error policy in `docs/messaging/conventions.md`.
7. Tolerate unknown optional fields and unknown event versions; do not crash the consumer on a new version.

queue-resource-service already implements steps 2–7 (`queue-resource-service/app/consumer.py`, on its
branch and in `develop`); use it as the reference consumer.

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
- Every event schema has an `x-routing-key`, and its `event_type` is that key in PascalCase.
- Payload fields are snake_case, documented, and unknown fields are forbidden.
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
