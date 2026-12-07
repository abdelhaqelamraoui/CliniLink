# Conventions

These rules apply to every Clinilink event, publisher and consumer. They are enforced by review and, where possible, by `shared/events/validate.py`.

## 1. Event naming

- Format: `<domain>.<action>`.
- Domain: singular noun, lowercase (`appointment`, `doctor`, `user`).
- Action: a past-tense verb or completed fact (`booked`, `cancelled`, `rated`).
- Compound actions use lowercase snake_case after the dot: `auto_cancelled_late`, `cancelled_doctor_absent`, `absence_recorded`.
- The event type is stable. Renaming an existing event is a breaking change; prefer a new versioned event or a migration.
- The project uses `appointment.booked`, not `appointment.created`. Do not publish both.

Examples:

```text
appointment.booked
appointment.rescheduled
appointment.cancelled
appointment.checked_in
appointment.completed
appointment.auto_cancelled_late
appointment.cancelled_doctor_absent
doctor.absence_recorded
doctor.rated
user.registered
```

## 2. Routing keys

- The routing key is the event name in `<domain>.<action>` form (`appointment.booked`), given in each schema's `x-routing-key`. The envelope's `event_type` is the same name in PascalCase (`AppointmentBooked`). No prefixes, suffixes or environment names.
- Publishers never put wildcards in a routing key.
- Subscribers may bind wildcards (`appointment.*`), but the published key must be concrete.
- The topic exchange `clinilink.events` uses `.` as the word separator and `*` for exactly one word. Event names are two words, so `appointment.*` covers them.
- The dead-letter routing key is the original queue name, because `clinilink.dlx` is a direct exchange.

## 3. Queue naming

| Purpose | Pattern | Example |
|---|---|---|
| Consumer queue | `<consuming-service>.<event-family>` | `notification-service.appointment-events` |
| Single-event queue | `<consuming-service>.<event>` | `doctor-availability-service.doctor-rated` |
| Dead-letter queue | `<queue>.dlq` | `notification-service.appointment-events.dlq` |

Rules:

- One independent subscriber per queue.
- Multiple instances of the same service share the queue.
- Never let two services consume from the same queue.
- A queue name includes the owning service so ownership is obvious.
- Do not create a queue without a named consumer and a documented business reason.

## 4. Event envelope

Every event uses the envelope of report section 6.5, defined in `shared/events/schemas/common/event-envelope.schema.json`:

```json
{
  "event_id": "e3b0c442-98fc-4c14-9afb-f4c8996fb924",
  "event_type": "AppointmentBooked",
  "event_version": 1,
  "aggregate_id": "a1b2c3d4-e5f6-4890-a234-56789abcdef0",
  "aggregate_version": 1,
  "occurred_at": "2026-12-03T09:00:00Z",
  "correlation_id": "6c1f2e8a-9b0d-4e7a-a3f1-2d5c8b9e0f14",
  "producer": "appointment-service",
  "payload": {}
}
```

