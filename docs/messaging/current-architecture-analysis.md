# Current Architecture Analysis

Status: analysis of the repository on 2026-12-03, **corrected on 2026-12-04**. The first version read only the `message-broker` branch, where the services are README files; the service code lives on the other branches (each folder has its own branch) and in `develop`. This document is the evidence base for the event catalog, schemas and RabbitMQ topology in `shared/events/` and `docs/messaging/`.

## 1. Method and evidence

The analysis was done from the files actually present in the repository, not from an assumed target architecture.

| Evidence | What it tells us |
|---|---|
| The seven service `README.md` files | Documented business responsibility, owned data, events published/consumed and requirement IDs. |
| Report section 6.5 (Message and Event Contracts) | The agreed envelope (`event_id`, `aggregate_id`, `aggregate_version`, `producer`, `payload`), events, routing keys, producers and consumers, delivery rules. |
| `queue-resource-service/` (branch `queue-resource-service`, merged in `develop`) | The implemented consumer of appointment events: envelope parsing, idempotency, aggregate versions, backoff, DLQ; `contracts/asyncapi.yaml` and `contracts/openapi.yaml`. |
| `user-auth-service/` (branch `feature/user-authentication-service`, in `develop`) and `appointment-service/` (branch `feature/appointment-service`, in progress) | Implemented domain models: accounts, roles and Keycloak integration; the appointment entity and its statuses. |
| `frontend/` source (branch `frontend`, in `develop`) | Real client operations and API shapes: booking, reschedule, cancel, check-in, no-show, absences, ratings, medical reports, queues and WebSocket updates. |
| the root `compose.yaml` | Includes each folder's `compose.yaml`: the broker (`message-broker/`) and every service (Keycloak in `user-auth-service/keycloak/`, Mailpit in `notification-service/mailpit/`) with its own database. |
| `message-broker/definitions.json` | The only implemented messaging topology: vhost, exchanges, queues, bindings and DLQs. |
| `message-broker/README.md` and the root `README.md` | The project's own description of the broker and its intended topology. |
| `shared/README.md`, `docs/README.md` | Existing placeholders for shared contracts and documentation. |

Most backend services are still README-only on their branches: doctor-availability, feedback, medical-records, notification and the API gateway. queue-resource-service and user-auth-service are implemented; appointment-service is in progress. A statement about a service's internal design is therefore (a) its code when it exists, (b) its README, (c) a frontend API call, or (d) marked as an assumption or open question.

Consequently, every statement below about a service's internal design is either (a) explicitly documented in its README, (b) evidenced by a frontend API call/comment, or (c) marked as an assumption/open question.

## 2. Service responsibilities discovered

