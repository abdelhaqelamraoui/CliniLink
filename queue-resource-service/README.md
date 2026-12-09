# Queue & Resource Management Service (MS4)

Live waiting queues for doctors and facility resources (rooms, equipment, labs).
Python 3.12 · FastAPI · PostgreSQL · RabbitMQ (consumer) · Redis (real-time fan-out) · WebSocket.

## Responsibilities

- One queue per doctor per day, and one per resource per day
- Queue entries: WAITING, CALLED, IN_CONSULTATION, DONE, REMOVED
- Keep queues in sync with appointments, from RabbitMQ events (FR9)
- Show doctor queues (FR19) and resource queues (FR20)
- Call the next patient
- Push real-time updates over WebSocket to patients and waiting-room screens (FR21, NFR9)

## Run

The service runs with its own PostgreSQL and Redis, and the shared CliniLink broker, which
`compose.yaml` includes from [`../message-broker`](../message-broker) (no other CliniLink service is needed):

```bash
docker compose up -d --build
docker compose down             # stop (the shared broker too); -v also deletes the data, the broker's included
```

| What | Where |
|---|---|
| Service / Swagger UI | http://localhost:8004 · http://localhost:8004/api/v1/queues/docs |
| RabbitMQ UI | http://localhost:15672 (`clinilink` / `clinilink`), AMQP on `localhost:5672` |
| PostgreSQL | `localhost:5434`, database `queue_db`, user/password `queue` |

