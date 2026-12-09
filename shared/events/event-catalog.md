# CliniLink Event Catalog

The approved business events, their publishers and subscribers. This is the human-readable contract;
the machine-readable schemas are in [`schemas/`](schemas/) and the field tables below are taken from them.

## Envelope

Every event uses the common envelope of report section 6.5
([`schemas/common/event-envelope.schema.json`](schemas/common/event-envelope.schema.json)):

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
  "payload": { "...": "event-specific, see below" }
}
```

| Field | Meaning |
|---|---|
| `event_id` | UUID of this occurrence; consumers' idempotency key; AMQP `message_id`. |
| `event_type` | The routing key in PascalCase: `appointment.booked` → `AppointmentBooked`. |
| `event_version` | Contract version, 1 for every event today. |
| `aggregate_id` | The entity the event is about (appointment, absence, rating, report, user). |
| `aggregate_version` | Version of that entity after the change. Consumers ignore an event whose version is not higher than the last one applied: this is how late or out-of-order copies are handled. |
| `occurred_at` | When the fact happened (RFC 3339, with offset). |
| `correlation_id` | Traces one operation across HTTP calls and events. |
| `producer` | Publishing service. |
| `payload` | Event-specific fields, snake_case. |

## Status legend

| Status | Meaning |
|---|---|
| **Topology ready** | The queue and binding exist in `message-broker/definitions.json`. |
| **Implemented** | The publisher writes the event to its transactional outbox, and every consumer listed has code. |
| **Proposed, no topology** | Justified by a business operation, but no consumer requirement yet; no queue or binding. |

## Naming rules

- Routing key `<domain>.<action>`, lowercase, snake_case after the dot: `auto_cancelled_late`, `cancelled_doctor_absent`, `absence_recorded`.
- Domains are singular nouns: `appointment`, `doctor`, `report`, `user`.
- Actions are completed facts: `booked`, `rescheduled`, `cancelled`, `checked_in`, `completed`, `no_show`, `expired`, `absence_recorded`, `rated`, `created`, `registered`.
- `event_type` is the routing key in PascalCase (report section 6.5): `appointment.cancelled_doctor_absent` → `AppointmentCancelledDoctorAbsent`.

## Catalog summary

| Event | Routing key | Publisher | Subscribers | Business trigger | Status |
|---|---|---|---|---|---|
| `appointment.booked` | `appointment.booked` (`AppointmentBooked`) | appointment-service | notification-service, queue-resource-service, doctor-availability-service | The booking transaction commits (slot validated, appointment stored). | Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented. |
| `appointment.rescheduled` | `appointment.rescheduled` (`AppointmentRescheduled`) | appointment-service | notification-service, queue-resource-service, doctor-availability-service | The reschedule transaction commits. | Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented. |
| `appointment.cancelled` | `appointment.cancelled` (`AppointmentCancelled`) | appointment-service | notification-service, queue-resource-service, doctor-availability-service | A patient or staff member cancels. | Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented. |
| `appointment.checked_in` | `appointment.checked_in` (`AppointmentCheckedIn`) | appointment-service | queue-resource-service | The patient is marked as arrived. | Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented. |
| `appointment.completed` | `appointment.completed` (`AppointmentCompleted`) | appointment-service | queue-resource-service, medical-records-service, doctor-availability-service | The consultation is marked completed. | Implemented: appointment-service publishes it; queue-resource-service, medical-records-service and doctor-availability-service consume it. |
| `appointment.auto_cancelled_late` | `appointment.auto_cancelled_late` (`AppointmentAutoCancelledLate`) | appointment-service | notification-service, queue-resource-service, doctor-availability-service | The scheduled job cancels an appointment past its grace period. | Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented. |
| `appointment.cancelled_doctor_absent` | `appointment.cancelled_doctor_absent` (`AppointmentCancelledDoctorAbsent`) | appointment-service | notification-service, queue-resource-service, doctor-availability-service | appointment-service consumes `doctor.absence_recorded` and cancels each appointment in the range. | Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented. |
| `appointment.no_show` | `appointment.no_show` (`AppointmentNoShow`) | appointment-service | queue-resource-service | Staff mark that the patient did not come. | Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented. |
| `appointment.expired` | `appointment.expired` (`AppointmentExpired`) | appointment-service | queue-resource-service | The appointment reaches status `EXPIRED`. | Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented. |
| `doctor.absence_recorded` | `doctor.absence_recorded` (`DoctorAbsenceRecorded`) | doctor-availability-service | appointment-service, notification-service | A doctor's absence is recorded. | Implemented (publisher and consumers). |
| `doctor.rated` | `doctor.rated` (`DoctorRated`) | feedback-service | doctor-availability-service | A patient rates a completed appointment (feedback-service has checked it is completed and not already rated). | Implemented (publisher and consumer). |
| `report.created` | `report.created` (`ReportCreated`) | medical-records-service | notification-service | A doctor saves the report of a consultation. | Implemented (publisher and consumer). |
| `user.registered` | `user.registered` (`UserRegistered`) | user-auth-service | None | An account is created. | Proposed, no topology. |

## Event details

### `appointment.booked`

- **Description:** Published by appointment-service after an appointment has been created and committed. notification-service sends the confirmation; queue-resource-service adds the patient to the doctor's queue, and to the resource's queue when resource_id is set.
- **`event_type`:** `AppointmentBooked`. **Publisher:** appointment-service. **`aggregate_id`:** identifier of the appointment.
- **Consumers:** notification-service (send the booking confirmation); queue-resource-service (add the patient to the doctor's queue, and to the resource's queue when `resource_id` is set); doctor-availability-service (mark the slot as taken in its free-slot list).
- **Business trigger:** The booking transaction commits (slot validated, appointment stored).
- **Schema:** [`schemas/appointment/appointment-booked.schema.json`](schemas/appointment/appointment-booked.schema.json)
- **Status:** Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented.

| Field | Type | Required | Description |
|---|---|---|---|
| `patient_id` | string (uuid) | yes | Patient. The event carries no name, email or phone number. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `facility_id` | string (uuid) | yes | Facility where the appointment takes place. |
| `resource_id` | string or null (uuid) | no | Room, equipment or lab the appointment also uses, if any. queue-resource-service adds the patient to that resource's queue (FR20). |
| `appointment_date` | string (date) | yes | Appointment day, clinic-local (Europe/Paris). |
| `start_time` | string (HH:MM) | yes | Start, clinic-local wall-clock time (HH:MM). |
| `end_time` | string (HH:MM) | yes | End, clinic-local wall-clock time (HH:MM). |

**Notes:** The project name `appointment.booked` is kept; do not also publish `appointment.created` for the same fact.

### `appointment.rescheduled`

- **Description:** Published by appointment-service after an appointment has been moved. The payload holds the new values (day, time, doctor, resource) and the previous slot, so notification-service can explain the change and queue-resource-service can move the entry.
- **`event_type`:** `AppointmentRescheduled`. **Publisher:** appointment-service. **`aggregate_id`:** identifier of the appointment.
- **Consumers:** notification-service (send a change alert with the old and new slot); queue-resource-service (move the entry to the new day, doctor or resource, or update its time); doctor-availability-service (free the previous slot, take the new one).
- **Business trigger:** The reschedule transaction commits.
- **Schema:** [`schemas/appointment/appointment-rescheduled.schema.json`](schemas/appointment/appointment-rescheduled.schema.json)
- **Status:** Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented.

| Field | Type | Required | Description |
|---|---|---|---|
| `patient_id` | string (uuid) | yes | Patient. The event carries no name, email or phone number. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `facility_id` | string (uuid) | yes | Facility where the appointment takes place. |
| `resource_id` | string or null (uuid) | no | Room, equipment or lab the appointment also uses, if any. queue-resource-service adds the patient to that resource's queue (FR20). |
| `appointment_date` | string (date) | yes | Appointment day, clinic-local (Europe/Paris). |
| `start_time` | string (HH:MM) | yes | Start, clinic-local wall-clock time (HH:MM). |
| `end_time` | string (HH:MM) | yes | End, clinic-local wall-clock time (HH:MM). |
| `previous_appointment_date` | string (date) | yes | Day of the slot that was replaced. |
| `previous_start_time` | string (HH:MM) | yes | Start of the slot that was replaced. |
| `previous_end_time` | string (HH:MM) | yes | End of the slot that was replaced. |

**Notes:** The payload holds the **new** values; `previous_*` fields describe the replaced slot, so notification-service needs no extra call.

### `appointment.cancelled`

- **Description:** Published by appointment-service when a patient or staff member cancels. Not published for cancellations caused by a doctor absence or the late auto-cancel job: those have their own events.
- **`event_type`:** `AppointmentCancelled`. **Publisher:** appointment-service. **`aggregate_id`:** identifier of the appointment.
- **Consumers:** notification-service (tell the patient); queue-resource-service (remove the entry); doctor-availability-service (free the slot).
- **Business trigger:** A patient or staff member cancels.
- **Schema:** [`schemas/appointment/appointment-cancelled.schema.json`](schemas/appointment/appointment-cancelled.schema.json)
- **Status:** Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented.

| Field | Type | Required | Description |
|---|---|---|---|
| `patient_id` | string (uuid) | yes | Patient. The event carries no name, email or phone number. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `facility_id` | string (uuid) | yes | Facility where the appointment takes place. |
| `resource_id` | string or null (uuid) | no | Room, equipment or lab the appointment also uses, if any. queue-resource-service adds the patient to that resource's queue (FR20). |
| `appointment_date` | string (date) | yes | Appointment day, clinic-local (Europe/Paris). |
| `start_time` | string (HH:MM) | yes | Start, clinic-local wall-clock time (HH:MM). |
| `end_time` | string (HH:MM) | yes | End, clinic-local wall-clock time (HH:MM). |
| `cancellation_reason` | string or null | no | Optional reason chosen by the user. No medical detail. |

**Notes:** Not published for cancellations caused by a doctor absence or the late auto-cancel job: those causes have their own events, so consumers receive exactly one cancellation fact per appointment.

### `appointment.checked_in`

- **Description:** Published by appointment-service when the patient is marked as arrived. queue-resource-service marks the queue entry as checked in.
- **`event_type`:** `AppointmentCheckedIn`. **Publisher:** appointment-service. **`aggregate_id`:** identifier of the appointment.
- **Consumers:** queue-resource-service (mark the entry as checked in).
- **Business trigger:** The patient is marked as arrived.
- **Schema:** [`schemas/appointment/appointment-checked-in.schema.json`](schemas/appointment/appointment-checked-in.schema.json)
- **Status:** Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented.

| Field | Type | Required | Description |
|---|---|---|---|
| `patient_id` | string (uuid) | yes | Patient. The event carries no name, email or phone number. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `facility_id` | string (uuid) | yes | Facility where the appointment takes place. |
| `resource_id` | string or null (uuid) | no | Room, equipment or lab the appointment also uses, if any. queue-resource-service adds the patient to that resource's queue (FR20). |
| `appointment_date` | string (date) | yes | Appointment day, clinic-local (Europe/Paris). |
| `start_time` | string (HH:MM) | yes | Start, clinic-local wall-clock time (HH:MM). |
| `end_time` | string (HH:MM) | yes | End, clinic-local wall-clock time (HH:MM). |

**Notes:** notification-service also receives it through `appointment.*` but has no use for it: it acknowledges and ignores it.

### `appointment.completed`

- **Description:** Published by appointment-service when the consultation is completed. queue-resource-service closes the entry; medical-records-service allows a report for it; doctor-availability-service records the completed visit (rating eligibility).
- **`event_type`:** `AppointmentCompleted`. **Publisher:** appointment-service. **`aggregate_id`:** identifier of the appointment.
- **Consumers:** queue-resource-service (close the entry (DONE)); medical-records-service (allow a report for this consultation); doctor-availability-service (record the completed visit (rating eligibility)).
- **Business trigger:** The consultation is marked completed.
- **Schema:** [`schemas/appointment/appointment-completed.schema.json`](schemas/appointment/appointment-completed.schema.json)
- **Status:** Implemented: appointment-service publishes it; queue-resource-service, medical-records-service and doctor-availability-service consume it.

| Field | Type | Required | Description |
|---|---|---|---|
| `patient_id` | string (uuid) | yes | Patient. The event carries no name, email or phone number. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `facility_id` | string (uuid) | yes | Facility where the appointment takes place. |
| `resource_id` | string or null (uuid) | no | Room, equipment or lab the appointment also uses, if any. queue-resource-service adds the patient to that resource's queue (FR20). |
| `appointment_date` | string (date) | yes | Appointment day, clinic-local (Europe/Paris). |
| `start_time` | string (HH:MM) | yes | Start, clinic-local wall-clock time (HH:MM). |
| `end_time` | string (HH:MM) | yes | End, clinic-local wall-clock time (HH:MM). |

**Notes:** Subscribers as in report section 6.5. notification-service also receives it through `appointment.*` and ignores it.

### `appointment.auto_cancelled_late`

- **Description:** Published by appointment-service's scheduled job when it cancels a late appointment. Not published together with appointment.cancelled.
- **`event_type`:** `AppointmentAutoCancelledLate`. **Publisher:** appointment-service. **`aggregate_id`:** identifier of the appointment.
- **Consumers:** notification-service (tell the patient); queue-resource-service (remove the entry); doctor-availability-service (free the slot).
- **Business trigger:** The scheduled job cancels an appointment past its grace period.
- **Schema:** [`schemas/appointment/appointment-auto-cancelled-late.schema.json`](schemas/appointment/appointment-auto-cancelled-late.schema.json)
- **Status:** Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented.

| Field | Type | Required | Description |
|---|---|---|---|
| `patient_id` | string (uuid) | yes | Patient. The event carries no name, email or phone number. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `facility_id` | string (uuid) | yes | Facility where the appointment takes place. |
| `resource_id` | string or null (uuid) | no | Room, equipment or lab the appointment also uses, if any. queue-resource-service adds the patient to that resource's queue (FR20). |
| `appointment_date` | string (date) | yes | Appointment day, clinic-local (Europe/Paris). |
| `start_time` | string (HH:MM) | yes | Start, clinic-local wall-clock time (HH:MM). |
| `end_time` | string (HH:MM) | yes | End, clinic-local wall-clock time (HH:MM). |

**Notes:** Do not publish `appointment.cancelled` as well.

### `appointment.cancelled_doctor_absent`

- **Description:** Published by appointment-service for each appointment it cancels after consuming doctor.absence_recorded. Reuse the correlation_id of that absence event. Not published together with appointment.cancelled.
- **`event_type`:** `AppointmentCancelledDoctorAbsent`. **Publisher:** appointment-service. **`aggregate_id`:** identifier of the appointment.
- **Consumers:** notification-service (tell the patient the doctor is absent); queue-resource-service (remove the entry); doctor-availability-service (free the slot).
- **Business trigger:** appointment-service consumes `doctor.absence_recorded` and cancels each appointment in the range.
- **Schema:** [`schemas/appointment/appointment-cancelled-doctor-absent.schema.json`](schemas/appointment/appointment-cancelled-doctor-absent.schema.json)
- **Status:** Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented.

| Field | Type | Required | Description |
|---|---|---|---|
| `patient_id` | string (uuid) | yes | Patient. The event carries no name, email or phone number. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `facility_id` | string (uuid) | yes | Facility where the appointment takes place. |
| `resource_id` | string or null (uuid) | no | Room, equipment or lab the appointment also uses, if any. queue-resource-service adds the patient to that resource's queue (FR20). |
| `appointment_date` | string (date) | yes | Appointment day, clinic-local (Europe/Paris). |
| `start_time` | string (HH:MM) | yes | Start, clinic-local wall-clock time (HH:MM). |
| `end_time` | string (HH:MM) | yes | End, clinic-local wall-clock time (HH:MM). |
| `absence_id` | string (uuid) | yes | Absence that caused the cancellation. |

**Notes:** Reuse the `correlation_id` of the triggering absence event, so the absence, the cancellations and the notifications trace as one operation. Do not publish `appointment.cancelled` as well.

### `appointment.no_show`

- **Description:** Published by appointment-service when staff mark that the patient did not come. queue-resource-service removes the entry.
- **`event_type`:** `AppointmentNoShow`. **Publisher:** appointment-service. **`aggregate_id`:** identifier of the appointment.
- **Consumers:** queue-resource-service (remove the entry).
- **Business trigger:** Staff mark that the patient did not come.
- **Schema:** [`schemas/appointment/appointment-no-show.schema.json`](schemas/appointment/appointment-no-show.schema.json)
- **Status:** Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented.

| Field | Type | Required | Description |
|---|---|---|---|
| `patient_id` | string (uuid) | yes | Patient. The event carries no name, email or phone number. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `facility_id` | string (uuid) | yes | Facility where the appointment takes place. |
| `resource_id` | string or null (uuid) | no | Room, equipment or lab the appointment also uses, if any. queue-resource-service adds the patient to that resource's queue (FR20). |
| `appointment_date` | string (date) | yes | Appointment day, clinic-local (Europe/Paris). |
| `start_time` | string (HH:MM) | yes | Start, clinic-local wall-clock time (HH:MM). |
| `end_time` | string (HH:MM) | yes | End, clinic-local wall-clock time (HH:MM). |

**Notes:** notification-service receives it through `appointment.*` and ignores it. Confirm the status name with appointment-service (see Open questions).

### `appointment.expired`

- **Description:** Published by appointment-service when an appointment expires without being honoured (status EXPIRED). queue-resource-service removes the entry.
- **`event_type`:** `AppointmentExpired`. **Publisher:** appointment-service. **`aggregate_id`:** identifier of the appointment.
- **Consumers:** queue-resource-service (remove the entry).
- **Business trigger:** The appointment reaches status `EXPIRED`.
- **Schema:** [`schemas/appointment/appointment-expired.schema.json`](schemas/appointment/appointment-expired.schema.json)
- **Status:** Implemented: appointment-service publishes it through its outbox; the consumers listed are implemented.

| Field | Type | Required | Description |
|---|---|---|---|
| `patient_id` | string (uuid) | yes | Patient. The event carries no name, email or phone number. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `facility_id` | string (uuid) | yes | Facility where the appointment takes place. |
| `resource_id` | string or null (uuid) | no | Room, equipment or lab the appointment also uses, if any. queue-resource-service adds the patient to that resource's queue (FR20). |
| `appointment_date` | string (date) | yes | Appointment day, clinic-local (Europe/Paris). |
| `start_time` | string (HH:MM) | yes | Start, clinic-local wall-clock time (HH:MM). |
| `end_time` | string (HH:MM) | yes | End, clinic-local wall-clock time (HH:MM). |

**Notes:** `EXPIRED` exists in appointment-service's code (`AppointmentStatus`). notification-service receives it through `appointment.*` and ignores it.

### `doctor.absence_recorded`

- **Description:** Published by doctor-availability-service after a doctor's absence is recorded. appointment-service cancels the appointments in the range (and publishes appointment.cancelled_doctor_absent for each); notification-service informs the patients.
- **`event_type`:** `DoctorAbsenceRecorded`. **Publisher:** doctor-availability-service. **`aggregate_id`:** identifier of the absence.
- **Consumers:** appointment-service (cancel the appointments in the range); notification-service (inform the affected patients).
- **Business trigger:** A doctor's absence is recorded.
- **Schema:** [`schemas/doctor/doctor-absence-recorded.schema.json`](schemas/doctor/doctor-absence-recorded.schema.json)
- **Status:** Implemented: doctor-availability-service publishes it through its outbox; appointment-service and notification-service consume it.

| Field | Type | Required | Description |
|---|---|---|---|
| `absence_id` | string (uuid) | yes | Absence. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `from_date` | string (date) | yes | First day, inclusive, clinic-local. |
| `to_date` | string (date) | yes | Last day, inclusive, clinic-local. |
| `reason` | string | yes | Reason shown to staff. No medical detail. |

**Notes:** Dates, not timestamps, as in the absence model. appointment-service finds the affected appointments in its own database; the event does not list them.

### `doctor.rated`

- **Description:** Published by feedback-service after a patient rates a completed appointment. doctor-availability-service updates the doctor's average rating and count.
- **`event_type`:** `DoctorRated`. **Publisher:** feedback-service. **`aggregate_id`:** identifier of the rating.
- **Consumers:** doctor-availability-service (update the average rating and rating count).
- **Business trigger:** A patient rates a completed appointment (feedback-service has checked it is completed and not already rated).
- **Schema:** [`schemas/doctor/doctor-rated.schema.json`](schemas/doctor/doctor-rated.schema.json)
- **Status:** Implemented: feedback-service publishes it through its outbox; doctor-availability-service consumes it.

| Field | Type | Required | Description |
|---|---|---|---|
| `rating_id` | string (uuid) | yes | Rating. |
| `doctor_id` | string (uuid) | yes | Doctor. |
| `appointment_id` | string (uuid) | yes | Rated appointment (one rating per appointment). |
| `score` | integer 1–5 | yes | 1 to 5 stars. The comment stays in feedback-service. |

**Notes:** The comment stays in feedback-service. The patient API calls the score `stars`.

### `report.created`

- **Description:** Published by medical-records-service after a doctor saves the report of a consultation. notification-service tells the patient a report is available. The report content never leaves medical-records-service.
- **`event_type`:** `ReportCreated`. **Publisher:** medical-records-service. **`aggregate_id`:** identifier of the medical report.
- **Consumers:** notification-service (tell the patient a report is available).
- **Business trigger:** A doctor saves the report of a consultation.
- **Schema:** [`schemas/report/report-created.schema.json`](schemas/report/report-created.schema.json)
- **Status:** Implemented: medical-records-service publishes it through its outbox; notification-service consumes it.

| Field | Type | Required | Description |
|---|---|---|---|
| `report_id` | string (uuid) | yes | Medical report. |
| `appointment_id` | string (uuid) | yes | Consultation the report belongs to. |
| `patient_id` | string (uuid) | yes | Patient to notify. |
| `doctor_id` | string (uuid) | yes | Author. |

**Notes:** Report section 6.5. The report content (diagnosis, prescription) never leaves medical-records-service.

### `user.registered`

- **Description:** Published by user-auth-service after an account is created. Proposed: no consumer, queue or binding yet.
- **`event_type`:** `UserRegistered`. **Publisher:** user-auth-service. **`aggregate_id`:** identifier of the user account.
- **Consumers:** none.
- **Business trigger:** An account is created.
- **Schema:** [`schemas/user/user-registered.schema.json`](schemas/user/user-registered.schema.json)
- **Status:** Proposed, no topology.

| Field | Type | Required | Description |
|---|---|---|---|
| `user_id` | string (uuid) | yes | New account. |
| `role` | `PATIENT` / `DOCTOR` / `STAFF` / `ADMIN` / `SUPER_ADMIN` | yes | Keycloak realm role of the account. |

**Notes:** No consumer is defined, so no queue or binding exists. Contact data is deliberately excluded.

## Candidate events not approved

Recorded so they are not silently invented later.

| Candidate | Evidence | Why it is not in the catalog |
|---|---|---|
| `doctor.working_hours_changed` | Doctor schedule editor | No documented consumer. Slots are read synchronously by the booking flow. |
| `doctor.price_changed` | Doctor price form | No documented consumer. The price is read synchronously during search and booking. |
| `queue.entry_called` / `queue.entry_status_changed` | Queue manager UI | queue-resource-service publishes nothing; live views use WebSocket. |
| `user.role_changed` | Admin user management | No documented consumer. |
| `notification.sent` / `notification.failed` | Notification status model | Operational state, not a cross-service business fact. |

## Events explicitly not created

- **A second event for the same fact.** Each appointment change has exactly one event. A doctor-absence cancellation emits only `appointment.cancelled_doctor_absent`; a late auto-cancel only `appointment.auto_cancelled_late`.
- **Database-level events.** Row inserts and updates that are not business facts are not published.
- **Commands.** Events describe what happened. A service never publishes `appointment.cancel` to ask another service to act.
- **PII-rich events.** Names, emails, phone numbers, free-text medical data and full database entities are excluded. Consumers use identifiers and their own data or synchronous APIs.

## Decisions on earlier open questions

1. **Appointment status names (decided 2026-12-09).** appointment-service adopts the statuses these events describe: `CONFIRMED`, `CHECKED_IN`, `COMPLETED`, `CANCELLED`, `AUTO_CANCELLED_LATE`, `CANCELLED_DOCTOR_ABSENT`, `NO_SHOW` and `EXPIRED`. The earlier statuses of branch `feature/appointment-service` (`REQUESTED`, `RESERVED`, `REJECTED`, ...) were replaced when that branch was merged into develop; the contracts did not change.
2. **Notification contact data (decided 2026-12-09).** notification-service asks user-auth-service (`GET /internal/v1/users/{id}/contact`, with its Keycloak service account) and caches the answer for a few minutes. It keeps no copy, so events never need to carry personal data.
