# Appointment Service (MS3, core)

Books, reschedules and cancels appointments, and follows each visit until it ends.

Requirements: FR4–FR12, FR16, FR24, NFR7.

The domain model, use cases, repository and unit of work were started by Nadia on
`feature/appointment-service`. That branch was merged into develop, then aligned with the event
contracts, given token-based access and connected to the other services.

## Rules

- **Statuses:** the ones the event contracts use.
  - `CONFIRMED` can become `CHECKED_IN`, `CANCELLED`, `AUTO_CANCELLED_LATE`,
    `CANCELLED_DOCTOR_ABSENT` or `NO_SHOW`.
  - `CHECKED_IN` can become `COMPLETED`, `CANCELLED`, `CANCELLED_DOCTOR_ABSENT` or `EXPIRED`.
  - Every other status is final.
- **Booking:**
  - The slot is checked first with doctor-availability-service (working hours, absences,
    active doctor, not in the past). That service also returns the price, the facility and
    the doctor's name.
  - A PostgreSQL exclusion constraint refuses active appointments of a doctor that overlap,
    even with different start times (a slot length or working hours changed after a booking).
    When two patients book the same slot at once, the second gets `409 SLOT_TAKEN`.
  - Repeating a request with the same `Idempotency-Key` returns the first booking, also when
    both requests arrive at the same moment.
- **Cancel and reschedule:** patients must do it at least `MIN_NOTICE_MINUTES` (default 120)
  before the start. The doctor and staff can do it at any time.
- **Check-in** opens two hours before the start. **No-show** can be marked once the
  appointment has started. **Complete** is only possible after check-in.
- **Periodic job** (every minute):
  - a patient who hasn't checked in once 20% of the slot has passed gets `AUTO_CANCELLED_LATE`;
  - a checked-in visit not completed `UNFINISHED_GRACE_MINUTES` (default 240) after its end
    gets `EXPIRED`.
- **Doctor absence:** `doctor.absence_recorded` cancels every active appointment of that doctor
  in the range (`CANCELLED_DOCTOR_ABSENT`), once, even if the event is delivered twice.
- **Identity:** the patient, the doctor and the person cancelling come from the access token,
  never from the request body.

## API (`/api/v1`, through the gateway)

| Route | Who |
|---|---|
| `POST /appointments` `{doctorId, start, reason?}` + `Idempotency-Key` | patients |
| `GET /appointments/me` | the signed-in user |
| `GET /appointments/requests/{idempotencyKey}` (after a timeout) | the patient who booked |
| `GET /appointments/{id}` | its patient, its doctor, staff |
| `POST /appointments/{id}/cancel` `{reason?}` | its patient (with notice), its doctor, staff |
| `POST /appointments/{id}/reschedule` `{start}` | its patient (with notice), its doctor, staff |
| `POST /appointments/{id}/check-in`, `/no-show`, `/complete` | its doctor, staff |
| `GET /patients/{id}/appointments` | that patient, staff |
| `GET /doctors/{id}/appointments?date=YYYY-MM-DD` | that doctor, staff |

- Times are clinic-local (`CLINIC_TIMEZONE`, Europe/Paris), with their offset. A `start`
  without an offset is read as clinic time.
- Errors are Problem Details with a `code`: `SLOT_TAKEN`, `SLOT_UNAVAILABLE` (with a
  `reason`), `NOTICE_TOO_SHORT`, `INVALID_STATUS`, `AVAILABILITY_UNAVAILABLE`, ...

## Internal (`/internal/v1`, not routed by the gateway)

`GET /internal/v1/appointments/{id}` returns the owners, status, date and times, for
feedback-service and medical-records-service. It accepts Keycloak service-account tokens of the
clients in `INTERNAL_CLIENT_IDS`.

This service calls doctor-availability-service's `slot-check` with its own Keycloak client,
`appointment-service` (client credentials, secret `APPOINTMENT_KC_CLIENT_SECRET`, the same in
`user-auth-service/.env`).

## Events

- **Publishes** (transactional outbox): every `appointment.*` event in
  `shared/events/event-catalog.md`. Payloads carry identifiers only, and the tests check them
  against the JSON schemas. An event that no queue receives stays in the outbox with
  `last_error` set, and is sent once a queue is bound.
- **Consumes:** `appointment-service.doctor-absence` (`doctor.absence_recorded`). Processed
  event ids are stored in an inbox.

## Run

```bash
cp .env.example .env   # then set APPOINTMENT_KC_CLIENT_SECRET
docker compose up -d --build
```

The whole platform starts with `../run.sh`. Migrations (Alembic) run at start-up.

- API docs: http://localhost:8003/api/v1/appointments/docs
- Health: `/health/live`, `/health/ready` (database and broker)

## Tests

```bash
pip install -r requirements-dev.txt
pytest          # SQLite in memory, fake doctor-availability and tokens
ruff check .
```

`tests/integration` needs real servers and is skipped without them. It creates its own
databases, exchanges and queues, and removes them:

```bash
TEST_DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/postgres \
TEST_RABBITMQ_URL=amqp://user:password@localhost:5672/vhost pytest tests/integration
```

Migration `0002` needs the `btree_gist` extension, which the owner of the database can
create. It stops with the ids if overlapping active appointments are already stored.

Run from the repository checkout, so the tests can validate events against
`../shared/events/schemas`.