The broker loads the whole CliniLink topology from `../message-broker/definitions.json`, the
single source of truth (this service's private copy of the broker was removed). Tokens are checked
against Keycloak (signature via JWKS, issuer `http://localhost:8080/realms/clinilink`, audience
`clinilink-api`), the same checks the API gateway makes. Run from the root `compose.yaml`, which
starts Keycloak too. To run this folder alone, without Keycloak, put `QUEUE_AUTH_JWKS_URL=` and
`QUEUE_AUTH_ALLOW_UNVERIFIED=true` in `.env` (dev only: any JWT whose `sub` is a UUID is accepted,
unsigned).

To feed it an event, publish on `clinilink.events` from the RabbitMQ UI (Exchanges → `clinilink.events`
→ Publish message) with routing key `appointment.booked` and a body like:

```json
{ "event_id": "<new uuid>", "event_type": "AppointmentBooked", "aggregate_id": "<appointment uuid>",
  "aggregate_version": 1, "occurred_at": "2026-12-02T10:00:00Z",
  "payload": { "patient_id": "<uuid>", "doctor_id": "<uuid>", "appointment_date": "2026-12-02", "start_time": "10:00" } }
```

The container runs the database migrations (`alembic upgrade head`) at start. With several
replicas, set `RUN_MIGRATIONS=false` and run the migration once (for example as a Kubernetes Job).

## Tests

82 tests run in Docker against a throwaway PostgreSQL, RabbitMQ and Redis:

```bash
docker compose -f compose.test.yaml up --build --abort-on-container-exit --exit-code-from tests
docker compose -f compose.test.yaml down -v
```

| File | Covers |
|---|---|
| `test_events.py` | booking, all cancellation kinds, check-in, completion, rescheduling (day, doctor, resource), duplicates, out-of-order and stale events, rollback on failure, malformed messages |
| `test_api.py` | doctor / resource queues, what each role sees, call-next (incl. concurrent), status transitions, 404 / 409 / 400 problems, `/me`, health, WebSocket push |
| `test_auth.py` | role mapping, who manages which queue, Keycloak RS256 tokens (expired, wrong audience / issuer / key), missing auth config |
| `test_consumer.py` | ack / reject to DLQ / requeue with backoff for each outcome, routing key mapping |
| `test_realtime.py` | WebSocket fan-out, dropped clients, fallback when Redis is down |
| `test_metrics.py` | `/metrics`: HTTP by route template, event outcomes and lag, call-next results, WebSocket clients |
| `test_contracts.py` | `contracts/openapi.yaml` matches the code, AsyncAPI routing keys and examples match the consumer, versions agree |
| `test_integration.py` | real RabbitMQ (exchange → consumer → database, malformed → DLQ) and Redis (update reaches another instance) |

The session runs the real migrations up, and down at the end. `test_integration.py` is skipped when
`TEST_RABBITMQ_URL` / `TEST_REDIS_URL` are not set.

## API (`/api/v1`)

All endpoints except the resource reads need `Authorization: Bearer <JWT>` (Keycloak). Errors use RFC 7807 Problem Details
with a `code` and `correlation_id`. `X-Correlation-ID` is read from the request, or generated.

| Method | Path | Who | Description |
|---|---|---|---|
| GET | `/queues/doctors/{doctor_id}?date=` | any user | Doctor queue for a day (default today) |
| GET | `/queues/resources/{resource_id}?date=` | any user | Resource queue for a day |
| GET | `/queues/me` | any user | The caller's own entries and positions, today and later |
| POST | `/queues/{queue_id}/call-next` | queue's doctor, staff | Calls the earliest waiting patient (`409 QUEUE_EMPTY` if none) |
| PATCH | `/queues/{queue_id}/entries/{entry_id}` | queue's doctor, staff | `{"status": "..."}`, allowed moves below |
| GET | `/resources?facilityId=` | anyone (no token) | Rooms, equipment and labs, optionally of one facility |
| GET | `/resources/{resource_id}` | anyone (no token) | One resource (`404 RESOURCE_NOT_FOUND`) |
| POST | `/resources` | ADMIN, SUPER_ADMIN | `{"facilityId", "name", "type": ROOM\|EQUIPMENT\|LAB}`; starts `AVAILABLE`; `409 RESOURCE_EXISTS` for a name already used in the facility |
| PATCH | `/resources/{resource_id}` | status: STAFF and up; other fields: ADMIN, SUPER_ADMIN | Any of `facilityId`, `name`, `type`, `status` (AVAILABLE, IN_USE, MAINTENANCE) |
| DELETE | `/resources/{resource_id}` | ADMIN, SUPER_ADMIN | `204`; past queues keep their entries |

What each caller sees: the queue's doctor and STAFF/ADMIN/SUPER_ADMIN get `patient_id` and
`appointment_id`. Patients get anonymized entries, with `is_mine: true` on their own.
A doctor is matched to a queue by token `sub` = `doctor_id`, and roles are read from `realm_access.roles`.

Manual status changes:

```
WAITING ──> CALLED ──> IN_CONSULTATION ──> DONE
   │          │  └──> WAITING (patient not there yet)
   └──────────┴─────> REMOVED
```

Positions: `0` = being served (CALLED / IN_CONSULTATION), then `1, 2, ...` by appointment time.
`estimated_time` is the appointment's scheduled time.

### WebSocket

```
ws://<host>/api/v1/ws/queues/doctors/{doctor_id}?date=YYYY-MM-DD
ws://<host>/api/v1/ws/queues/resources/{resource_id}?date=YYYY-MM-DD
```

No login is needed, and the data is always anonymized (for waiting-room screens). The client gets
the current snapshot on connect, then a new snapshot after every change. Changes go through Redis
pub/sub, so clients on any instance receive them.

### Health

- `GET /health/live`: the process is up, with the running version (used by the Docker healthcheck)
- `GET /health/ready`: `503` if the database is down. `200` with `DEGRADED` if RabbitMQ or Redis is
  down: queues are still served, but may be stale until the broker comes back (report 4.3.4).

### Metrics

`GET /metrics` (Prometheus format, not behind the gateway):

| Metric | Use |
|---|---|
| `http_requests_total{method,route,status}` | request rate and error rate per endpoint |
| `http_request_duration_seconds{method,route}` | p95 latency: `histogram_quantile(0.95, sum by (le, route) (rate(http_request_duration_seconds_bucket[1m])))` |
| `queue_events_total{outcome}` | events `ack` / `duplicate` / `reject` (to DLQ) / `retry` |
| `queue_event_lag_seconds` | appointment change (`occurred_at`) → queue updated: the NFR9 queue delay |
| `queue_push_duration_seconds` | time to build and publish the changed snapshots |
| `queue_websocket_clients` | connected screens and patients |
| `queue_call_next_total{result}` | `called` / `empty` |
| `queue_broker_connected`, `queue_service_info{version}` | consumer state, running version |

## Contracts

- [`contracts/openapi.yaml`](contracts/openapi.yaml): OpenAPI 3.1 of the HTTP API, with the bearer
  auth scheme and the Problem Details errors of each endpoint. Generated from the code; a test fails
  when it is stale. Regenerate with:
  ```bash
  docker compose -f compose.test.yaml run --rm --no-deps -v "$PWD/contracts:/app/contracts" tests python -m scripts.export_openapi
  ```
- [`contracts/asyncapi.yaml`](contracts/asyncapi.yaml): AsyncAPI 3.0 of the consumed events: channel,
  routing keys, envelope and payload schemas, delivery rules. A test checks it against the consumer.

## Events consumed

From queue `queue-resource-service.appointment-events` (bound to `appointment.*` on
`clinilink.events`, see [`message-broker`](../message-broker)). The envelope is the common one (report 6.5).

| Routing key | Effect |
|---|---|
| `appointment.booked` | Add a WAITING entry to the doctor's queue (and to the resource's queue if `resource_id` is set) |
| `appointment.rescheduled` | Move the entry to the new day / doctor / resource, or update its time |
| `appointment.cancelled`, `.auto_cancelled_late`, `.cancelled_doctor_absent`, `.no_show`, `.expired` | REMOVED |
| `appointment.checked_in` | Mark the entry as checked in |
| `appointment.completed` | DONE |
| anything else | Acknowledged and ignored |

