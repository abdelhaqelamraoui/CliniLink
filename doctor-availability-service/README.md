# Doctor & Availability Service (MS2)

Doctor profiles, facilities, working hours, absences, prices and free slots.

Requirements: FR2, FR13–FR15, FR24.

## Responsibilities

- Search doctors by name, facility, city, specialty, price and rating
- Define working hours per weekday. A change is refused (409 `WORKING_HOURS_CONFLICT`) while a
  booked appointment would fall outside the new hours. Staff move or cancel it first.
- Set consultation prices
- Record absences. This publishes `doctor.absence_recorded`; appointment-service then cancels
  the appointments in the range.
- List free slots, using its own copy of booked slots kept from `appointment.*` events
- Keep each doctor's average rating up to date from `doctor.rated`

A doctor's `id` is their account id in user-auth-service (the Keycloak `sub`).

## Run

```bash
cp .env.example .env
docker compose up -d --build
```

The whole platform starts with `../run.sh`. Migrations run at start-up (`RUN_MIGRATIONS`,
default true). `SEED_DEV_DATA=true` creates the demo facilities and doctors. The first doctor
is the dev account doctor@clinilink.test.

- API docs: http://localhost:8002/api/v1/doctors/docs
- Health: `/health/live`, `/health/ready` (database and broker)

## API (`/api/v1`, through the gateway)

| Route | Who |
|---|---|
| `GET /doctors?query=&specialty=&city=&maxPrice=&minRating=` | public |
| `GET /doctors?includeInactive=true` | STAFF, ADMIN, SUPER_ADMIN |
| `GET /doctors/cities`, `GET /doctors/{id}`, `GET /doctors/{id}/slots?from=&days=` | public |
| `GET /facilities`, `GET /facilities/{id}` | public |
| `POST /doctors`, `POST /facilities` | ADMIN, SUPER_ADMIN |
| `PATCH /doctors/{id}` | the doctor (bio, languages) or ADMIN (every field, including `active`) |
| `GET/PUT /doctors/{id}/working-hours`, `PUT /doctors/{id}/price` | the doctor, or staff |
| `GET/POST /doctors/{id}/absences`, `DELETE /doctors/{id}/absences/{absenceId}` | the doctor, or staff |

Slot times are clinic-local (`CLINIC_TIMEZONE`, Europe/Paris) ISO 8601 times with an offset.
Errors use Problem Details with a `code`.

## Internal (`/internal/v1`, service to service, not routed by the gateway)

`GET /internal/v1/doctors/{id}/slot-check?date=YYYY-MM-DD&start=HH:MM` tells appointment-service
whether a slot is inside the doctor's schedule (`bookable`, `reason`, `price`, `facility_id`). It
takes Keycloak service-account tokens of the clients listed in `INTERNAL_CLIENT_IDS` (default
`appointment-service`). Whether the slot is already taken is checked by appointment-service.

## Events

- **Publishes** (transactional outbox, relay in the same process): `doctor.absence_recorded`
- **Consumes**:
  - `doctor-availability-service.appointment-events` (`appointment.*`): the booked-slot copy and
    the count of completed visits;
  - `doctor-availability-service.doctor-rated` (`doctor.rated`): the average rating.

Duplicates (`event_id`) and older versions (`aggregate_version`) are ignored. Invalid messages
go to the dead-letter queue.

## Data

PostgreSQL `doctor_db`: facilities, doctors, working_days, absences, booked_slots, ratings,
processed_events, outbox. Migrations are in `migrations/` (Alembic).

## Tests

```bash
pip install -r requirements-dev.txt
pytest          # SQLite in memory: no database, broker or Keycloak needed
ruff check .
```
