# Messaging Architecture

## 1. Purpose

Clinilink uses RabbitMQ for asynchronous domain events between microservices. Synchronous REST remains the default for requests that need an immediate answer. This document defines how the two styles fit together and what each service is responsible for.

The design is intentionally small:

- One durable topic exchange for domain events: `clinilink.events`.
- One durable direct exchange for dead letters: `clinilink.dlx`.
- One queue per independent consumer subscription.
- Event contracts in `shared/events/`; topology in `infra/rabbitmq/`.
- No central messaging microservice, no shared database, no Kafka.

## 2. Context

```text
                    ┌──────────────────────────────┐
                    │   Patient / Doctor / Admin   │
                    │          frontend            │
                    └──────────────┬───────────────┘
                                   │ HTTPS, WebSocket
                                   ▼
                    ┌──────────────────────────────┐
                    │          API Gateway         │
                    │  routing, JWT, rate limiting │
                    │  WebSocket proxy             │
                    └──────────────┬───────────────┘
                                   │ REST /api/v1
          ┌────────────┬───────────┼───────────┬────────────┬────────────┐
          ▼            ▼           ▼           ▼            ▼            ▼
     user-auth   appointment   doctor-     feedback   medical-     queue-
      service      service     availability  service   records     resource
          │            │           │           │       service      service
          ▼            ▼           ▼           ▼          ▼            ▼
       User DB    Appointment   Doctor DB   Feedback   Records      Queue DB
                     DB                      DB          DB         + Redis
          │            │           │           │
          │            └─────┬─────┘           │
          │                  │                 │
          │                  ▼                 │
          │          ┌───────────────┐         │
          └─────────▶│ clinilink.    │◀────────┘
                     │ events (topic)│
                     └───────┬───────┘
                             │ routing keys
          ┌──────────────────┼───────────────────┐
          ▼                  ▼                   ▼
   notification-      queue-resource      appointment /
     service             service          doctor-availability
                                          consumers
```

Each service owns its database. The arrows between services are either REST calls through the gateway or events through RabbitMQ; there are no direct database links.

## 3. Core principles

1. **One owner per business fact.** The service that owns the operation publishes the event. No other service publishes it on the owner's behalf.
2. **Events are facts, not commands.** `appointment.cancelled` says an appointment was cancelled. It does not ask notification-service to send an email; notification-service decides how to react.
3. **Publish after commit.** An event must not describe a change that was rolled back. Use a transactional outbox so the database change and the event record commit together.
4. **Consumers own their state.** A consumer may project event data into its own database, but it never writes the publisher's database.
5. **Contracts are independent of implementation.** JSON Schema is the wire contract; services may be written in any language.
6. **The topology is infrastructure.** Exchanges, queues and bindings are declared in `infra/rabbitmq/definitions.json`, not created ad hoc by services at startup.
7. **REST is not replaced.** Booking validation, rating eligibility and report creation need an immediate answer and remain synchronous.
8. **No speculative subscriptions.** A queue exists because a named consumer has a documented business need.

## 4. RabbitMQ building blocks

| Concept | In Clinilink | Responsibility |
|---|---|---|
| **Exchange** | `clinilink.events` (topic, durable) | Receives published events and routes them by routing key. It stores nothing. |
| **Routing key** | The event name, e.g. `appointment.booked` (`event_type` `AppointmentBooked`) | Identifies the event. Publishers never publish to a queue directly. |
| **Binding** | `clinilink.events` → queue with a routing key pattern | Decides which queues receive a copy. `appointment.*` matches all nine appointment events. |
| **Queue** | e.g. `notification-service.appointment-events` | Stores a copy of each matching event until that consumer processes it. One queue per independent subscriber. |
| **Dead-letter exchange** | `clinilink.dlx` (direct, durable) | Receives messages that a consumer could not process after the delivery limit. |
| **Dead-letter queue** | e.g. `notification-service.appointment-events.dlq` | Terminal storage for failed messages, inspected and replayed manually. |
| **Virtual host** | `clinilink` | Isolation boundary for exchanges, queues, users and permissions. |

The exchange does not know business rules. It only pattern-matches routing keys. All business decisions belong in publishers and consumers.

## 5. Publisher responsibilities

A publisher must:

1. Validate the business operation in its own domain and commit the database change.
2. Record the event in a transactional outbox in the same transaction.
3. Build the common envelope exactly as defined in `shared/events/schemas/common/event-envelope.schema.json`, with `aggregate_id` and `aggregate_version` taken from the entity (its version column) in the same transaction.
4. Validate the event against its schema.
5. Publish to `clinilink.events` with:
   - routing key = the schema's `x-routing-key` (`event_type` in dotted form)
   - `content_type = application/json`
   - `delivery_mode = 2` (persistent)
   - `message_id = event_id`
   - `correlation_id = correlation_id`
   - `type = event_type`
