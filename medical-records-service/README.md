# Medical Records Service (MS5)

Medical reports written by doctors after a consultation (FR11, FR17).

## Rules

- Only the visit's doctor writes its report, once, after the visit is `COMPLETED`.
  - appointment-service is asked first; it also gives the patient's and doctor's names, the
    specialty and the facility, which are kept with the report.
  - A second report gets `409 REPORT_EXISTS`; a visit not completed gets `409 NOT_COMPLETED`.
- A report has a diagnosis (required), a prescription and notes.
- Only the patient, the author and staff read a report. For anybody else it answers `404`.
- `report.created` carries identifiers only, never medical content. No service consumes it
  yet (a report notification is not in class diagram CD8).

## API (`/api/v1`, through the gateway)

| Route | Who |
|---|---|
| `POST /reports` `{appointmentId, diagnosis, prescription?, notes?}` | the visit's doctor |
| `GET /reports/me` | the signed-in patient |
| `GET /reports?doctorId=` | that doctor, staff |
| `GET /reports/pending` | the signed-in doctor: completed visits without a report |
| `GET /reports/{id}` | its patient, its author, staff |
| `GET /patients/{id}/reports` | that patient, staff |

Errors are Problem Details with a `code`.

## Calls and events

- Calls appointment-service `GET /internal/v1/appointments/{id}` directly on the Docker network,
  with its own Keycloak client `medical-records-service` (client credentials, secret
  `RECORDS_KC_CLIENT_SECRET`, the same in `user-auth-service/.env`).
- Publishes `report.created` through a transactional outbox.
- Consumes `medical-records-service.appointment-completed` (`appointment.completed`) into a
  projection of completed visits, which `GET /reports/pending` reads. Processed event ids are
  stored in an inbox.

## Run

```bash
cp .env.example .env   # then set RECORDS_KC_CLIENT_SECRET
docker compose up -d --build
```

The whole platform starts with `../run.sh`. Migrations (Alembic) run at start-up.

- API docs: http://localhost:8006/api/v1/reports/docs
- Health: `/health/live`, `/health/ready` (database and broker)

## Tests

```bash
pip install -r requirements-dev.txt
pytest          # SQLite in memory, fake appointment-service and tokens
ruff check .
```

Run from the repository checkout, so the tests can validate events against
`../shared/events/schemas`.