`payload` expected for `booked` / `rescheduled`:

```json
{ "patient_id": "uuid", "doctor_id": "uuid", "appointment_date": "2026-11-10",
  "start_time": "10:00", "end_time": "10:30", "facility_id": "uuid?", "resource_id": "uuid?" }
```

Delivery guarantees:
- **Exactly-once effect:** the `event_id` is stored in the same transaction as the change, and the
  message is acked only after the commit. A redelivered event is ignored.
- **Out-of-order events:** the last `aggregate_version` per appointment is stored, and older events
  are ignored. A cancellation that arrives before its booking keeps the patient out of the queue.
- **Failures:** malformed messages go straight to the dead-letter queue. Processing errors are
  requeued with a backoff, and RabbitMQ dead-letters them after 3 deliveries (`x-delivery-limit`).
- **Concurrency:** call-next uses `SELECT ... FOR UPDATE SKIP LOCKED`, so two staff members
  calling at the same moment never call the same patient.

## Data (Queue DB, PostgreSQL)

| Table | Content |
|---|---|
| `queues` | type (DOCTOR/RESOURCE), owner_id (doctor or resource), facility_id, date; unique per owner and day |
| `queue_entries` | appointment, patient, scheduled time, status, check-in / call times |
| `appointment_versions` | last applied `aggregate_version` per appointment |
| `processed_events` | `event_id`s already applied |
| `resources` | rooms, equipment and labs: facility, name (unique per facility), type, status (migration 0002) |

Schema changes go through Alembic migrations in `migrations/versions/`.

## Configuration

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://queue:queue@localhost:5434/queue_db` | |
| `RABBITMQ_URL` | `amqp://clinilink:clinilink@localhost:5672/clinilink` | |
| `RABBITMQ_QUEUE` | `queue-resource-service.appointment-events` | declared by the broker, not the service |
| `REDIS_URL` | empty | empty = in-process updates (single instance only) |
| `AUTH_JWKS_URL` | empty | Keycloak JWKS URL; turns on signature checks |
| `AUTH_ISSUER`, `AUTH_AUDIENCE` | empty | checked when set |
| `AUTH_ALLOW_UNVERIFIED` | `false` | dev only, accepts unsigned tokens (no Keycloak yet) |
| `TIMEZONE` | `Europe/Paris` | for "today" and `estimated_time` |
| `RUN_MIGRATIONS` | `true` | run `alembic upgrade head` at container start |
| `CONSUMER_ENABLED` | `true` | `false` = HTTP only, no RabbitMQ consumer |
| `RABBITMQ_PREFETCH` | `10` | unacked messages per consumer |
| `LOG_LEVEL` | `INFO` | |
| `SEED_DEV_DATA` | `false` (`true` in compose) | dev only: adds the demo resources of doctor-availability-service's demo facilities |

[`.env.example`](.env.example) lists them with local values (no real secrets). Copy it to `.env` to run
the service outside Docker.

## Operations

All commands from this folder, on the standalone stack (`compose.yaml`).

