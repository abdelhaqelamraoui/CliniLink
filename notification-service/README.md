# Notification Service

Sends email and in-app notifications (class diagram CD8 · FR22, FR23, FR24 · NFR3).

Python 3.12 · FastAPI · SQLAlchemy (async) · PostgreSQL · RabbitMQ (aio-pika) · SMTP (aiosmtplib). Port **8007**.

## Responsibilities

- Booking confirmations, appointment reminders, absence and change alerts
- Channels: email (through the email provider) and in-app
- Schedule reminders and retry failed sends

## How it works

```
RabbitMQ (3 queues) ──► EventConsumer ──► NotificationService.handle(kind, envelope)
                                              │  ◄── names and emails: user-auth-service
                                              │      GET /internal/v1/users/{id}/contact
                                              │  creates Notification rows (PENDING, scheduledAt)
                                              ▼
                                         Notification DB
                                              ▲
Dispatcher loop (every 5 s) ──► dispatch_pending() + retry_failed() ──► Sender
                                                                       ├─ EmailSender  → SMTP
                                                                       └─ InAppSender  → visible via GET /notifications
```

Events use the common envelope of [shared/events/event-catalog.md](../shared/events/event-catalog.md) and carry
identifiers only. Appointment dates and times are clinic-local (`CLINIC_TIMEZONE`, Europe/Paris).

| Event received | Notifications created |
|---|---|
| `appointment.booked` | BOOKING_CONFIRMATION now + APPOINTMENT_REMINDER at start −24 h and −2 h |
| `appointment.rescheduled` | CHANGE_ALERT now, old reminders removed, new reminders scheduled |
| `appointment.cancelled` / `appointment.auto_cancelled_late` | CHANGE_ALERT now, reminders removed |
| `appointment.cancelled_doctor_absent` | ABSENCE_ALERT to the patient, reminders removed |
| `appointment.checked_in` / `completed` / `no_show` / `expired` | pending reminders removed, no message |
| `doctor.absence_recorded` | ABSENCE_ALERT (confirmation) to the doctor |
| `report.created` | REPORT_AVAILABLE to the patient |

Each notification is created once per channel: always IN_APP, plus EMAIL when user-auth-service returns an
email address (only for an active account).

**Contact details.** For each recipient the service calls user-auth-service's
`GET /internal/v1/users/{id}/contact`, with a token of its own Keycloak service account (client
`notification-service`, client-credentials grant, secret `NOTIFICATION_KC_CLIENT_SECRET`). Answers are cached for
`CONTACT_CACHE_SECONDS` (300). If user-auth-service or Keycloak cannot answer, the event is retried.

**Reliability (NFR3)**
- Consumes the quorum queues declared in `message-broker/definitions.json`:
  `notification-service.appointment-events` (`appointment.*`), `notification-service.doctor-absence`
  (`doctor.absence_recorded`) and `notification-service.report-events` (`report.created`). The service declares
  nothing itself.
- Invalid messages are rejected to the queue's dead-letter queue (`<queue>.dlq`, exchange `clinilink.dlx`);
  transient failures are requeued and dead-lettered after 3 deliveries (`x-delivery-limit`).
- Idempotent consumer: each `event_id` is stored in `processed_events` in the same transaction as the
  notifications, so a redelivered event is ignored.
- Out-of-order events: the last applied `aggregate_version` per aggregate is stored in `aggregate_versions`; an
  older event (for example a booking that arrives after its cancellation) is ignored.
- A failed send becomes FAILED with `retryCount + 1` and is retried with exponential backoff (30 s, 60 s, 120 s…) up to `MAX_RETRIES` (5).
- The dispatcher locks rows with `FOR UPDATE SKIP LOCKED`, so several replicas can run without sending twice.

## REST API (through the API Gateway)

Every request carries the caller's Keycloak access token. The gateway validates it and forwards it; this service
validates it again (signature from `AUTH_JWKS_URL`, issuer `AUTH_ISSUER`, audience `clinilink-api`) and reads the
user and roles from it. Identity headers such as `X-User-Id` are ignored.

| Method | Path | Description |
|---|---|---|
| GET | `/notifications?unread_only=&limit=&offset=` | Current user's in-app notifications |
| GET | `/notifications/unread-count` | `{"unread": n}` |
| PATCH | `/notifications/{id}/read` | Mark one as read |
| POST | `/notifications/read-all` | Mark all as read |
| GET | `/admin/notifications?status=&recipient_id=` | Back-office (STAFF/ADMIN/SUPER_ADMIN) |
| GET | `/health` | Health check (`broker`: UP when the consumer is connected) |

OpenAPI docs: http://localhost:8007/docs

## Data model (CD8)

`Notification(id, recipientId, type, channel, content, scheduledAt, status, retryCount)`, plus implementation fields:
`subject`, `recipientEmail`, `appointmentId` (to cancel reminders), `sentAt`, `readAt`, `lastError`, `createdAt`.

Enums: `NotificationType` BOOKING_CONFIRMATION, APPOINTMENT_REMINDER, ABSENCE_ALERT, CHANGE_ALERT, REPORT_AVAILABLE ·
`Channel` EMAIL, IN_APP · `NotificationStatus` PENDING, SENT, FAILED.

## Run

The service needs Keycloak and user-auth-service for contact details, so run it with the whole platform:

```bash
# from the repository root
./run.sh up
# publish a test event in the contract format (patient and doctor default to the dev accounts)
docker run --rm --network clinilink_default -v "$PWD/notification-service/scripts":/s \
  clinilink/notification-service:dev python /s/publish_event.py booked \
  --url amqp://clinilink:clinilink@rabbitmq:5672/clinilink
# emails: http://localhost:8025   RabbitMQ UI: http://localhost:15672 (clinilink/clinilink)

# tests (SQLite in memory, no broker, Keycloak or user-auth-service needed)
pip install -r requirements.txt
pytest
```

`NOTIFICATION_KC_CLIENT_SECRET` must have the same value in `notification-service/.env` and
`user-auth-service/.env` (Keycloak reads it there when it imports the realm).

## Events

- Publishes: none
- Consumes: `appointment.*`, `doctor.absence_recorded`, `report.created`
  ([event catalog](../shared/events/event-catalog.md))

## Requirements

- FR22–FR24, NFR3
