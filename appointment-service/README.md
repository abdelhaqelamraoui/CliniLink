
# Appointment Management Service (MS3)

FastAPI microservice responsible for managing patient appointments in CliniLink.

## Responsibilities

- Create and reserve appointments.
- Prevent overlapping reservations for the same doctor.
- Reschedule and cancel appointments.
- Complete and check in appointments.
- Retrieve patient appointment history.
- Retrieve a doctor's daily appointments.
- Verify appointment completion for internal services.
- Detect conflicts with proposed doctor availability changes.
- Automatically expire overdue appointments.
- Publish appointment events through a transactional outbox.

MS3 owns appointment records and appointment lifecycle management. Doctor schedules and consultation prices belong to MS2. Queue and resource management belong to MS4.

## Architecture

The service follows Domain-Driven Design and layered architecture.

- `domain`: appointment entities, value objects, business rules and exceptions.
- `application`: use cases, DTOs and interfaces.
- `infrastructure`: PostgreSQL persistence, RabbitMQ, external services and workers.
- `presentation`: FastAPI routes, schemas, dependencies and authentication.

MS3 owns its database and does not access another microservice's database directly.

## Requirements

- Python 3.13
- PostgreSQL
- RabbitMQ
- Docker Desktop for containerized execution

## Configuration

Create a local `.env` file using `.env.example` as a reference.

Important settings:

- `DATABASE_URL`: PostgreSQL connection.
- `RABBITMQ_URL`: RabbitMQ connection.
- `MS2_BASE_URL`: MS2 service address.
- `MS2_TIMEOUT_SECONDS`: MS2 request timeout.
- `JWT_ISSUER`, `JWT_AUDIENCE`, `JWT_JWKS_URL`: JWT verification.
- `JWT_PATIENT_ID_CLAIM`, `JWT_DOCTOR_ID_CLAIM`: identity claim names.
- `MS2_INTERNAL_TOKEN`, `MS5_INTERNAL_TOKEN`: credentials accepted for internal requests.
- `MS3_TO_MS2_INTERNAL_TOKEN`: credential sent by MS3 to MS2.
- `APPOINTMENT_EXPIRATION_INTERVAL_SECONDS`: expiration worker interval.
- `OUTBOX_POLL_INTERVAL_SECONDS`: outbox dispatcher interval.

Use matching internal-service credentials on both sides of each integration. Coordinate JWT claim names and identity propagation with the Gateway and Keycloak teams.

Do not commit `.env`, passwords, tokens or private keys.

### Docker networking

Container connection URLs must use addresses reachable from inside the container.

- With Docker Desktop and services running on the host, use `host.docker.internal` instead of `localhost` or `127.0.0.1`.
- With a shared Docker Compose network, use the corresponding service names.
- Do not copy real credentials into the Docker image.

## Database migrations

Apply migrations:

```bash
python -m alembic upgrade head
```

Check the current migration revision:

```bash
python -m alembic current
```

## Run the API locally

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Start the API:

```bash
uvicorn app.main:app --reload
```

The API is available at `http://localhost:8000`.

Health check: `GET /health`

## Background workers

The API and the two workers run as independent processes.

### Appointment expiration worker

```bash
python -m app.infrastructure.workers.expire_appointments_worker
```

The worker checks for overdue appointments every 60 seconds by default. Configure the interval with `APPOINTMENT_EXPIRATION_INTERVAL_SECONDS`.

### Transactional outbox worker

```bash
python -m app.infrastructure.workers.dispatch_outbox_worker
```

The worker polls the outbox every 2 seconds by default. Configure the interval with `OUTBOX_POLL_INTERVAL_SECONDS`.

Run only one continuous outbox dispatcher instance with the current dispatching strategy.

Both workers support graceful shutdown through SIGINT and SIGTERM.

## Tests

Run the complete test suite:

```bash
python -m pytest -q
```

Run the expiration worker tests:

```bash
python -m pytest -q tests/infrastructure/workers/test_expire_appointments_worker.py
```

## Docker

The service uses one Docker image for three independent processes:

1. FastAPI application.
2. Appointment expiration worker.
3. Transactional outbox worker.

PostgreSQL and RabbitMQ must be running and reachable before starting the service. Supply runtime configuration through `.env`; credentials are not copied into the image.

### Build the image

```bash
docker build -t clinilink-appointment-service:local .
```

### Run database migrations

Configure the database URL in `.env` so the container can reach PostgreSQL.

```bash
docker run --rm --env-file .env \
  clinilink-appointment-service:local \
  python -m alembic upgrade head
```

### Start the API

```bash
docker run -d \
  --name clinilink-appointment-api \
  --env-file .env \
  -p 8000:8000 \
  clinilink-appointment-service:local
```

Check the health endpoint:

```bash
curl http://localhost:8000/health
```

### Start the expiration worker

```bash
docker run -d \
  --name clinilink-appointment-expiration-worker \
  --no-healthcheck \
  --env-file .env \
  clinilink-appointment-service:local \
  python -m app.infrastructure.workers.expire_appointments_worker
```

### Start the outbox worker

```bash
docker run -d \
  --name clinilink-appointment-outbox-worker \
  --no-healthcheck \
  --env-file .env \
  clinilink-appointment-service:local \
  python -m app.infrastructure.workers.dispatch_outbox_worker
```

The worker containers use `--no-healthcheck` because the image health check targets the API HTTP endpoint.

### Inspect containers and logs

```bash
docker ps
docker logs clinilink-appointment-api
docker logs clinilink-appointment-expiration-worker
docker logs clinilink-appointment-outbox-worker
```

### Stop the containers

```bash
docker stop \
  clinilink-appointment-api \
  clinilink-appointment-expiration-worker \
  clinilink-appointment-outbox-worker
```

## Inter-service integration

| Integration | MS3 responsibility |
|---|---|
| MS2 → MS3 | Provide appointment conflict information when doctor availability changes. |
| MS3 → MS2 | Check doctor availability and consultation price before reservation. |
| MS5 → MS3 | Verify appointment completion and doctor ownership. |
| MS3 → MS4 | Publish appointment lifecycle events through RabbitMQ. |

MS3 does not own doctor schedules, queue management, medical records or user authentication.

## Integration status and coordination

- **MS2:** The availability client and internal conflict endpoint are implemented. Live integration awaits MS2 deployment and agreement on request, response and authentication contracts.
- **MS4:** MS3 publishes appointment events through the transactional outbox. Consumer integration awaits agreement on event names, payloads, routing keys and queue bindings.
- **MS5:** The internal appointment-completion verification endpoint is implemented. Live integration awaits agreement on request, response and authentication contracts.
- **Gateway and Keycloak:** JWT verification and ownership checks are implemented in MS3. The team must agree on identity claim names and how authenticated user identity is propagated to services.

Each microservice must use its own database. Cross-service communication must use agreed APIs or RabbitMQ events, not direct access to another service's database.

These integrations are prepared on the MS3 side. They are not end-to-end verified until the other services and shared contracts are available.