| Task | Command |
|---|---|
| Start from scratch | `docker compose up -d --build --wait` (migrations run at start) |
| Check health | `curl localhost:8004/health/ready` → `UP`, or `DEGRADED` if RabbitMQ / Redis is down |
| Logs (one line per request / event, with `cid=` correlation ID) | `docker compose logs -f queue-resource-service` |
| Metrics | `curl localhost:8004/metrics`; the platform's Prometheus ([`monitoring/`](../monitoring)) scrapes it: http://localhost:9094 |
| Messages in error | RabbitMQ UI → Queues → `queue-resource-service.appointment-events.dlq` |
| Stop, keep the data | `docker compose stop` then `docker compose start` (or `down` / `up`: volumes are kept) |
| Reset everything (destroys queues and events, and the shared broker's data) | `docker compose down -v` |

**Unavailable service.** `docker compose ps` shows the health state; the container restarts on its own
(`restart: unless-stopped`) and the Docker healthcheck polls `/health/live` every 10 s. If it keeps
restarting, `docker compose logs queue-resource-service` shows why (usually the database). While the
service is down, RabbitMQ keeps the appointment events, and they are applied when it is back: queues
are stale, never lost.

**Several instances.** The service is stateless: the queues are in PostgreSQL, events are shared by
competing consumers on one RabbitMQ queue, and WebSocket updates go through Redis to every instance.
With more than one replica, set `RUN_MIGRATIONS=false` on all but one and put them behind the gateway /
a load balancer. Locally, `docker compose up -d --scale queue-resource-service=3` needs the
`ports:` mapping removed (one host port per container).

## Update and rollback

Versions are git tags `queue-resource-service/v<version>`, and `app/__init__.py` holds the version
(also shown by `/health/live`, `/metrics` and the OpenAPI document).

| Version | Changes | Migration |
|---|---|---|
| 1.0.0 | queues, events, WebSocket, standalone Docker, tests | `0001` |
| 1.1.0 | `/metrics`, OpenAPI / AsyncAPI contracts, bearer auth scheme in OpenAPI, version in `/health/live` | none (still `0001`) |

`scripts/update-rollback.sh 1.0.0 1.1.0` runs the whole check on the standalone stack: it builds both
images from their tags, starts 1.0.0, books an appointment through RabbitMQ, updates to 1.1.0, then
rolls back to 1.0.0, checking the version, readiness and that the queue is intact after each switch.

By hand:

```bash
git archive queue-resource-service/v1.1.0:queue-resource-service | docker build -t clinilink/queue-resource-service:1.1.0 -
QUEUE_SERVICE_VERSION=1.1.0 docker compose up -d --no-build --wait queue-resource-service   # update
QUEUE_SERVICE_VERSION=1.0.0 docker compose up -d --no-build --wait queue-resource-service   # rollback
```

- **Downtime:** one container is recreated, so the API and WebSockets are unavailable for a few
  seconds (the script measures it). With two or more instances behind the gateway, update them one
  at a time for no downtime.
- **In-flight work:** events are acked only after their commit, so a message being processed during
  the switch is redelivered and applied once. WebSocket clients reconnect and get a fresh snapshot.
- **API compatibility:** 1.1.0 only adds `/metrics` and a `version` field in `/health/live`; `/api/v1`
  is unchanged, so both versions can run side by side.
- **Data migrations:** 1.0.0 → 1.1.0 has none, so rollback is direct. When a version adds a migration,
  roll back by first running its `downgrade` with the new image
  (`docker compose run --rm -e RUN_MIGRATIONS=false queue-resource-service alembic downgrade <previous revision>`), then
  starting the old image. The tests run every migration up and down. If a downgrade would lose data,
  restore the database backup taken before the update instead
  (`docker compose exec queue-db pg_dump -U queue queue_db > backup.sql`).

## CI

[`.github/workflows/queue-resource-service.yml`](../.github/workflows/queue-resource-service.yml) runs on
changes to this folder: the test suite (with PostgreSQL, RabbitMQ and Redis), then builds the runtime
image and checks it starts. On a `queue-resource-service/v*` tag it pushes the image to
`ghcr.io/<owner>/clinilink-queue-resource-service:<version>`.

## Requirements

- FR9, FR19–FR21, NFR9
