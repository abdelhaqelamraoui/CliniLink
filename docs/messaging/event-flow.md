# Event Flows

This document shows the concrete business flows of the project. The consumer side of the appointment flows exists in queue-resource-service; publishers and the other consumers are the target design, derived from report section 6.5, the service READMEs and the frontend.

Notation:

- `─────▶` synchronous REST call.
- `═════▶` asynchronous event through RabbitMQ.
- `DB` is the service's own database; no service touches another service's DB.

## 1. Book an appointment

```text
Patient app
   │ POST /api/v1/appointments  (Idempotency-Key, X-Correlation-ID)
   ▼
API Gateway ─────▶ appointment-service
                       │
                       ├─────▶ doctor-availability-service: validate doctor/slot
                       │       (REST; recommended -- booking is documented as atomic,
                       │        and the frontend reads slots from this service)
                       ├──▶ Appointments DB: insert appointment (CONFIRMED)
                       │    + insert outbox row      [one transaction]
                       │
                       └── outbox relay ──▶ clinilink.events
                                              routing key: appointment.booked
                                              envelope: event_id, aggregate_version, correlation_id, payload
                                                 │
                        ┌────────────────────────┼────────────────────────┐
                        ▼                        ▼                        ▼
        notification-service       queue-resource-service     doctor-availability-service
        .appointment-events        .appointment-events        .appointment-events
                        │                        │                        │
                        ▼                        ▼                        ▼
        send booking confirmation   prepare/refresh queue     mark the slot taken in
                                    projection                its free-slot list
```

