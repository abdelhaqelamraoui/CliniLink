
# Appointment Management Service (MS3)

FastAPI microservice responsible for managing patient appointments.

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

## Architecture

The service follows Domain-Driven Design and layered architecture.

- `domain`: appointment entities, value objects, rules and exceptions.
- `application`: use cases, DTOs and interfaces.
- `infrastructure`: PostgreSQL persistence, RabbitMQ, external services and workers.
- `presentation`: FastAPI routes, schemas, dependencies and authentication.

MS3 owns its appointment data. Doctor schedules and consultation prices are managed by MS2.

## Configuration

Create a local `.env` file using `.env.example` as a reference.

Important settings:

- `DATABASE_URL`: PostgreSQL connection.
- `RABBITMQ_URL`: RabbitMQ connection.
- `MS2_BASE_URL`: MS2 service address.
- `JWT_ISSUER`, `JWT_AUDIENCE`, `JWT_JWKS_URL`: JWT verification.
- Internal service tokens: service-to-service authentication.
- `APPOINTMENT_EXPIRATION_INTERVAL_SECONDS`: expiration worker interval.
- `OUTBOX_POLL_INTERVAL_SECONDS`: outbox dispatcher interval.

Do not commit `.env` or real credentials.

## Database migrations

Apply migrations:

```bash
python -m alembic upgrade head
```

## Run the API

```bash
uvicorn app.main:app --reload
```

## Background workers

Run the appointment expiration worker:

```bash
python -m app.infrastructure.workers.expire_appointments_worker
```

The worker checks for overdue appointments every 60 seconds by default.

Configure the interval through:

```dotenv
APPOINTMENT_EXPIRATION_INTERVAL_SECONDS=60
```

Run the transactional outbox dispatcher separately:

```bash
python -m app.infrastructure.workers.dispatch_outbox_worker
```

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

The service uses one image for three independent processes: the API, appointment expiration worker, and transactional outbox worker.

PostgreSQL and RabbitMQ must be running and reachable by the containers. Runtime configuration is supplied through `.env`; credentials are not copied into the image.

Build the image:

```bash
docker build -t clinilink-appointment-service:local .