| Service | Documented responsibility | Data it owns | Operations evidenced | Messaging per README | Implementation status |
|---|---|---|---|---|---|
| **api-gateway** | Single public entry point; routing, JWT validation through Keycloak, rate limiting, WebSocket proxying | None | All client HTTP and WebSocket traffic goes through `/api/v1`; RFC 7807 errors; `X-Correlation-ID`; `Idempotency-Key` | No events | README only |
| **user-auth-service** | User accounts, roles and permissions; authentication delegated to Keycloak; roles PATIENT, DOCTOR, STAFF, ADMIN, SUPER_ADMIN; admin permissions | User DB: users, roles, permissions | Patient sign-up (`POST /users/register`), staff invitation (`POST /users`), account enable/disable | Publishes "user events (to be defined)"; consumes none | Implemented (branch `feature/user-authentication-service`, in `develop`) |
| **appointment-service** | Booking, rescheduling and cancellation; scheduling rules and minimum notice; appointment statuses; patient history; doctor daily list; auto-cancel job; cancel appointments when a doctor is absent | Appointments DB: appointments, time slots | `POST /appointments`, `POST /appointments/{id}/reschedule`, `POST /appointments/{id}/cancel`, `POST /appointments/{id}/check-in`, `POST /appointments/{id}/no-show`, reads for patient/doctor | Publishes AppointmentEvent; consumes DoctorAbsenceRecorded | In progress (branch `feature/appointment-service`: entity, statuses, repository); no publisher yet |
| **doctor-availability-service** | Doctor profiles and search; working hours; prices; absences; average rating | Doctor DB: doctors, availabilities, absences | Search doctors, read slots, working-hours CRUD, absence CRUD, price update | Publishes DoctorAbsenceRecorded; consumes DoctorRated | README only; topology ready |
| **feedback-service** | Patient ratings and reviews of doctors; one rating after a completed appointment; list ratings and average | Feedbacks DB: ratings | `POST /ratings` with `appointment_id`, `stars` 1–5, optional comment; `409 ALREADY_RATED` | Publishes DoctorRated; consumes none | README only; topology ready |
| **medical-records-service** | Medical reports after a consultation; patient report history; access restricted to patient/doctor | Records DB: medical reports, prescriptions | `POST /medical-reports`, `GET /medical-reports/me`, `GET /medical-reports/{id}` | Publishes none; consumes none | README only |
| **notification-service** | Email and in-app notifications; booking confirmations, reminders, absence and change alerts; retries failed sends | Notification DB: notifications and status (PENDING, SENT, FAILED) | No public API documented; consumes events and sends messages | Publishes none; consumes AppointmentEvent, DoctorAbsenceRecorded | README only; topology ready |
| **queue-resource-service** | Doctor and resource queues; queue entries WAITING/CALLED/IN_CONSULTATION/DONE/REMOVED; call next; real-time WebSocket snapshots | Queue DB: queues, entries; Redis for live state | Queue reads, `POST /queues/{id}/call-next`, `PATCH /queues/{id}/entries/{entryId}`, WebSocket `/api/v1/ws/queues/...` | Publishes none; consumes AppointmentEvent | Implemented and tested (branch `queue-resource-service`, in `develop`): consumer, REST, WebSocket, metrics |
| **frontend** | Patient app, doctor portal and back-office; talks only to the gateway | None | Search/book/queue/reports/ratings; doctor agenda/schedule/reports; admin users/doctors/queues | No direct messaging | Static UI with placeholder API calls (branch `frontend`, in `develop`) |
| **shared** | Shared event contracts and common types | None | — | — | Placeholder |
| **docs** | Diagrams and project report | None | — | — | Placeholder |
| **root `compose.yaml`, `message-broker/`** | The whole platform (includes every folder's compose file) and RabbitMQ; later Kubernetes | Infrastructure | — | RabbitMQ topology | Implemented |

### Business boundaries

- The appointment service owns the appointment lifecycle and is the only service allowed to change appointment status.
- The doctor-availability service owns doctor profiles, working hours, prices and absences.
- The feedback service owns ratings and review text.
- The medical-records service owns reports and prescriptions.
- The notification service owns delivery state (PENDING/SENT/FAILED) and is the only service that sends messages.
- The queue-resource service owns live queue entries and real-time queue views.
- The user-auth service owns accounts, roles and permissions; Keycloak owns credentials and sessions.
- No service may read or write another service's database. Cross-service reads must use the owning service's API.

## 3. Existing communication mechanisms

### 3.1 Synchronous REST through the API Gateway

The frontend API client (`frontend/lib/api/client.ts`) establishes the current contract style:

- Base URL `http://localhost:8080/api/v1`, WebSocket base `ws://localhost:8080/api/v1/ws`.
- Every request carries `X-Correlation-ID`.
- Mutating requests can carry `Idempotency-Key`, specifically booking and cancellation.
- Errors use RFC 7807 Problem Details with a stable `code` and a `correlation_id`.
- A timeout is an *unknown outcome*; the client has a follow-up endpoint to check whether a booking with the same idempotency key was applied.

The gateway is the only public entry point, validates Keycloak JWTs, applies rate limiting and proxies WebSocket connections.

### 3.2 Asynchronous messaging through RabbitMQ

The only implemented topology is in `message-broker/definitions.json`:

- Virtual host `clinilink`.
- Durable topic exchange `clinilink.events` for all domain events.
- Durable direct exchange `clinilink.dlx` for dead-lettered messages.
- Eight consumer queues, one per independent consumer subscription, all quorum queues with `x-delivery-limit: 3` and a dead-letter route (three added for report section 6.5: `appointment.completed` → medical-records and doctor-availability, `report.created` → notification).
- Eight matching `.dlq` quorum queues with no consumer.
- Eight application bindings and eight dead-letter bindings.

| Exchange | Routing key | Destination queue | Consumer |
|---|---|---|---|
| `clinilink.events` | `doctor.absence_recorded` | `appointment-service.doctor-absence` | appointment-service |
| `clinilink.events` | `appointment.*` | `notification-service.appointment-events` | notification-service |
| `clinilink.events` | `doctor.absence_recorded` | `notification-service.doctor-absence` | notification-service |
| `clinilink.events` | `appointment.*` | `queue-resource-service.appointment-events` | queue-resource-service |
| `clinilink.events` | `doctor.rated` | `doctor-availability-service.doctor-rated` | doctor-availability-service |
| `clinilink.dlx` | `<queue name>` | `<queue name>.dlq` | None (inspection/replay) |

queue-resource-service consumes `queue-resource-service.appointment-events` (its code is on its branch and in `develop`). No service publishes yet, so in practice the topology carries no traffic until appointment-service publishes.

### 3.3 Real-time WebSocket

queue-resource-service is documented to push live queue snapshots to patients and waiting-room screens through the gateway. The frontend expects an anonymized public snapshot and a manager view with patient data. This is a read-only projection; it is not a replacement for events.

## 4. Business operations and event candidates

The table separates facts that are clearly supported by the application from operations that are only potential events.

| Business operation | Owner | Meaningful event? | Event | Why / why not |
|---|---|---|---|---|
| Book an appointment | appointment-service | Yes | `appointment.booked` | A new confirmed appointment is a business fact that notification and queue consumers need. |
| Reschedule | appointment-service | Yes | `appointment.rescheduled` | The change alert needs old and new slot; the queue must refresh the expected time. |
| Cancel by patient/staff | appointment-service | Yes | `appointment.cancelled` | Patients must be told; the queue must remove the entry. |
| Check in | appointment-service | Yes | `appointment.checked_in` | queue-resource-service creates/activates the waiting entry. |
| Complete consultation | appointment-service | Yes | `appointment.completed` | queue-resource-service closes the entry; a future medical-record/rating trigger may use it. |
| Auto-cancel a late appointment | appointment-service (scheduled job) | Yes | `appointment.auto_cancelled_late` | Distinct cause and status; patients and queue need it. |
| Cancel due to doctor absence | appointment-service | Yes | `appointment.cancelled_doctor_absent` | Distinct cause and status; it is the result of consuming `doctor.absence_recorded`. |
| Mark a no-show | appointment-service (frontend has the action) | **Candidate only** | `appointment.no_show` (not approved) | The frontend has `markNoShow` and a `NO_SHOW` status, but the appointment-service README's status list omits NO_SHOW. Do not publish until the service contract confirms it. |
| Record a doctor absence | doctor-availability-service | Yes | `doctor.absence_recorded` | appointment-service must cancel affected appointments; notification must inform patients. |
| Rate a doctor | feedback-service | Yes | `doctor.rated` | doctor-availability-service must update the average rating. |
| Register a user | user-auth-service | Proposed | `user.registered` | Registration is real, but no consumer is defined. The README says "user events (to be defined)". |
| Change working hours or price | doctor-availability-service | No | — | Internal availability configuration. Consumers read it synchronously when needed. An event would be created only for a concrete consumer requirement. |
| Create a medical report | medical-records-service | No | — | The README says the service publishes nothing. No consumer is documented. |
| Call next patient / change queue status | queue-resource-service | No | — | The queue service owns this state and pushes it over WebSocket. No other service needs an event today. |
| Send a notification | notification-service | No | — | Delivery status is internal to notification-service. Publishing it would expose operational detail, not a domain fact. |
| Admin role change / account disable | user-auth-service | No | — | No consumer or business flow requires it today. |

## 5. Identified inconsistencies and gaps

### 5.1 Blocking implementation gaps

1. **No publisher.** appointment-service, the main publisher, is in progress and does not publish yet; doctor-availability, feedback and medical-records have no code. Outbox tables cannot be assessed yet.
2. **One consumer.** queue-resource-service is the only implemented consumer. appointment-service, notification-service, doctor-availability-service and medical-records-service consumers are pending.
3. **Few service API contracts.** queue-resource-service has `contracts/openapi.yaml` and `contracts/asyncapi.yaml`; the other services' routes are known only from their READMEs and the frontend's `TODO(api)` comments.

### 5.2 Contract inconsistencies found

4. **Envelope format.** The first version of these contracts used a camelCase envelope (`eventId`, `data`, no aggregate version) and called the report's envelope a draft. That was wrong: report section 6.5 specifies `event_id`, `event_type`, `event_version`, `aggregate_id`, `aggregate_version`, `occurred_at`, `correlation_id`, `producer` and `payload`, and queue-resource-service already parses exactly that, so it would have dead-lettered every camelCase event. The contracts now follow the report. They also add `facility_id` and `resource_id` to appointment payloads: without `resource_id`, resource queues (FR20) could not be filled.
5. **`doctor.absence_recorded` naming.** The definitions file and current `message-broker/README.md` use `doctor.absence_recorded`. The frontend's `lib/api/availability.ts` comment says `doctor.absence.recorded`. The report and the topology win; that comment should be corrected on the `frontend` branch. The event catalog uses the underscore form.
6. **`appointment.booked` vs `appointment.created`.** The existing RabbitMQ documentation uses `appointment.booked`; the task's naming examples use `appointment.created`. Both satisfy `<domain>.<action>`. This architecture keeps the project's established name `appointment.booked` and does not publish both. A rename would be gratuitous while no implementation exists.
7. **Appointment statuses differ between appointment-service's README and its code.** The README lists `CONFIRMED`, `CHECKED_IN`, `COMPLETED`, `CANCELLED`, `AUTO_CANCELLED_LATE`, `CANCELLED_DOCTOR_ABSENT`; the code (`AppointmentStatus`) has `REQUESTED`, `RESERVED`, `REJECTED`, `CANCELLED`, `COMPLETED`, `EXPIRED`. The catalog follows the README and the report, adds `appointment.no_show` (frontend action, handled by queue-resource-service) and `appointment.expired` (status in the code). appointment-service must align before publishing.
8. **Event type names are granular by cancellation cause.** The service README distinguishes `CANCELLED`, `AUTO_CANCELLED_LATE` and `CANCELLED_DOCTOR_ABSENT`. The catalog preserves that distinction and forbids publishing a generic `appointment.cancelled` in addition to a cause-specific event, which would duplicate the same business fact.

### 5.3 Reliability and security gaps

9. **No publisher confirms, persistent-message or mandatory-publish implementation.** Documented as a requirement, not implemented.
10. **Manual ack and idempotency exist in one consumer only.** queue-resource-service acks after commit, deduplicates by `event_id` and orders by `aggregate_version`; the future consumers must do the same.
11. **No transactional outbox.** A database commit and a publish can diverge. This is the main consistency gap for every publisher.
12. **The broker requeues immediately.** `x-delivery-limit: 3` counts redeliveries but adds no delay. queue-resource-service waits min(2^attempt, 10) s before nacking; other consumers must add a delay too, or a failing message hot-loops three times before dead-lettering.
13. **Single RabbitMQ node.** All queues are quorum queues, but `message-broker/compose.yaml` runs one node. Quorum queues provide no replication/failover benefit on one node.
14. **One administrator account.** `clinilink` has the `administrator` tag and `.*` configure/write/read permissions. The password is a dev credential in the services' compose and env files; the hash is committed in `definitions.json`.
15. **No DLQ consumer or replay tooling.** DLQs are terminal queues with no consumer; they can be inspected and replayed from the management UI, but there is no automated handling or alerting.
16. **Management UI is exposed.** Port 15672 is published by compose. This is acceptable for local development but must not be public in production.
17. **Schemas are not enforced at runtime by publishers.** queue-resource-service validates the envelope and payload with its own models (matching these schemas); no publisher validates yet.

## 6. Synchronous versus asynchronous decisions

| Interaction | Recommended mechanism | Reason |
|---|---|---|
| Frontend → API Gateway → any service | REST | The client needs an immediate response and a stable error code. |
| Booking: validate the selected slot and doctor | REST to doctor-availability-service | Booking must atomically reject a taken slot (`409 SLOT_TAKEN`); an event is too late. |
| Appointment status change → notification | Asynchronous event | Notification is a side effect and must not block or fail the booking. |
| Appointment status change → queue projection | Asynchronous event | The queue is an eventually consistent projection; a short delay is acceptable. |
| Doctor absence → cancel appointments | Asynchronous event | The doctor-availability service must not write the appointment database; the appointment service owns cancellations. |
| Cancelled appointments → notify patients | Asynchronous event | Decouples the cancellation transaction from email/in-app delivery. |
| Rating: verify the appointment is completed and unrated | REST to appointment-service | feedback-service needs an immediate allow/deny decision (`409 ALREADY_RATED`, invalid status). |
| Create medical report: verify the appointment is completed | REST to appointment-service | The report must not be created for a non-completed appointment; immediate check required. |
| Queue reads and live updates | REST + WebSocket | Users need a current snapshot; WebSocket pushes changes. |
| Contact details for notifications | REST to user-auth-service, or a notification-owned contact projection | Events carry identifiers, not PII. This is an implementation choice; no code exists. |
| Admin dashboards / aggregated figures | REST aggregation through the gateway | Read-only query, no business fact to publish. |
| User registration → future welcome flow | Asynchronous event (proposed) | Only if a consumer is specified. No queue exists today. |

## 7. Ownership and non-goals

Ownership rules used throughout this architecture:

- One business fact has one owning service and one publisher.
- A service publishes only facts produced by its own transaction.
- A consumer never writes another service's database; it stores its own projection or calls the owner synchronously.
- The shared directory contains contracts and documentation, not a shared domain-model library.
- RabbitMQ configuration stays in `message-broker/`; business logic stays in services.
- There is no central messaging microservice.

Explicit non-goals for this phase:

- No publisher or consumer implementation.
- No database model or API changes.
- No frontend behavior changes.
- No Kafka or other broker.
- No shared library of internal service models.
- No replacement of REST where an immediate response is required.

## 8. Assumptions and open questions

1. **Identifiers are UUIDs.** appointment-service and user-auth-service use UUIDs, queue-resource-service requires them, and report section 6.5 shows them.
2. **Clinic time zone is Europe/Paris.** Evidence: the frontend mock explicitly formats `todayIso()` in `Europe/Paris` and says times are clinic wall-clock; `queue-resource-service/compose.yaml` sets `TIMEZONE: Europe/Paris`. Appointment slots are published as clinic-local `appointment_date` + `start_time`/`end_time` (report section 6.5); `occurred_at` is an RFC 3339 instant; absence dates are clinic-local dates.
3. **Appointment status names.** See finding 7: README and code differ; to be settled with appointment-service.
4. **Completed appointments.** Per report section 6.5, medical-records-service and doctor-availability-service consume `appointment.completed`; feedback-service checks synchronously before accepting a rating. Their READMEs still say they consume nothing and should be updated.
5. **Notification contact data.** Events carry no email, phone or patient name. notification-service must obtain contact details through user-auth-service or maintain its own contact projection. This is not decided by the READMEs.
6. **`user.registered` has no consumer.** It is catalogued as proposed and has no queue or binding. Do not implement it until a consumer requirement is agreed.
7. **Doctor absence reason is required.** The frontend absence form requires a reason (max 100 characters), and the mock absence has one. The event schema therefore requires it.
8. **Rating scale is 1–5.** The frontend enforces `stars` 1–5; the event uses `score` 1–5 with a note that the API field is `stars`.
9. **One rating per appointment.** Evidenced by the frontend's `409 ALREADY_RATED`; the event carries `appointment_id` for idempotency.
10. **Queue entries are projections.** queue-resource-service consumes appointment events to keep its queue consistent; it does not own appointment status. Its mapping from each event to queue state is documented in its README and `contracts/asyncapi.yaml`.

## 9. Evidence index

- Service responsibilities and events: `appointment-service/README.md`, `doctor-availability-service/README.md`, `feedback-service/README.md`, `medical-records-service/README.md`, `notification-service/README.md`, `queue-resource-service/README.md`, `user-auth-service/README.md`, `api-gateway/README.md`.
- Report section 6.5: envelope, events and delivery rules.
- Implemented consumer: `queue-resource-service/app/events.py`, `app/consumer.py`, `app/service.py`, `contracts/asyncapi.yaml` (branch `queue-resource-service`).
- Appointment model: `appointment-service/app/domain/entities/appointment.py`, `app/domain/enums/appointment_status.py` (branch `feature/appointment-service`).
- Client operations and payload shapes: the frontend source (branch `frontend`), especially `lib/api/appointments.ts`, `lib/api/availability.ts`, `lib/api/ratings.ts`, `lib/api/queues.ts`, `lib/api/reports.ts`, `lib/api/client.ts`, `lib/api/mock-data.ts`, `components/patient/booking-panel.tsx` and `components/patient/appointment-list.tsx`.
- Topology: `message-broker/definitions.json`, `message-broker/README.md`, `message-broker/compose.yaml`.
- Shared contract placeholder: `shared/README.md`.
