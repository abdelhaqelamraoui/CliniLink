# CliniLink Event Catalog

This catalog lists the business events justified by the current Clinilink application. It is the human-readable contract; the machine-readable schemas are in [`schemas/`](schemas/).

## Status legend

| Status | Meaning |
|---|---|
| **Topology ready, implementation pending** | The RabbitMQ queue and binding exist in `infra/rabbitmq/definitions.json`, but no publisher or consumer code exists in the services yet. |
| **Proposed, no topology** | The event is justified by a documented business operation, but no consumer requirement exists yet. No queue or binding is created. |
| **Candidate, not approved** | Functionality or a model field exists in the frontend but is not confirmed by the owning service's documented contract. Do not publish or bind yet. |

All event contracts are at version **1**. No event is implemented in service code at the time of writing.

## Naming rules

- Event type and routing key are identical: `<domain>.<action>`.
- Domains are singular nouns: `appointment`, `doctor`, `user`.
- Actions are past-tense verbs or completed facts: `booked`, `rescheduled`, `cancelled`, `checked_in`, `completed`, `absence_recorded`, `rated`, `registered`.
- Compound actions use lowercase snake_case after the dot: `auto_cancelled_late`, `cancelled_doctor_absent`.
- The existing project name `appointment.booked` is preserved instead of introducing `appointment.created`; publishing both would duplicate the same fact.

## Catalog summary

| Event | Routing key | Publisher | Subscribers | Business trigger | Status |
|---|---|---|---|---|---|
| `appointment.booked` | `appointment.booked` | appointment-service | notification-service, queue-resource-service | A new appointment is confirmed and persisted | Topology ready, implementation pending |
| `appointment.rescheduled` | `appointment.rescheduled` | appointment-service | notification-service, queue-resource-service | An existing appointment is moved to a new slot | Topology ready, implementation pending |
| `appointment.cancelled` | `appointment.cancelled` | appointment-service | notification-service, queue-resource-service | A patient or staff member cancels an appointment | Topology ready, implementation pending |
| `appointment.checked_in` | `appointment.checked_in` | appointment-service | queue-resource-service | A patient is marked as arrived | Topology ready, implementation pending |
| `appointment.completed` | `appointment.completed` | appointment-service | queue-resource-service | A consultation is marked completed | Topology ready, implementation pending |
| `appointment.auto_cancelled_late` | `appointment.auto_cancelled_late` | appointment-service | notification-service, queue-resource-service | The scheduled job auto-cancels a late appointment | Topology ready, implementation pending |
| `appointment.cancelled_doctor_absent` | `appointment.cancelled_doctor_absent` | appointment-service | notification-service, queue-resource-service | A doctor absence cancels an affected appointment | Topology ready, implementation pending |
| `doctor.absence_recorded` | `doctor.absence_recorded` | doctor-availability-service | appointment-service, notification-service | A doctor records an absence | Topology ready, implementation pending |
| `doctor.rated` | `doctor.rated` | feedback-service | doctor-availability-service | A patient rates a completed appointment | Topology ready, implementation pending |
| `user.registered` | `user.registered` | user-auth-service | None | A patient, doctor or staff account is created | Proposed, no topology |

## Event details

### `appointment.booked`

