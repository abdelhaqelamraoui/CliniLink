# Notification Service

Sends email and in-app notifications (class diagram CD8 · FR22, FR23, FR24 · NFR3).

Python 3.12 · FastAPI · SQLAlchemy (async) · PostgreSQL · RabbitMQ (aio-pika) · SMTP (aiosmtplib). Port **8007**.

## Responsibilities

- Booking confirmations, appointment reminders, absence and change alerts
- Channels: email (through the email provider) and in-app
- Schedule reminders and retry failed sends

## How it works

```
RabbitMQ ──► EventConsumer ──► NotificationService.on_appointment_event / on_doctor_absence
                                   │  creates Notification rows (PENDING, scheduledAt)
                                   ▼
                              Notification DB
                                   ▲
Dispatcher loop (every 5 s) ──► dispatch_pending() + retry_failed() ──► Sender
                                                                       ├─ EmailSender  → SMTP
                                                                       └─ InAppSender  → visible via GET /notifications
```

| Event received | Notifications created |
|---|---|
| `AppointmentEvent` BOOKED | BOOKING_CONFIRMATION now + APPOINTMENT_REMINDER at start −24 h and −2 h |
| `AppointmentEvent` RESCHEDULED | CHANGE_ALERT now, old reminders removed, new reminders scheduled |
| `AppointmentEvent` CANCELLED / AUTO_CANCELLED_LATE | CHANGE_ALERT now, reminders removed |
| `AppointmentEvent` CANCELLED_DOCTOR_ABSENT | ABSENCE_ALERT to the patient, reminders removed |
| `AppointmentEvent` CHECKED_IN / COMPLETED | pending reminders removed |
| `DoctorAbsenceRecorded` | ABSENCE_ALERT (confirmation) to the doctor |

Each notification is created once per channel: always IN_APP, plus EMAIL when the event carries an email address.

**Reliability (NFR3)**
- Durable queue `notification-service`, bound to the topic exchange `clinilink.events` (`appointment.event`, `doctor.absence.recorded`).
- Invalid messages, and messages that fail twice, go to the dead-letter queue `notification-service.dlq` (exchange `clinilink.dlx`).
- Idempotent consumer: each `eventId` is stored in `processed_events` in the same transaction as the notifications, so a redelivered event is ignored.
- A failed send becomes FAILED with `retryCount + 1` and is retried with exponential backoff (30 s, 60 s, 120 s…) up to `MAX_RETRIES` (5).
- The dispatcher locks rows with `FOR UPDATE SKIP LOCKED`, so several replicas can run without sending twice.

## REST API (through the API Gateway)

The gateway validates the JWT and forwards `X-User-Id` (and `X-User-Roles`) to the service.

| Method | Path | Description |
|---|---|---|
| GET | `/notifications?unread_only=&limit=&offset=` | Current user's in-app notifications |
| GET | `/notifications/unread-count` | `{"unread": n}` |
| PATCH | `/notifications/{id}/read` | Mark one as read |
| POST | `/notifications/read-all` | Mark all as read |
| GET | `/admin/notifications?status=&recipient_id=` | Back-office (STAFF/ADMIN/SUPER_ADMIN) |
| GET | `/health` | Health check |

OpenAPI docs: http://localhost:8007/docs

## Data model (CD8)

`Notification(id, recipientId, type, channel, content, scheduledAt, status, retryCount)`, plus implementation fields:
`subject`, `recipientEmail`, `appointmentId` (to cancel reminders), `sentAt`, `readAt`, `lastError`, `createdAt`.

Enums: `NotificationType` BOOKING_CONFIRMATION, APPOINTMENT_REMINDER, ABSENCE_ALERT, CHANGE_ALERT ·
`Channel` EMAIL, IN_APP · `NotificationStatus` PENDING, SENT, FAILED.

## Run

```bash
# whole stack (Postgres, service, and the shared RabbitMQ and Mailpit from ../message-broker and ../mailpit)
docker compose up -d --build
python scripts/publish_event.py booked --email patient@example.com   # needs: pip install aio-pika
# emails:   http://localhost:8025   RabbitMQ UI: http://localhost:15672 (clinilink/clinilink)

# locally
python -m venv .venv && .venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8007

# tests (SQLite in memory, no broker needed)
pytest
```

## Events

- Publishes: none
- Consumes: AppointmentEvent, DoctorAbsenceRecorded (contracts in [/shared](../shared/README.md))

## Requirements

- FR22–FR24, NFR3
