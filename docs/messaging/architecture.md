# Messaging Architecture

## 1. Purpose

Clinilink uses RabbitMQ for asynchronous domain events between microservices. Synchronous REST remains the default for requests that need an immediate answer. This document defines how the two styles fit together and what each service is responsible for.

The design is intentionally small:

- One durable topic exchange for domain events: `clinilink.events`.
- One durable direct exchange for dead letters: `clinilink.dlx`.
- One queue per independent consumer subscription.
- Event contracts in `shared/events/`; topology in `message-broker/`.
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

Each service owns its database. Services talk to each other in only two ways: a REST call from one service straight to another on the internal network, or an event through RabbitMQ. The gateway only handles traffic from outside (the frontend). There are no direct database links.

## 3. Core principles

1. **One owner per business fact.** The service that owns the operation publishes the event. No other service publishes it on the owner's behalf.
2. **Events are facts, not commands.** `appointment.cancelled` says an appointment was cancelled. It does not ask notification-service to send an email; notification-service decides how to react.
3. **Publish after commit.** An event must not describe a change that was rolled back. Use a transactional outbox so the database change and the event record commit together.
4. **Consumers own their state.** A consumer may project event data into its own database, but it never writes the publisher's database.
5. **Contracts are independent of implementation.** JSON Schema is the wire contract; services may be written in any language.
6. **The topology is infrastructure.** Exchanges, queues and bindings are declared in `message-broker/definitions.json`, not created ad hoc by services at startup.
7. **REST is not replaced.** Booking validation, rating eligibility and report creation need an immediate answer and remain synchronous. Section 7 lists every REST call and every event between services.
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

### 7.1 The rule

- **REST** when the caller has to wait for the answer to continue: a check, a refusal (`409`), or reading current data.
- **An event** when something has already happened and other services react in their own time. The publisher never waits for them, and their failure never undoes its change.

| Need | Use REST | Use events |
|---|---|---|
| The caller needs an immediate result | Yes | No |
| Validate a slot / reject a double booking | Yes | No |
| Verify an appointment is completed before rating or writing a report | Yes | No |
| Read a doctor's profile, slots, price or working hours | Yes | No |
| Read a queue snapshot | Yes | No |
| Read a user's contact details to send a notification | Yes | No |
| Push live queue changes | WebSocket (fed by events) | Yes, as the internal trigger |
| Tell notification-service to send a message | No | Yes |
| Cancel appointments after a doctor absence | No | Yes |
| Update a doctor's average rating | No | Yes |
| Keep the queue projection in sync | No | Yes |
| Keep the booked slots in doctor-availability in sync | No | Yes |
| Admin dashboard aggregation | Yes | No |

REST calls are request/response and fail fast. Events are facts that may be processed later; the publisher does not wait for consumers.

### 7.2 Frontend → API gateway → services (REST)

Everything the frontend does goes through the gateway as REST, plus the queue WebSocket. The frontend's Next.js server calls the gateway with the user's token ([frontend README](../../frontend/README.md)); the gateway checks the token, routes by path ([`api-gateway/app/routing.py`](../../api-gateway/app/routing.py)) and forwards the token, and each service checks it again.

| Path under `/api/v1` | Service |
|---|---|
| `/auth`, `/users`, `/admin/users`, `/admin/staff` | user-auth-service |
| `/doctors`, `/facilities` (profiles, working hours, prices, free slots, absences) | doctor-availability-service |
| `/appointments`, `/patients/{id}/appointments`, `/doctors/{id}/appointments` | appointment-service |
| `/reports`, `/patients/{id}/reports` | medical-records-service |
| `/queues`, `/resources`, WebSocket `/ws/queues` | queue-resource-service |
| `/ratings`, `/feedback`, `/doctors/{id}/ratings` | feedback-service |
| `/notifications`, `/admin/notifications` | notification-service |

Keycloak's login pages are the one exception: the browser is redirected to them directly.

### 7.3 Service → service (REST)

Only checks that must be answered before the caller can commit. All of them are reads.

| Caller | Owner | Call | Why it cannot be an event |
|---|---|---|---|
| appointment-service | doctor-availability-service | Is this slot inside the doctor's working hours, with no absence, and what is its price? | Booking must be refused at once (`409 SLOT_TAKEN`). |
| feedback-service | appointment-service | Is this appointment completed, and does it belong to this patient? | A rating is allowed or refused before it is stored (`409 ALREADY_RATED`, invalid status). |
| medical-records-service | appointment-service | Is this appointment completed, and is this its doctor? | A report must not exist for an appointment that was not completed. |
| notification-service | user-auth-service | Contact details (email, name, language) of a user id | Events carry identifiers only, never personal data. |

How these calls are made:

- **Directly, not through the gateway.** The caller uses the owner's address on the internal network (for example `http://appointment-service:8000`). The gateway faces the outside only; routing internal traffic through it would add a hop and make it a single point of failure between services.
- **Authenticated with a service account.** The caller gets a token from Keycloak with the client-credentials grant, using its own client, and the owner checks the token and the client's role like any other. When the call happens while serving a user's request, the caller may forward the user's token instead.
- **Internal endpoints** that only service accounts may call live under `/internal/v1/...` (for example user-auth-service's `GET /internal/v1/users/{id}/contact`). The gateway does not route `/internal`. The owner keeps an allow-list of the Keycloak clients that may call it (user-auth-service: `INTERNAL_CLIENT_IDS`) and refuses user tokens. user-auth-service also accepts a shared key (`X-Internal-Api-Key`) for manual and operational use; services do not use it.
- **Each calling service has its own Keycloak client** (confidential, service account only, audience `clinilink-api`, no `roles` scope so its token carries no user role). The clients are `notification-service`, `appointment-service`, `feedback-service` and `medical-records-service`, with secrets `NOTIFICATION_KC_CLIENT_SECRET`, `APPOINTMENT_KC_CLIENT_SECRET`, `FEEDBACK_KC_CLIENT_SECRET` and `RECORDS_KC_CLIENT_SECRET`.
- **Short timeout, few retries, a circuit breaker**, and the `X-Correlation-ID` of the request being served. If the owner is down, the caller fails the user's request with `503`; it does not guess.
- notification-service may cache contact details for a few minutes. It must not keep a permanent copy.

### 7.4 Service → service (events through RabbitMQ)

Everything else between services. The full contract is in [`event-catalog.md`](../../shared/events/event-catalog.md) and [`event-subscriptions.md`](../../shared/events/event-subscriptions.md); section 9 summarises it.

| Event | Publisher | What the subscribers do |
|---|---|---|
| `appointment.booked`, `appointment.rescheduled`, `appointment.cancelled` | appointment-service | notification-service tells the patient; queue-resource-service adds, moves or removes the queue entry; doctor-availability-service marks the slot taken or free |
| `appointment.checked_in`, `appointment.no_show`, `appointment.expired` | appointment-service | queue-resource-service updates the entry |
| `appointment.completed` | appointment-service | queue-resource-service closes the entry; medical-records-service allows a report; doctor-availability-service records the completed visit |
| `appointment.auto_cancelled_late` | appointment-service | notification-service tells the patient; queue-resource-service removes the entry; doctor-availability-service frees the slot |
| `doctor.absence_recorded` | doctor-availability-service | appointment-service cancels the appointments in the range and publishes `appointment.cancelled_doctor_absent` for each (which notification-service, queue-resource-service and doctor-availability-service then receive); notification-service handles absence alerts |
| `doctor.rated` | feedback-service | doctor-availability-service updates the average rating |
| `report.created` | medical-records-service | notification-service tells the patient |
| `user.registered` | user-auth-service | No subscriber yet, so no queue |

Never sent through the broker: commands ("please cancel"), queries, personal data, and database changes that are not business facts. Live queue changes reach browsers over the WebSocket, not as events.

### 7.5 Free slots and schedule changes

doctor-availability-service owns working hours and absences, and serves the free-slot list (`GET /doctors/{id}/slots`). To know which slots are booked, it keeps its own copy of booked slots, fed by the appointment events, instead of calling appointment-service on every search. That copy can be a moment behind, so a slot shown as free may already be taken. Double booking is still impossible: appointment-service checks the slot with doctor-availability-service (section 7.3) and holds a unique constraint on (doctor, date, start time) in its own database, so the second booking gets `409 SLOT_TAKEN`.

A doctor's working hours change only when no booked appointment falls outside the new hours: otherwise doctor-availability-service refuses the change with `409` and lists the conflicting appointments, which staff move or cancel first through appointment-service. doctor-availability-service never asks appointment-service to cancel anything; the only automatic cancellations come from a recorded absence (`doctor.absence_recorded`, section 7.4).

## 8. Data ownership

| Service | Owns | Must not |
|---|---|---|
| user-auth-service | users, roles, permissions | read appointment/medical data |
| appointment-service | appointments, time slots, appointment status | read doctor availability tables directly |
| doctor-availability-service | doctors, working hours, prices, absences, rating aggregate, its copy of booked slots | write appointments or ratings |
| feedback-service | ratings, review text | update doctor profiles directly |
| medical-records-service | medical reports, prescriptions | read appointment tables directly |
| notification-service | notification records and delivery status | write any domain database |
| queue-resource-service | queues, queue entries, live Redis state | change appointment status |
| api-gateway | no business data | contain business rules |

## 9. Event flow at a glance

| Event | Published by | Consumed by |
|---|---|---|
| `appointment.booked` | appointment-service | notification-service, queue-resource-service, doctor-availability-service |
| `appointment.rescheduled` | appointment-service | notification-service, queue-resource-service, doctor-availability-service |
| `appointment.cancelled` | appointment-service | notification-service, queue-resource-service, doctor-availability-service |
| `appointment.checked_in` | appointment-service | queue-resource-service |
| `appointment.completed` | appointment-service | queue-resource-service, medical-records-service, doctor-availability-service |
| `appointment.auto_cancelled_late` | appointment-service | notification-service, queue-resource-service, doctor-availability-service |
| `appointment.cancelled_doctor_absent` | appointment-service | notification-service, queue-resource-service, doctor-availability-service |
| `appointment.no_show` | appointment-service | queue-resource-service |
| `appointment.expired` | appointment-service | queue-resource-service |
| `doctor.absence_recorded` | doctor-availability-service | appointment-service, notification-service |
| `doctor.rated` | feedback-service | doctor-availability-service |
| `report.created` | medical-records-service | notification-service |
| `user.registered` | user-auth-service | none (proposed) |

Services bound with `appointment.*` also receive the appointment events they have no use for; they acknowledge and ignore them.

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
- It does not route service-to-service REST calls through the API gateway.
- It does not put business logic in RabbitMQ definitions.
- It does not share internal database models through `shared/`.
- It does not implement publishers or consumers itself; services implement the contracts (queue-resource-service already does on the consumer side).