| Field | Type | Required | Convention |
|---|---|---|---|
| `event_id` | UUID | yes | New UUID per event occurrence; equals AMQP `message_id`; idempotency key. |
| `event_type` | string | yes | The routing key in PascalCase: `appointment.booked` → `AppointmentBooked`. The routing key itself is the schema's `x-routing-key`. |
| `event_version` | integer ≥ 1 | yes | Contract version. |
| `aggregate_id` | UUID | yes | The entity the event is about: appointment, absence, rating, report or user. |
| `aggregate_version` | integer ≥ 1 | yes | Version of that entity after the change: 1 when created, +1 per change (the entity's version column). Consumers use it to ignore late or out-of-order copies. |
| `occurred_at` | RFC 3339 date-time | yes | When the fact happened, with offset (UTC recommended). |
| `correlation_id` | string | yes | Trace ID; from `X-Correlation-ID` or generated for scheduled jobs. |
| `producer` | string | yes | Publishing service, e.g. `appointment-service`. |
| `payload` | object | yes | Event-specific fields, snake_case, defined by the individual schema. |

No other top-level fields. Event-specific identifiers live in `payload`.

## 5. Payload rules

- Include only what subscribers need to do their job.
- Do not copy a database entity wholesale.
- Do not include PII: names, emails, phone numbers, addresses, free-text medical data.
- Do not include secrets, tokens or passwords.
- Field names are snake_case. Identifiers are UUIDs.
- `occurred_at` is RFC 3339 with an offset. Appointment slots are clinic-local wall-clock values: `appointment_date` (`YYYY-MM-DD`) plus `start_time`/`end_time` (`HH:MM`), as in the report. Absences use inclusive clinic-local dates.
- Use enums for closed sets (roles, statuses) and document the meaning of each value.
- Optional fields must be safe for old consumers to ignore.
- Do not include a field "just in case"; add it when a consumer needs it and version the change if it is breaking.

## 6. Schema versioning

- `event_version` starts at `1`.
- **Compatible change** (new optional field, new enum value that consumers can ignore, clarification): keep the version. Update the schema and the catalog.
- **Breaking change** (remove/rename a field, change a type, make an optional field required, change semantics): increment `event_version` and keep the old schema for the migration window.
- Name schema files without a version suffix for v1 (`appointment-booked.schema.json`); a future breaking version may use `appointment-booked-v2.schema.json`.
- A publisher must not emit a version a consumer does not support unless a migration plan exists.
- Consumers must tolerate unknown optional fields and log unknown versions rather than crash.

## 7. AMQP message properties

| Property | Value |
|---|---|
| `content_type` | `application/json` |
| `delivery_mode` | `2` (persistent) |
| `message_id` | `event_id` |
| `correlation_id` | `correlation_id` |
| `type` | `event_type` |
| `timestamp` | Optional; `occurred_at` is authoritative |

Do not use AMQP headers for business data that belongs in the envelope. Headers may carry tracing metadata.

## 8. Correlation and tracing

- The API Gateway/client sends `X-Correlation-ID`. If absent, the first service generates a UUID.
- Every service propagates the same correlation ID through synchronous calls and into every event it publishes as a consequence.
- Scheduled jobs generate a new correlation ID per run (or per appointment batch) and reuse it for all events from that run.
- The doctor-absence chain must reuse the absence event's correlation ID for all `appointment.cancelled_doctor_absent` events and their notifications.
- Log the correlation ID in every service log line and include it in RFC 7807 error responses.
- The envelope does not currently have a `causationId`; if event-to-event causation needs stronger tracing later, add it as an optional field with a version-compatible change.

## 9. Idempotency

- Publishers use the HTTP `Idempotency-Key` for client retries (booking, cancellation, report creation) and a unique `event_id` for the event.
- Consumers deduplicate by `event_id` in an inbox table or by a natural business key, and ignore an event whose `aggregate_version` is not higher than the last one applied for that `aggregate_id`.
- A duplicate event must produce no duplicate side effect (no second email, no second queue entry, no double rating update).
- Replays from the DLQ are subject to the same rules.

## 10. Error handling

| Situation | Publisher | Consumer |
|---|---|---|
| Database/broker transient failure | Keep the outbox row; retry with backoff. | Nack with `requeue=true`; delivery limit applies. |
| Unroutable event (mandatory return) | Do not mark sent; alert. | — |
| Schema invalid at publish time | Do not publish; fail the operation/alert. | Permanent error; log and DLQ. |
| Unknown `event_type` | — | Log and DLQ (or ack if the subscription intentionally receives a family and ignores unknown members). |
| Duplicate `event_id` | — | Ack immediately. |
| Business rule conflict | Reject the originating API request. | Retry if it may resolve; otherwise DLQ. |
| Poison message after 3 attempts | — | It is in the DLQ; alert and inspect. |

Do not use `requeue=false` for transient errors; it skips the retry budget. Do not use `requeue=true` for permanent validation errors; it creates a hot loop.

## 11. Time and time zone

- `occurred_at` is an absolute RFC 3339 instant with an offset; UTC is preferred.
- Appointment `start`/`end` are RFC 3339 instants with an offset. The appointment model uses Europe/Paris wall-clock values; the publisher attaches the offset.
- Absence `from_date`/`to_date` are inclusive clinic-local dates (`YYYY-MM-DD`), interpreted in Europe/Paris in the current deployment.
- Do not send naive local timestamps without an offset in events.
- Consumers format for display in the user's/clinic's time zone; they do not reinterpret the instant.

## 12. Review checklist for a new event

- [ ] Is the event a fact owned by the publishing service?
- [ ] Is it distinct from existing events (no duplicate fact)?
- [ ] Does a named consumer have a documented business need?
- [ ] Is the routing key `<domain>.<action>`, and is `event_type` the same name in PascalCase?
- [ ] Does the publisher set `aggregate_id` and `aggregate_version` from the entity's version?
- [ ] Is there an individual JSON Schema using the common envelope?
- [ ] Are all fields required by consumers present, and no PII?
- [ ] Is there a queue per independent subscriber and a DLQ?
- [ ] Is the event in `event-catalog.md` and `event-subscriptions.md`?
- [ ] Is `definitions.json` updated (only if a subscription is approved)?
- [ ] Does `python3 shared/events/validate.py` pass?
- [ ] Is the correlation ID propagated?
- [ ] Is the consumer idempotent?
- [ ] Is the retry/DLQ behavior defined for permanent and transient errors?

## 13. Documentation rules

- The catalog is the human contract; the JSON Schema is the machine contract. They must agree.
- The subscription matrix must match `infra/rabbitmq/definitions.json`.
- When an event is proposed but not implemented, say so explicitly and do not add topology.
- When a decision changes an existing name or binding, record why in `docs/messaging/current-architecture-analysis.md` or the relevant document.
