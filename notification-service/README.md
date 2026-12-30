# Notification Service

Sends email and in-app notifications (class diagram CD8 · FR22, FR23, FR24 · NFR3).

Python 3.12 · FastAPI · SQLAlchemy (async) · PostgreSQL · RabbitMQ (aio-pika) · SMTP (aiosmtplib). Port **8007**.

## Responsibilities

- Booking confirmations, appointment reminders, absence and change alerts
- Channels: email (through the email provider) and in-app
- Schedule reminders and retry failed sends

## How it works (CD8)

```
RabbitMQ (2 queues) ──► EventConsumer ──► NotificationService
                                            onAppointmentEvent / onDoctorAbsence / scheduleReminder
                                              │  ◄── names: user-auth-service
                                              │  creates Notification rows (PENDING, scheduledAt)
                                              ▼
                                         Notification DB
                                              ▲
Dispatcher loop (every 5 s) ──► dispatch_pending() + retryFailed() ──► Sender
                                                                      ├─ EmailSender  → SMTP
                                                                      └─ InAppSender  → GET /notifications
```

| Event received | Notifications created |
|---|---|
| `appointment.booked` | BOOKING_CONFIRMATION now + APPOINTMENT_REMINDER at start −24 h and −2 h |
| `appointment.rescheduled` | CHANGE_ALERT to the patient and the doctor, old reminders removed, new reminders scheduled |
| `appointment.cancelled` / `appointment.auto_cancelled_late` | CHANGE_ALERT to the patient and the doctor, reminders removed |
| `appointment.cancelled_doctor_absent` | ABSENCE_ALERT to the patient, reminders removed |
| `doctor.absence_recorded` | ABSENCE_ALERT (confirmation) to the doctor |
| other `appointment.*` events | nothing |

Each notification is created once per channel: always IN_APP, plus EMAIL when the person has an email address.
Appointment dates and times in events are clinic-local (`CLINIC_TIMEZONE`, Europe/Paris).

**Contact details.** Events carry identifiers only. The service asks user-auth-service
(`GET /internal/v1/users/{id}/contact`) with its own Keycloak service account (client `notification-service`,
secret `NOTIFICATION_KC_CLIENT_SECRET`): for the names when it writes a notification, and for the address when
EmailSender sends it.

**Reliability (NFR3)**
- Queues (declared in `message-broker/definitions.json`): `notification-service.appointment-events`
  (`appointment.*`) and `notification-service.doctor-absence` (`doctor.absence_recorded`).
- A message is acknowledged after the database commit. A malformed one goes to the dead-letter queue; a temporary
  failure is retried, and dead-lettered after 3 deliveries.
- Idempotent consumer: each `event_id` is stored in `processed_events`, so a redelivered event is ignored.
- A failed send becomes FAILED with `retryCount + 1`, and `retryFailed()` tries again after 30 s, 60 s, 120 s…
  up to `MAX_RETRIES` (5).

## REST API (through the API Gateway)

The gateway validates the access token and sets `X-User-Id`.

| Method | Path | Description |
|---|---|---|
| GET | `/notifications?limit=&offset=` | Current user's delivered in-app notifications |
| GET | `/health` | Health check |

## Data model (CD8)

`Notification(id, recipientId, type, channel, content, scheduledAt, status, retryCount)`, plus `appointmentId`
(the `apptId` of `scheduleReminder`, so a cancellation can remove its reminders).

Enums: `NotificationType` BOOKING_CONFIRMATION, APPOINTMENT_REMINDER, ABSENCE_ALERT, CHANGE_ALERT ·
`Channel` EMAIL, IN_APP · `NotificationStatus` PENDING, SENT, FAILED.

## Run

```bash
# from the repository root
./run.sh up
# publish a test event (patient and doctor default to the dev accounts)
docker run --rm --network clinilink_default -v "$PWD/notification-service/scripts":/s \
  clinilink/notification-service:dev python /s/publish_event.py booked \
  --url amqp://clinilink:clinilink@rabbitmq:5672/clinilink
# emails: http://localhost:8025   RabbitMQ UI: http://localhost:15672 (clinilink/clinilink)

# tests (SQLite in memory, nothing else needed)
pip install -r requirements.txt
pytest
```

`NOTIFICATION_KC_CLIENT_SECRET` must have the same value in `notification-service/.env` and
`user-auth-service/.env`.

## Events

- Publishes: none
- Consumes: `appointment.*`, `doctor.absence_recorded` ([event catalog](../shared/events/event-catalog.md))

## Requirements

- FR22–FR24, NFR3
