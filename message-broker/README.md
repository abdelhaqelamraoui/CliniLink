# RabbitMQ

Message broker for asynchronous events between CliniLink services.
The whole topology is declared in `definitions.json` and loaded when the broker starts,
so services only connect, publish and consume. They do not declare exchanges or queues.

## Run

The broker is a Docker image (`clinilink/rabbitmq`) built from `Dockerfile`, with `rabbitmq.conf`
and `definitions.json` copied into it. It needs no files from the host.

```bash
# with compose (from this folder; copy .env.example to .env to change host ports)
docker compose up -d --build

# or the image on its own (from this folder)
docker build -t clinilink/rabbitmq:1.0 .
docker run -d -p 5672:5672 -p 15672:15672 -v rabbitmq-data:/var/lib/rabbitmq clinilink/rabbitmq:1.0
```

After changing `rabbitmq.conf` or `definitions.json`, rebuild the image (`--build`).

There is one broker for the whole platform. Every service's `compose.yaml` includes this folder's
`compose.yaml` and uses the project name `clinilink`, so a service started from its own folder
connects to the running broker instead of starting a second one.

- AMQP: `amqp://clinilink:clinilink@localhost:5672/clinilink`
- Management UI: http://localhost:15672 (user `clinilink`, password `clinilink`, dev only)

> **Security:** this single `clinilink` administrator account and the plaintext compose
> password are for local development only. Do not reuse them in staging or production.
> See [`docs/messaging/security.md`](../docs/messaging/security.md) for the least-privilege,
> TLS and credential recommendations.

## Contracts

- [Event catalog](../shared/events/event-catalog.md)
- [Event subscriptions](../shared/events/event-subscriptions.md)
- [JSON Schemas](../shared/events/schemas/)
- [Messaging architecture](../docs/messaging/architecture.md)
- [RabbitMQ topology](../docs/messaging/rabbitmq-topology.md)

## Topology

| Exchange | Type | Purpose |
|---|---|---|
| `clinilink.events` | topic | All domain events |
| `clinilink.dlx` | direct | Dead-letter exchange for messages that keep failing |

### Routing keys (published to `clinilink.events`)

| Event | Publisher | Routing key |
|---|---|---|
| Appointment events | appointment-service | `appointment.booked`, `appointment.rescheduled`, `appointment.cancelled`, `appointment.checked_in`, `appointment.completed`, `appointment.auto_cancelled_late`, `appointment.cancelled_doctor_absent`, `appointment.no_show`, `appointment.expired` |
| DoctorAbsenceRecorded | doctor-availability-service | `doctor.absence_recorded` |
| DoctorRated | feedback-service | `doctor.rated` |
| ReportCreated | medical-records-service | `report.created` |
| UserRegistered (proposed) | user-auth-service | `user.registered` (no consumer, no binding) |

The complete event contract is in [`shared/events/event-catalog.md`](../shared/events/event-catalog.md).
`appointment.booked` is the established project name; do not publish an additional
`appointment.created` for the same fact.

### Queues (one per independent consumer subscription)

| Queue | Consumer | Binding |
|---|---|---|
| `appointment-service.doctor-absence` | appointment-service | `doctor.absence_recorded` |
| `notification-service.appointment-events` | notification-service | `appointment.*` |
| `notification-service.doctor-absence` | notification-service | `doctor.absence_recorded` |
| `queue-resource-service.appointment-events` | queue-resource-service | `appointment.*` |
| `doctor-availability-service.doctor-rated` | doctor-availability-service | `doctor.rated` |
| `doctor-availability-service.appointment-events` | doctor-availability-service | `appointment.*` |
| `medical-records-service.appointment-completed` | medical-records-service | `appointment.completed` |
| `notification-service.report-events` | notification-service | `report.created` |

Every service has its own queue, so each one gets its own copy of an event, and a slow or
stopped consumer does not affect the others. Messages wait in the queue until the service comes back.

## Reliability

- **Durable:** all queues are quorum queues (durable, stored on disk). Publishers must send
  persistent messages (`delivery_mode = 2`) and use publisher confirms.
- **Retries and dead-letter queue:** a consumer acks a message only after processing it. A failed
  message is nacked and requeued. After 3 failed deliveries (`x-delivery-limit`) it moves through
  `clinilink.dlx` to `<queue>.dlq`, where it can be inspected and replayed from the management UI.
  The broker requeues immediately, so the consumer should wait before nacking (queue-resource-service
  waits min(2^attempt, 10) s). See [`docs/messaging/reliability.md`](../docs/messaging/reliability.md).
- **Idempotency:** a message can be delivered more than once, so every event carries an `event_id`
  and consumers must ignore IDs they have already processed.
- **Ordering:** every event carries `aggregate_id` and `aggregate_version`; consumers ignore an event
  whose version is not higher than the last one they applied for that entity.
- **Implementation status:** queue-resource-service's consumer implements all of the above (on its
  branch and in `develop`). No service publishes yet.

## Message format

JSON body, with `content_type = application/json`, using the common envelope in
[`shared/events/schemas/common/event-envelope.schema.json`](../shared/events/schemas/common/event-envelope.schema.json):

```json
{
  "event_id": "e3b0c442-98fc-4c14-9afb-f4c8996fb924",
  "event_type": "AppointmentBooked",
  "event_version": 1,
  "aggregate_id": "a1b2c3d4-e5f6-4890-a234-56789abcdef0",
  "aggregate_version": 1,
  "occurred_at": "2026-12-03T09:00:00Z",
  "correlation_id": "6c1f2e8a-9b0d-4e7a-a3f1-2d5c8b9e0f14",
  "producer": "appointment-service",
  "payload": {
    "patient_id": "5e8d7c6b-4a39-4f2e-9d1c-0b7a6e5f4d3c",
    "doctor_id": "d7b1a234-5c6d-4e7f-8a9b-0c1d2e3f4a5b",
    "facility_id": "f0e1d2c3-b4a5-4697-8879-6a5b4c3d2e1f",
    "resource_id": "7a6b5c4d-3e2f-4109-8a7b-6c5d4e3f2a1b",
    "appointment_date": "2026-12-10",
    "start_time": "10:00",
    "end_time": "10:30"
  }
}
```

This is the envelope of report section 6.5. The routing key is `appointment.booked`; `event_type` is the
same name in PascalCase. The `payload` fields of each event are defined by its JSON Schema and documented
in [`shared/events/event-catalog.md`](../shared/events/event-catalog.md).

AMQP properties: `content_type=application/json`, `delivery_mode=2`, `message_id=event_id`,
`correlation_id=correlation_id`, `type=event_type`.

## Adding a consumer

Before changing the topology:

1. Add the event and its subscribers to [`shared/events/event-catalog.md`](../shared/events/event-catalog.md)
   and [`shared/events/event-subscriptions.md`](../shared/events/event-subscriptions.md).
2. Add a JSON Schema under `shared/events/schemas/`.
3. Verify a real business need and that no other service already consumes the same copy.

Then add a queue `<service>.<event-family>` with the same arguments as the existing ones, its `.dlq`,
a binding on `clinilink.events`, and a binding on `clinilink.dlx`, all in `definitions.json`.
Use `python3 shared/events/validate.py` to check the result, then rebuild the image
(`docker compose up -d --build`). To load definitions again on an existing volume, remove the
volume (`docker compose down -v`) or import the file from the management UI.

Do not add a queue "for the future": idle queues hide missing consumers and imply a subscription
that the business does not have.
