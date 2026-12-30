# Medical Records Service (MS5)

Medical reports written by doctors after a consultation (FR11, FR17).

## Rules

- Only the visit's doctor writes its report, once, after the visit is `COMPLETED`.
  - appointment-service is asked first. The version on master also gives the patient's and
    doctor's names, the specialty and the facility, which are kept with the report.
  - A second report gets `409 REPORT_EXISTS`; a visit not completed gets `409 NOT_COMPLETED`.
- A new report follows Table 23 of the architecture document. Text is trimmed before it is
  measured. Reports written before these limits stay readable.

  | Field | Rule |
  |---|---|
  | `diagnosis` | required, 5 to 1000 characters |
  | `prescription` | optional, at most 2000 characters |
  | `doctor_notes` | optional, at most 3000 characters |
  | `follow_up_recommended` | `true`, `false` or `null` (not stated) |
  | `notes` | optional, at most 10000 characters; not in Table 23, used by the frontend |

- Who reads a report:
  - its patient (role `PATIENT`), without `doctor_notes`;
  - its author (role `DOCTOR`), completely;
  - nobody else: `STAFF`, `ADMIN` and `SUPER_ADMIN` give no access until the team defines a
    permission (Table 27). One report answers `404`, a list `403`.
- `report.created` tells notification-service to inform the patient. It carries identifiers
  only, never medical content.

## API (`/api/v1`, through the gateway)

| Route | Who |
|---|---|
| `POST /reports` `{appointmentId, diagnosis, prescription?, notes?, doctorNotes?, followUpRecommended?}` | the visit's doctor |
| `GET /patients/me/reports` | the signed-in patient (path of the architecture document) |
| `GET /reports/me` | the same, used by the frontend |
| `GET /reports?doctorId=` | that doctor |
| `GET /reports/pending` | the signed-in doctor: completed visits without a report |
| `GET /reports/{id}` | its patient, its author |
| `GET /patients/{id}/reports` | that patient |

Requests accept camelCase and snake_case names; answers are camelCase. `doctorNotes` is `null` for
the patient. Errors are Problem Details with a `code`.

### Open decisions

- `doctor_notes` and `notes`: the architecture document does not say whether they are the same
  field or whether patients may read `doctor_notes`. They are separate here, and only `notes` is
  shown to the patient.
- `follow_up_recommended` is mandatory in Table 23. It is optional here because the frontend form
  does not send it yet.
- Staff and administrator access, see Rules.

## Structure

The layers of appointment-service; dependencies point inwards (`tests/domain/test_layers.py`).

| Package | Content |
|---|---|
| `app/domain` | `MedicalReport` and its rules, `Visit`, repository interfaces |
| `app/application` | use cases, access rules (`access.py`), unit of work and appointment-service interfaces |
| `app/infrastructure` | SQLAlchemy repositories and unit of work |
| `app/presentation` | routes, schemas, dependency injection |

Technical modules stay at the top of `app`: tokens (`auth.py`), the appointment-service client
(`appointments.py`), errors, configuration, database, tables (`models.py`), consumer and relay.

## Calls and events

- Calls appointment-service directly on the Docker network. `MS5_INTERNAL_TOKEN` selects the
  version of its internal API:

  | | Not set: appointment-service on master | Set: `feature/appointment-service` |
  |---|---|---|
  | Route | `GET /internal/v1/appointments/{id}` | `GET /internal/v1/appointments/{id}/verify-completion?doctor_id=` |
  | Credential | Keycloak client `medical-records-service`, secret `RECORDS_KC_CLIENT_SECRET` (the same in `user-auth-service/.env`) | `MS5_INTERNAL_TOKEN`, at least 32 characters, the same in appointment-service |
  | Patient and date | the answer | the visit's `appointment.completed` event; `503` until it arrives |
  | Names, specialty, facility | the answer | empty: that version does not provide them |
  | Unknown or another doctor's visit | `404 NOT_FOUND` | `409 NOT_COMPLETED`: the answer is only yes or no |

  Both compare the visit's `doctor_id` with the token's `sub`. That version reads the doctor and
  patient from the claims named by `JWT_DOCTOR_ID_CLAIM` and `JWT_PATIENT_ID_CLAIM`, which must
  give the same identifiers.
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
pytest          # SQLite in memory, fake appointment-service
ruff check .
```

`tests/integration` needs real servers and is skipped without them. Each run creates its own
database, exchanges and queues, and removes them:

```bash
export TEST_DATABASE_URL=postgresql+psycopg://medical_user:local_dev_password@localhost:5439/postgres
export TEST_RABBITMQ_URL=amqp://clinilink:clinilink@localhost:5672/clinilink
pytest tests/integration
```

Run from the repository checkout, so the tests can validate events against
`../shared/events/schemas`.
