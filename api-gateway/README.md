# API Gateway

Single public entry point for the Patient Web/Mobile App, the Doctor Portal and the Back-office.
Clients reach the services only through the gateway, under `/api/v1`. The gateway holds no business
logic: ownership and role checks stay in the services.

- Routes requests to the seven microservices over the private Docker network
- Bounded upstream timeout (2 s), up to 2 retries with backoff and jitter for safe (read) requests
- Adds an `X-Correlation-ID` (kept from the client when valid, otherwise a UUID v4) to the forwarded
  request, the response and every error
- Errors as RFC 7807 Problem Details with a `code` and `correlation_id`; 502 / 503 / 504 when a
  service answers badly, is down or is too slow

## Routes

Paths are relative to `/api/v1`. The first matching rule wins.

| Public path | Service |
|---|---|
| `/auth/**`, `/users/**`, `/admin/users/**`, `/admin/staff/**` | MS1 user-auth-service |
| `/doctors/{id}/appointments/**`, `/patients/{id}/appointments/**`, `/appointments/**` | MS3 appointment-service |
| `/doctors/{id}/ratings/**`, `/ratings/**`, `/feedback/**` | MS6 feedback-service |
| `/doctors/**`, `/facilities/**` | MS2 doctor-availability-service |
| `/patients/{id}/reports/**`, `/reports/**` | MS5 medical-records-service |
| `/queues/**`, `/resources/**`, `/ws/queues/**` | MS4 queue-resource-service |
| `/notifications/**`, `/admin/notifications/**` | MS7 notification-service |

Anything else under `/api/v1` gets `404 NOT_FOUND`. Paths with `.`, `..` or empty segments are
never forwarded.

## Endpoints of the gateway itself

| Path | Meaning |
|---|---|
| `GET /health`, `GET /health/live` | Liveness: the process runs |
| `GET /health/ready` | Readiness: the gateway can serve requests |

## Run

```bash
cp .env.example .env
docker compose up -d --build          # alone: every route answers 503 (no services to reach)
# whole platform, from the repository root:
docker compose up -d --build
```

Settings are environment variables, listed with their defaults in [`.env.example`](.env.example).
No secrets are needed by the gateway; never commit a `.env`.
