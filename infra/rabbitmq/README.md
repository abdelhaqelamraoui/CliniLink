# RabbitMQ

Message broker for asynchronous events between CliniLink services.
The whole topology is declared in `definitions.json` and loaded when the broker starts,
so services only connect, publish and consume. They do not declare exchanges or queues.

## Run

The broker is a Docker image (`clinilink/rabbitmq`) built from `Dockerfile`, with `rabbitmq.conf`
and `definitions.json` copied into it. It needs no files from the host.

```bash
# with compose (from the CliniLink folder)
docker compose -f infra/docker-compose.yml up -d --build rabbitmq

# or the image on its own
docker build -t clinilink/rabbitmq:1.0 infra/rabbitmq
docker run -d -p 5672:5672 -p 15672:15672 -v rabbitmq-data:/var/lib/rabbitmq clinilink/rabbitmq:1.0
```

After changing `rabbitmq.conf` or `definitions.json`, rebuild the image (`--build`).

- AMQP: `amqp://clinilink:clinilink@localhost:5672/clinilink`
- Management UI: http://localhost:15672 (user `clinilink`, password `clinilink`, dev only)

> **Security:** this single `clinilink` administrator account and the plaintext compose
> password are for local development only. Do not reuse them in staging or production.
> See [`docs/messaging/security.md`](../../docs/messaging/security.md) for the least-privilege,
> TLS and credential recommendations.

## Contracts

- [Event catalog](../../shared/events/event-catalog.md)
- [Event subscriptions](../../shared/events/event-subscriptions.md)
- [JSON Schemas](../../shared/events/schemas/)
- [Messaging architecture](../../docs/messaging/architecture.md)
- [RabbitMQ topology](../../docs/messaging/rabbitmq-topology.md)

## Topology

| Exchange | Type | Purpose |
|---|---|---|
| `clinilink.events` | topic | All domain events |
| `clinilink.dlx` | direct | Dead-letter exchange for messages that keep failing |

### Routing keys (published to `clinilink.events`)

| Event | Publisher | Routing key |
|---|---|---|
| Appointment events | appointment-service | `appointment.booked`, `appointment.rescheduled`, `appointment.cancelled`, `appointment.checked_in`, `appointment.completed`, `appointment.auto_cancelled_late`, `appointment.cancelled_doctor_absent` |
| DoctorAbsenceRecorded | doctor-availability-service | `doctor.absence_recorded` |
| DoctorRated | feedback-service | `doctor.rated` |
| UserRegistered (proposed) | user-auth-service | `user.registered` (no consumer, no binding) |

The complete event contract is in [`shared/events/event-catalog.md`](../../shared/events/event-catalog.md).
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

Every service has its own queue, so each one gets its own copy of an event, and a slow or
stopped consumer does not affect the others. Messages wait in the queue until the service comes back.

## Reliability

- **Durable:** all queues are quorum queues (durable, stored on disk). Publishers must send
  persistent messages (`delivery_mode = 2`) and use publisher confirms.
- **Retries and dead-letter queue:** a consumer acks a message only after processing it. A failed
  message is nacked and requeued. After 3 failed deliveries (`x-delivery-limit`) it moves through
  `clinilink.dlx` to `<queue>.dlq`, where it can be inspected and replayed from the management UI.
  Requeue is immediate: there is no backoff. See [`docs/messaging/reliability.md`](../../docs/messaging/reliability.md).
- **Idempotency:** a message can be delivered more than once, so every event carries an `eventId`
  and consumers must ignore IDs they have already processed.
- **Implementation status:** the topology is ready, but no publisher or consumer code exists in
  the services yet. The reliability requirements are the target contract, not current behavior.

## Message format

JSON body, with `content_type = application/json`, using the common envelope in
[`shared/events/schemas/common/event-envelope.schema.json`](../../shared/events/schemas/common/event-envelope.schema.json):

```json
{
  "eventId": "e3b0c442-98fc-4c14-9afb-f4c8996fb924",
  "eventType": "appointment.booked",
  "eventVersion": 1,
  "occurredAt": "2026-11-04T22:30:00.100Z",
  "source": "appointment-service",
  "correlationId": "6c1f2e8a-9b0d-4e7a-a3f1-2d5c8b9e0f14",
  "data": {
    "appointmentId": "a-0001",
    "patientId": "p-0001",
    "doctorId": "d-0001",
    "start": "2026-11-10T10:00:00+01:00",
    "end": "2026-11-10T10:30:00+01:00"
  }
}
```

The exact `data` fields of each event are defined by its JSON Schema and documented in
[`shared/events/event-catalog.md`](../../shared/events/event-catalog.md). The earlier snake_case
envelope (`event_id`, `aggregate_id`, `producer`, `payload`) was a draft; no publisher exists, so
it was replaced by the camelCase contract above.

AMQP properties: `content_type=application/json`, `delivery_mode=2`, `message_id=eventId`,
`correlation_id=correlationId`, `type=eventType`.

## Adding a consumer

Before changing the topology:

1. Add the event and its subscribers to [`shared/events/event-catalog.md`](../../shared/events/event-catalog.md)
   and [`shared/events/event-subscriptions.md`](../../shared/events/event-subscriptions.md).
2. Add a JSON Schema under `shared/events/schemas/`.
3. Verify a real business need and that no other service already consumes the same copy.

Then add a queue `<service>.<event-family>` with the same arguments as the existing ones, its `.dlq`,
a binding on `clinilink.events`, and a binding on `clinilink.dlx`, all in `definitions.json`.
Use `python3 shared/events/validate.py` to check the result, then rebuild the image
(`docker compose up -d --build`). To load definitions again on an existing volume, remove the
volume (`docker compose down -v`) or import the file from the management UI.

Do not add a queue "for the future": idle queues hide missing consumers and imply a subscription
that the business does not have.
