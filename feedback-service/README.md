# Feedback Service (MS6)

Patients rate their completed visits (FR18).

## Rules

- Only the patient of a visit rates it, once, after it is `COMPLETED`.
  - The visit is checked with appointment-service before the rating is stored.
  - A second rating gets `409 ALREADY_RATED`; a visit not completed gets `409 NOT_COMPLETED`.
  - Somebody else's visit answers `404`, like a missing one.
- 1 to 5 stars, and an optional comment (up to 1000 characters).
- The score goes out in `doctor.rated`; doctor-availability-service keeps the doctor's average.
  The comment stays in this service.

## API (`/api/v1`, through the gateway)

| Route | Who |
|---|---|
| `POST /ratings` `{appointmentId, stars, comment?}` | the visit's patient |
| `GET /ratings/me` | the signed-in patient |
| `GET /doctors/{id}/ratings?limit=&offset=` | anyone: average, count, stars, comments and visit dates, no patient identity |

Errors are Problem Details with a `code`.

## Calls and events

- Calls appointment-service `GET /internal/v1/appointments/{id}` directly on the Docker network,
  with its own Keycloak client `feedback-service` (client credentials, secret
  `FEEDBACK_KC_CLIENT_SECRET`, the same in `user-auth-service/.env`).
- Publishes `doctor.rated` through a transactional outbox. Consumes nothing.

## Run

```bash
cp .env.example .env   # then set FEEDBACK_KC_CLIENT_SECRET
docker compose up -d --build
```

The whole platform starts with `../run.sh`. Migrations (Alembic) run at start-up.

- API docs: http://localhost:8005/api/v1/ratings/docs
- Health: `/health/live`, `/health/ready`

## Tests

```bash
pip install -r requirements-dev.txt
pytest          # SQLite in memory, fake appointment-service and tokens
ruff check .
```

Run from the repository checkout, so the tests can validate events against
`../shared/events/schemas`.