6. Enable publisher confirms and treat an unconfirmed publish as a failure to retry from the outbox.
7. Publish with the `mandatory` flag and handle returned messages (no matching queue) as an operational alert. A returned message is not a business success.
8. Never publish from inside a database transaction without an outbox; the broker call is not transactional with the database.

A publisher does not:

- know which queues are bound;
- publish to a queue directly;
- publish commands;
- include another service's data wholesale;
- publish PII.

## 6. Subscriber responsibilities

A subscriber must:

1. Consume only from its own queue.
2. Set a bounded prefetch (`basic.qos`) to avoid unbounded in-memory work.
3. Validate the envelope and the event-specific `payload` before acting.
4. Deduplicate by `event_id` before side effects. At-least-once delivery means duplicates are normal.
5. Apply the side effect and commit its own database transaction.
6. Acknowledge manually only after the commit.
7. On a transient failure, nack with requeue so `x-delivery-limit` applies; on a permanent failure, route to the DLQ according to the error policy.
8. Tolerate unknown optional fields and future event versions. A new optional field must not break the consumer.
9. Never call back into the publisher's database. If it needs more data, it uses a REST API or stores a local projection.
10. Never assume ordering. Store the last applied `aggregate_version` per `aggregate_id` and ignore an event whose version is not higher.

queue-resource-service's consumer (`app/consumer.py`) implements all of the above and is the reference implementation.

## 7. Synchronous REST versus asynchronous events

| Need | Use REST | Use events |
|---|---|---|
| The caller needs an immediate result | Yes | No |
| Validate a slot / reject a double booking | Yes | No |
| Verify an appointment is completed before rating or writing a report | Yes | No |
| Read a doctor's profile, slots, price or working hours | Yes | No |
| Read a queue snapshot | Yes | No |
| Push live queue changes | WebSocket (fed by events) | Yes, as the internal trigger |
| Tell notification-service to send a message | No | Yes |
| Cancel appointments after a doctor absence | No | Yes |
| Update a doctor's average rating | No | Yes |
| Keep the queue projection in sync | No | Yes |
| Admin dashboard aggregation | Yes | No |

REST calls are request/response and fail fast. Events are facts that may be processed later; the publisher does not wait for consumers.

## 8. Data ownership

| Service | Owns | Must not |
|---|---|---|
| user-auth-service | users, roles, permissions | read appointment/medical data |
| appointment-service | appointments, time slots, appointment status | read doctor availability tables directly |
| doctor-availability-service | doctors, working hours, prices, absences, rating aggregate | write appointments or ratings |
| feedback-service | ratings, review text | update doctor profiles directly |
| medical-records-service | medical reports, prescriptions | read appointment tables directly |
| notification-service | notification records and delivery status | write any domain database |
| queue-resource-service | queues, queue entries, live Redis state | change appointment status |
| api-gateway | no business data | contain business rules |

## 9. Event flow at a glance

| Event | Published by | Consumed by |
|---|---|---|
| `appointment.booked` | appointment-service | notification-service, queue-resource-service |
| `appointment.rescheduled` | appointment-service | notification-service, queue-resource-service |
| `appointment.cancelled` | appointment-service | notification-service, queue-resource-service |
| `appointment.checked_in` | appointment-service | queue-resource-service |
| `appointment.completed` | appointment-service | queue-resource-service |
| `appointment.auto_cancelled_late` | appointment-service | notification-service, queue-resource-service |
| `appointment.cancelled_doctor_absent` | appointment-service | notification-service, queue-resource-service |
| `doctor.absence_recorded` | doctor-availability-service | appointment-service, notification-service |
| `doctor.rated` | feedback-service | doctor-availability-service |
| `user.registered` | user-auth-service | none (proposed) |

See [`event-flow.md`](event-flow.md) for concrete business sequences and [`rabbitmq-topology.md`](rabbitmq-topology.md) for the exact queues and bindings.

## 10. Failure boundaries

- A broker outage must not lose a committed business change: the outbox retains the event and the relay retries.
- A consumer outage must not block publishers: the queue holds the messages.
- A poison message must not block the queue forever: the delivery limit moves it to the DLQ after three failed deliveries.
- A notification failure must not roll back a booking: notification is asynchronous.
- A queue projection failure must not change appointment status: the appointment service is the source of truth; the queue can rebuild from events or a snapshot.
- A schema validation failure is a permanent error; do not requeue it indefinitely.

## 11. What this architecture deliberately does not do

- It does not introduce a message-bus abstraction layer or a central event service.
- It does not make every service subscribe to every event.
- It does not use events for queries or commands.
- It does not put business logic in RabbitMQ definitions.
- It does not share internal database models through `shared/`.
- It does not implement publishers or consumers itself; services implement the contracts (queue-resource-service already does on the consumer side).