- **Description:** A new appointment has been created and persisted with status `CONFIRMED`.
- **Publisher:** appointment-service.
- **Consumers:** notification-service (booking confirmation), queue-resource-service (prepare or refresh the day's queue projection).
- **Business trigger:** successful completion of the booking transaction, including slot validation and optimistic locking. The event is published only after the database commit.
- **Schema:** [`schemas/appointment/appointment-booked.schema.json`](schemas/appointment/appointment-booked.schema.json)
- **Status:** Topology ready through the `appointment.*` binding; publisher and consumers pending.

| Field | Type | Required | Description |
|---|---|---|---|
| `appointmentId` | string | yes | Appointment identifier. |
| `patientId` | string | yes | Patient identifier; no name or contact data. |
| `doctorId` | string | yes | Doctor identifier. |
| `start` | date-time (RFC 3339) | yes | Appointment start with offset. |
| `end` | date-time (RFC 3339) | yes | Appointment end with offset. |

**Notes:** The existing `appointment.*` binding already routes this event to both consumer queues. Do not add a second generic "created" event.

### `appointment.rescheduled`

- **Description:** An existing appointment has been moved to a new slot.
- **Publisher:** appointment-service.
- **Consumers:** notification-service (change alert), queue-resource-service (update the expected time).
- **Business trigger:** successful reschedule transaction. The appointment remains `CONFIRMED`.
- **Schema:** [`schemas/appointment/appointment-rescheduled.schema.json`](schemas/appointment/appointment-rescheduled.schema.json)
- **Status:** Topology ready through the `appointment.*` binding; implementation pending.

| Field | Type | Required | Description |
|---|---|---|---|
| `appointmentId` | string | yes | Appointment identifier. |
| `patientId` | string | yes | Patient identifier. |
| `doctorId` | string | yes | Doctor identifier. |
| `start` | date-time (RFC 3339) | yes | New start. |
| `end` | date-time (RFC 3339) | yes | New end. |
| `previousStart` | date-time (RFC 3339) | yes | Replaced start. |
| `previousEnd` | date-time (RFC 3339) | yes | Replaced end. |

**Notes:** `previousStart`/`previousEnd` are required so notification-service can explain the change without calling another service.

### `appointment.cancelled`

- **Description:** An appointment has been cancelled by a patient or a staff member.
- **Publisher:** appointment-service.
- **Consumers:** notification-service (cancellation notice), queue-resource-service (remove the entry).
- **Business trigger:** cancellation transaction resulting in status `CANCELLED`.
- **Schema:** [`schemas/appointment/appointment-cancelled.schema.json`](schemas/appointment/appointment-cancelled.schema.json)
- **Status:** Topology ready through the `appointment.*` binding; implementation pending.

| Field | Type | Required | Description |
|---|---|---|---|
| `appointmentId` | string | yes | Appointment identifier. |
| `patientId` | string | yes | Patient identifier. |
| `doctorId` | string | yes | Doctor identifier. |
| `start` | date-time (RFC 3339) | yes | Cancelled slot start. |
| `end` | date-time (RFC 3339) | yes | Cancelled slot end. |
| `cancellationReason` | string | no | Optional free-text reason; avoid sensitive medical data. |

**Notes:** This event must **not** be published for a cancellation caused by a doctor absence or by the late auto-cancel job. Those causes use their dedicated events, so consumers receive exactly one cancellation fact per appointment.

### `appointment.checked_in`

- **Description:** A patient has arrived and the appointment status is `CHECKED_IN`.
- **Publisher:** appointment-service.
- **Consumers:** queue-resource-service (create or activate the waiting entry).
- **Business trigger:** successful check-in transaction.
- **Schema:** [`schemas/appointment/appointment-checked-in.schema.json`](schemas/appointment/appointment-checked-in.schema.json)
- **Status:** Topology ready through the `appointment.*` binding; implementation pending.

| Field | Type | Required | Description |
|---|---|---|---|
| `appointmentId` | string | yes | Appointment identifier. |
| `patientId` | string | yes | Patient identifier. |
| `doctorId` | string | yes | Doctor whose queue receives the patient. |
| `start` | date-time (RFC 3339) | yes | Scheduled start. |
| `end` | date-time (RFC 3339) | yes | Scheduled end. |

**Notes:** notification-service is technically bound to this event through `appointment.*`, but no notification use is documented. Its consumer should acknowledge and ignore it, or the binding can be narrowed after implementation. See `event-subscriptions.md`.

### `appointment.completed`

- **Description:** A consultation has been marked `COMPLETED`.
- **Publisher:** appointment-service.
- **Consumers:** queue-resource-service (close the queue entry).
- **Business trigger:** successful completion transaction.
- **Schema:** [`schemas/appointment/appointment-completed.schema.json`](schemas/appointment/appointment-completed.schema.json)
- **Status:** Topology ready through the `appointment.*` binding; implementation pending.

| Field | Type | Required | Description |
|---|---|---|---|
| `appointmentId` | string | yes | Appointment identifier. |
| `patientId` | string | yes | Patient identifier. |
| `doctorId` | string | yes | Doctor identifier. |
| `start` | date-time (RFC 3339) | yes | Scheduled start. |
| `end` | date-time (RFC 3339) | yes | Scheduled end. |

**Notes:** feedback-service and medical-records-service do not subscribe. Their documented contracts say they consume nothing, and their eligibility checks are synchronous. This event is nevertheless a valid future integration point for them; adding a subscription requires a service change and a new queue.

### `appointment.auto_cancelled_late`

- **Description:** The appointment-service scheduled job has automatically cancelled a late appointment (status `AUTO_CANCELLED_LATE`).
- **Publisher:** appointment-service.
- **Consumers:** notification-service (patient notice), queue-resource-service (remove/close the entry).
- **Business trigger:** scheduled job finds a `CONFIRMED` appointment past its grace period.
- **Schema:** [`schemas/appointment/appointment-auto-cancelled-late.schema.json`](schemas/appointment/appointment-auto-cancelled-late.schema.json)
- **Status:** Topology ready through the `appointment.*` binding; implementation pending.

| Field | Type | Required | Description |
|---|---|---|---|
| `appointmentId` | string | yes | Appointment identifier. |
| `patientId` | string | yes | Patient identifier. |
| `doctorId` | string | yes | Doctor identifier. |
| `start` | date-time (RFC 3339) | yes | Scheduled start. |
| `end` | date-time (RFC 3339) | yes | Scheduled end. |

**Notes:** Do not publish `appointment.cancelled` as well. The cause-specific event carries the same identifiers.

### `appointment.cancelled_doctor_absent`

- **Description:** An appointment has been cancelled because the doctor recorded an absence (status `CANCELLED_DOCTOR_ABSENT`).
- **Publisher:** appointment-service, as a consequence of consuming `doctor.absence_recorded`.
- **Consumers:** notification-service (patient notice), queue-resource-service (remove the entry).
- **Business trigger:** appointment-service finds a confirmed appointment inside the absence date range and cancels it.
- **Schema:** [`schemas/appointment/appointment-cancelled-doctor-absent.schema.json`](schemas/appointment/appointment-cancelled-doctor-absent.schema.json)
- **Status:** Topology ready through the `appointment.*` binding; implementation pending.

| Field | Type | Required | Description |
|---|---|---|---|
| `appointmentId` | string | yes | Appointment identifier. |
| `patientId` | string | yes | Patient identifier. |
| `doctorId` | string | yes | Absent doctor identifier. |
| `start` | date-time (RFC 3339) | yes | Scheduled start. |
| `end` | date-time (RFC 3339) | yes | Scheduled end. |
| `absenceId` | string | yes | Absence that caused the cancellation. |

**Notes:** The publisher should reuse the correlation ID of the triggering `doctor.absence_recorded` event so the absence, the cancellations and the notifications are traceable as one operation. Do not publish `appointment.cancelled` as well.

### `doctor.absence_recorded`

- **Description:** A doctor has recorded an absence for an inclusive date range.
- **Publisher:** doctor-availability-service.
- **Consumers:** appointment-service (cancel affected appointments), notification-service (inform affected patients).
- **Business trigger:** successful absence-creation transaction.
- **Schema:** [`schemas/doctor/doctor-absence-recorded.schema.json`](schemas/doctor/doctor-absence-recorded.schema.json)
- **Status:** Topology ready (two queues and two bindings); implementation pending.

| Field | Type | Required | Description |
|---|---|---|---|
| `absenceId` | string | yes | Absence identifier. |
| `doctorId` | string | yes | Doctor identifier. |
| `fromDate` | date | yes | First day, inclusive, clinic-local. |
| `toDate` | date | yes | Last day, inclusive, clinic-local. |
| `reason` | string | yes | Reason (max 100 characters in the current UI). Avoid sensitive medical detail. |

**Notes:** The frontend's stale comment says `doctor.absence.recorded`; the implemented routing key is `doctor.absence_recorded`. Dates, not timestamps, match the absence model (`from`/`to`). appointment-service must query its own database for appointments in the range; the event does not carry the affected appointment list.

### `doctor.rated`

- **Description:** A patient has submitted a rating for a completed appointment.
- **Publisher:** feedback-service.
- **Consumers:** doctor-availability-service (update average rating and rating count).
- **Business trigger:** successful rating transaction, after feedback-service has verified that the appointment is completed and not already rated.
- **Schema:** [`schemas/doctor/doctor-rated.schema.json`](schemas/doctor/doctor-rated.schema.json)
- **Status:** Topology ready (one queue and binding); implementation pending.

| Field | Type | Required | Description |
|---|---|---|---|
| `feedbackId` | string | yes | Rating identifier. |
| `doctorId` | string | yes | Rated doctor. |
| `appointmentId` | string | yes | Completed appointment; enforces one rating per appointment. |
| `score` | integer 1–5 | yes | Rating score. The patient API calls this `stars`. |

**Notes:** The free-text comment stays in feedback-service; doctor-availability-service does not need it and it may contain sensitive content. The event carries no patient identifier.

### `user.registered`

- **Description:** A user account has been created.
- **Publisher:** user-auth-service.
- **Consumers:** None currently.
- **Business trigger:** successful patient sign-up, doctor registration or staff-account creation.
- **Schema:** [`schemas/user/user-registered.schema.json`](schemas/user/user-registered.schema.json)
- **Status:** Proposed, no topology.

| Field | Type | Required | Description |
|---|---|---|---|
| `userId` | string | yes | New account identifier. |
| `role` | enum | yes | `PATIENT`, `DOCTOR`, `STAFF`, `ADMIN` or `SUPER_ADMIN`. |

**Notes:** The user-auth README says "user events (to be defined)". This is the only concrete event justified by its operations. No service has a documented need for it; do not create a queue or binding until that need is agreed. Contact data (email/phone) is deliberately excluded from the event.

## Candidate events not approved

These are recorded so they are not silently invented later.

| Candidate | Evidence | Why it is not in the catalog |
|---|---|---|
| `appointment.no_show` | Frontend `markNoShow()` and `NO_SHOW` status; `POST /appointments/{id}/no-show` TODO | appointment-service README's status list does not include `NO_SHOW`. Confirm the service contract and whether a no-show is distinct from `AUTO_CANCELLED_LATE` before publishing. If approved, it would likely have the same payload as `appointment.cancelled` and the same subscribers. |
| `doctor.working_hours_changed` | Doctor schedule editor | No documented consumer. Slot availability is read synchronously by the booking flow. |
| `doctor.price_changed` | Doctor price form | No documented consumer. Price is read synchronously during search/booking. |
| `medical_report.created` | Medical report form | medical-records-service README says it publishes nothing; no consumer is documented. |
| `queue.entry_called` / `queue.entry_status_changed` | Queue manager UI | queue-resource-service README says it publishes nothing; live views use WebSocket. |
| `user.role_changed` | Admin user management | No documented consumer. |
| `notification.sent` / `notification.failed` | Notification status model | Operational state, not a cross-service business fact. |

## Events explicitly not created

- **A second appointment event for the same fact.** Each appointment state change has exactly one event. In particular, a doctor-absence cancellation emits only `appointment.cancelled_doctor_absent`, and a late auto-cancel emits only `appointment.auto_cancelled_late`.
- **Database-level events.** Row inserts/updates that are not meaningful business facts are not published.
- **Commands.** Events describe what happened. A service must not publish `appointment.cancel` to ask another service to cancel; the owning service performs the operation and publishes the resulting fact.
- **PII-rich events.** Names, emails, phone numbers, free-text medical data and full database entities are excluded. Consumers use identifiers and their own data or synchronous APIs.