- **Event:** `appointment.booked`.
- **Why asynchronous:** the patient already has a confirmed appointment; email/in-app delivery, the queue projection and the free-slot list must not block or fail the booking.
- **Why the slot check is synchronous:** the slot must be rejected atomically (`409 SLOT_TAKEN`); an event cannot provide an immediate answer. appointment-service calls doctor-availability-service directly on the internal network, not through the gateway, and its unique constraint on (doctor, date, start time) is the final guard (see [architecture section 7.5](architecture.md#75-free-slots-and-schedule-changes)).
- **Idempotency:** the API's `Idempotency-Key` prevents a retried booking from creating a second appointment. The event's `event_id` prevents a redelivered message from creating a second notification.

## 2. Reschedule an appointment

```text
Patient app
   │ POST /appointments/{id}/reschedule  { start }
   ▼
API Gateway ─────▶ appointment-service
                       ├─────▶ doctor-availability-service: validate new slot
                       ├──▶ Appointments DB: update start/end + outbox [one transaction]
                       └── outbox ──▶ appointment.rescheduled
                                          │
                        ┌─────────────────┴─────────────────┐
                        ▼                                   ▼
              notification-service                 queue-resource-service
              send change alert                    update expected time
```

- **Event:** `appointment.rescheduled` with `previous_start_time`/`previous_end_time`.
- **Business reason:** notification-service must explain the change; queue-resource-service must show the new expected time.

## 3. Cancel an appointment

```text
Patient app / back-office
   │ POST /appointments/{id}/cancel  { reason? }
   ▼
API Gateway ─────▶ appointment-service
                       ├──▶ Appointments DB: status CANCELLED + outbox [one transaction]
                       └── outbox ──▶ appointment.cancelled
                                          │
                        ┌─────────────────┴─────────────────┐
                        ▼                                   ▼
              notification-service                 queue-resource-service
              tell the patient                     remove the queue entry
```

- **Event:** `appointment.cancelled`.
- **Important:** a cancellation caused by a doctor absence or by the late auto-cancel job must **not** emit this event. Those flows emit their cause-specific event, so a consumer never receives two cancellation facts for the same appointment.

## 4. Check in and enter the queue

```text
Doctor portal / staff
   │ POST /appointments/{id}/check-in
   ▼
API Gateway ─────▶ appointment-service
                       ├──▶ Appointments DB: status CHECKED_IN + outbox [one transaction]
                       └── outbox ──▶ appointment.checked_in
                                          │
                                          ▼
                            queue-resource-service.appointment-events
                                          │
                                          ├──▶ Queue DB / Redis: create or activate entry (WAITING)
                                          └──▶ WebSocket snapshot to patient app / waiting-room screen
```

- **Event:** `appointment.checked_in`.
- **Why asynchronous:** the queue is a projection. A short delay is acceptable; the appointment transaction must not wait for Redis or WebSocket clients.
- **notification-service:** it is technically bound through `appointment.*`, but its README documents no check-in notification. It should acknowledge and ignore the event (or the binding can be narrowed later).

## 5. Complete a consultation

```text
Doctor portal / appointment-service status transition
   │ No explicit frontend "complete" endpoint was found; the documented
   │ appointment status includes COMPLETED. The service performs the transition.
   ▼
API Gateway ─────▶ appointment-service
                       ├──▶ Appointments DB: status COMPLETED + outbox [one transaction]
                       └── outbox ──▶ appointment.completed
                                          │
                                          ▼
        ┌─────────────────────────────────┼──────────────────────────────────┐
        ▼                                 ▼                                  ▼
 queue-resource-service       medical-records-service             doctor-availability-service
 .appointment-events          .appointment-completed              .appointment-events
        │                                 │                                  │
        └──▶ entry DONE ──▶ WebSocket     └──▶ report allowed               └──▶ completed visit recorded
```

- **Event:** `appointment.completed`, with the three subscribers of report section 6.5.
- feedback-service still checks synchronously with appointment-service that the appointment is completed and not yet rated before accepting a rating (it needs an immediate allow/deny).
- When the doctor then saves the report, medical-records-service publishes `report.created`. No service consumes it: a report notification is not in class diagram CD8. The report content never leaves medical-records-service.

## 6. Record a doctor absence and cancel affected appointments

This is the most important chained flow. It crosses three services and two event types.

```text
Doctor portal
   │ POST /doctors/{doctor_id}/absences  { from, to, reason }
   ▼
API Gateway ─────▶ doctor-availability-service
                       ├──▶ Doctor DB: insert absence + outbox [one transaction]
                       └── outbox ──▶ clinilink.events
                                        routing key: doctor.absence_recorded
                                        correlation_id: C
                                           │
                    ┌──────────────────────┴──────────────────────┐
                    ▼                                             ▼
    appointment-service.doctor-absence              notification-service.doctor-absence
                    │                                             │
                    ├── find confirmed appointments               └── absence alert handling
                    │   inside [from_date, to_date]                     (avoid duplicating the
                    │                                                   per-appointment notices)
                    ├── for each: status CANCELLED_DOCTOR_ABSENT
                    │   + outbox [one transaction per appointment]
                    │
                    └── outbox ──▶ appointment.cancelled_doctor_absent (correlation_id: C)
                                           │
                         ┌─────────────────┴─────────────────┐
                         ▼                                   ▼
               notification-service                 queue-resource-service
               tell the patient                     remove the entry
```

- **Events:** `doctor.absence_recorded`, then one `appointment.cancelled_doctor_absent` per affected appointment.
- **Ownership:** doctor-availability-service owns the absence; appointment-service owns the cancellations. Neither writes the other's database.
- **Correlation:** all events reuse correlation ID `C`, so traces show the absence and its consequences as one operation.
- **Duplicate-notification risk:** notification-service receives both the absence event and the cancellation events. It must use different templates or suppress the generic absence alert for patients who receive a specific cancellation notice. This is a consumer design decision, not a reason to remove either event.
- **Idempotency:** if `doctor.absence_recorded` is redelivered, appointment-service must not cancel or notify twice. It should use the event ID inbox and check the appointment's current status.

## 7. Auto-cancel a late appointment

```text
Scheduler (inside appointment-service)
   │ periodic job
   ▼
appointment-service
   ├── find CONFIRMED appointments past the grace period
   ├── for each: status AUTO_CANCELLED_LATE + outbox [one transaction per appointment]
   └── outbox ──▶ appointment.auto_cancelled_late
                         │
           ┌─────────────┴─────────────┐
           ▼                           ▼
 notification-service         queue-resource-service
 tell the patient              remove/close the entry
```

- **Event:** `appointment.auto_cancelled_late`.
- **Why a separate event:** the cause is automatic lateness, not a patient/staff cancellation. The status and the notification copy differ.
- **No generic cancellation:** do not also publish `appointment.cancelled`.

## 8. Rate a doctor

```text
Patient app
   │ POST /api/v1/ratings  { appointment_id, stars: 1..5, comment? }
   ▼
API Gateway ─────▶ feedback-service
                       ├─────▶ appointment-service: verify appointment is COMPLETED
                       │       and belongs to the patient (REST)
                       ├──▶ Feedbacks DB: insert rating (one per appointment)
                       │    + outbox [one transaction]
                       └── outbox ──▶ doctor.rated
                                          │
                                          ▼
                            doctor-availability-service.doctor-rated
                                          │
                                          └──▶ Doctor DB: update rating average/count
```

- **Event:** `doctor.rated` with `score` 1–5 (the API calls it `stars`).
- **Why synchronous validation:** feedback-service must reject a rating for a non-completed appointment (`409`) and enforce one rating per appointment (`409 ALREADY_RATED`).
- **Privacy:** the free-text comment stays in feedback-service; the event carries no comment and no patient identifier.

## 9. Register a user (proposed)

```text
Patient/doctor sign-up or admin invitation
   │ POST /users/register or POST /users
   ▼
API Gateway ─────▶ user-auth-service
                       ├──▶ User DB: create account
                       └── outbox ──▶ user.registered
                                          │
                                          └── no consumer today (no queue, no binding)
```

- **Event:** `user.registered`, proposed.
- **Do not implement** until a consumer requirement is agreed. The user-auth README says "user events (to be defined)"; this is the only concrete event its operations justify.

## 10. Synchronous interactions that remain REST

These are intentionally not event flows:

| Interaction | Why REST |
|---|---|
| Patient searches doctors / reads slots | Read-only query, needs immediate results. |
| Booking validates the selected slot | Must atomically reject a taken slot. |
| Reschedule validates the new slot | Same. |
| Patient loads appointments / doctor agenda | Read-only query scoped by token. |
| feedback-service verifies a completed appointment | Needs an immediate allow/deny decision. |
| medical-records-service verifies a completed appointment | Same. |
| Queue snapshot and call-next | Immediate read/write with optimistic concurrency and WebSocket push. |
| Admin overview and staff management | Read/write administration, no cross-service fact. |
| Notification fetches contact details | Needs current data; events carry no PII. The exact mechanism (REST to user-auth or a local contact projection) is an open decision. |

## 11. Event chain summary

```text
doctor.absence_recorded
   └── appointment-service cancels appointments
          └── appointment.cancelled_doctor_absent (per appointment)
                 ├── notification-service
                 └── queue-resource-service

appointment.booked / rescheduled / cancelled / checked_in / completed / no_show / expired
   ├── notification-service (where a template exists; others acked and ignored)
   └── queue-resource-service

appointment.completed
   ├── medical-records-service
   └── doctor-availability-service

report.created
   └── (no consumer)

doctor.rated
   └── doctor-availability-service

user.registered
   └── (none)
```
