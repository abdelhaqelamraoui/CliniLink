# Event Subscriptions

This document maps every approved event to its publisher, subscribers, exchange, queue and binding. It must stay consistent with [`../../message-broker/definitions.json`](../../message-broker/definitions.json) and [`event-catalog.md`](event-catalog.md).

## Subscription rules

1. A publisher sends one message to the `clinilink.events` topic exchange, using the event type as the routing key. It never publishes to a queue directly.
2. Each independent subscriber has its own queue. Two services never compete on the same queue for the same event.
3. Multiple instances of the same service share that service's queue for load distribution.
4. A subscriber may bind one queue to several routing keys when it needs a family of events (for example `appointment.*`).
5. A queue has one owning service. No other service consumes from it.
6. Every queue has a matching `.dlq` and a dead-letter binding on `clinilink.dlx`.
7. A subscription is added only for a documented business need. "Another service might need it later" is not a reason.

## Subscription matrix

The **published routing key** is what the publisher writes. The **binding key** is what is configured on the queue; `appointment.*` matches exactly one word after the dot, which covers all nine appointment events.

| Event | Published routing key | Publisher | Subscriber | Exchange | Queue | Binding key | Business reason | Status |
|---|---|---|---|---|---|---|---|---|
| `appointment.booked` | `appointment.booked` | appointment-service | notification-service | `clinilink.events` | `notification-service.appointment-events` | `appointment.*` | Send the booking confirmation | Topology ready |
| `appointment.booked` | `appointment.booked` | appointment-service | queue-resource-service | `clinilink.events` | `queue-resource-service.appointment-events` | `appointment.*` | Prepare/refresh the day's queue projection | Topology ready |
| `appointment.booked` | `appointment.booked` | appointment-service | doctor-availability-service | `clinilink.events` | `doctor-availability-service.appointment-events` | `appointment.*` | Mark the slot as taken in the free-slot list | Topology ready |
| `appointment.rescheduled` | `appointment.rescheduled` | appointment-service | notification-service | `clinilink.events` | `notification-service.appointment-events` | `appointment.*` | Send a change alert with old and new slot | Topology ready |
| `appointment.rescheduled` | `appointment.rescheduled` | appointment-service | queue-resource-service | `clinilink.events` | `queue-resource-service.appointment-events` | `appointment.*` | Update the expected time in the queue | Topology ready |
| `appointment.rescheduled` | `appointment.rescheduled` | appointment-service | doctor-availability-service | `clinilink.events` | `doctor-availability-service.appointment-events` | `appointment.*` | Free the previous slot and take the new one | Topology ready |
| `appointment.cancelled` | `appointment.cancelled` | appointment-service | notification-service | `clinilink.events` | `notification-service.appointment-events` | `appointment.*` | Tell the patient the appointment is cancelled | Topology ready |
| `appointment.cancelled` | `appointment.cancelled` | appointment-service | queue-resource-service | `clinilink.events` | `queue-resource-service.appointment-events` | `appointment.*` | Remove the queue entry | Topology ready |
| `appointment.cancelled` | `appointment.cancelled` | appointment-service | doctor-availability-service | `clinilink.events` | `doctor-availability-service.appointment-events` | `appointment.*` | Free the slot | Topology ready |
| `appointment.checked_in` | `appointment.checked_in` | appointment-service | queue-resource-service | `clinilink.events` | `queue-resource-service.appointment-events` | `appointment.*` | Create or activate the waiting entry | Topology ready |
| `appointment.checked_in` | `appointment.checked_in` | appointment-service | notification-service | `clinilink.events` | `notification-service.appointment-events` | `appointment.*` | **No documented business use.** The existing wildcard binding delivers it; the consumer should acknowledge and ignore it. | Bound, justification missing |
| `appointment.checked_in` | `appointment.checked_in` | appointment-service | doctor-availability-service | `clinilink.events` | `doctor-availability-service.appointment-events` | `appointment.*` | **No use.** Delivered by the wildcard; acknowledge and ignore. | Bound, no use |
| `appointment.completed` | `appointment.completed` | appointment-service | queue-resource-service | `clinilink.events` | `queue-resource-service.appointment-events` | `appointment.*` | Close the queue entry (DONE) | Topology ready |
| `appointment.completed` | `appointment.completed` | appointment-service | medical-records-service | `clinilink.events` | `medical-records-service.appointment-completed` | `appointment.completed` | Allow a medical report for the consultation (report section 6.5) | Topology ready |
| `appointment.completed` | `appointment.completed` | appointment-service | doctor-availability-service | `clinilink.events` | `doctor-availability-service.appointment-events` | `appointment.*` | Record the completed visit, for rating eligibility (report section 6.5) | Topology ready |
| `appointment.completed` | `appointment.completed` | appointment-service | notification-service | `clinilink.events` | `notification-service.appointment-events` | `appointment.*` | **No documented business use.** The existing wildcard binding delivers it; the consumer should acknowledge and ignore it. | Bound, justification missing |
| `appointment.auto_cancelled_late` | `appointment.auto_cancelled_late` | appointment-service | notification-service | `clinilink.events` | `notification-service.appointment-events` | `appointment.*` | Tell the patient the appointment was auto-cancelled | Topology ready |
| `appointment.auto_cancelled_late` | `appointment.auto_cancelled_late` | appointment-service | queue-resource-service | `clinilink.events` | `queue-resource-service.appointment-events` | `appointment.*` | Remove/close the queue entry | Topology ready |
| `appointment.auto_cancelled_late` | `appointment.auto_cancelled_late` | appointment-service | doctor-availability-service | `clinilink.events` | `doctor-availability-service.appointment-events` | `appointment.*` | Free the slot | Topology ready |
| `appointment.cancelled_doctor_absent` | `appointment.cancelled_doctor_absent` | appointment-service | notification-service | `clinilink.events` | `notification-service.appointment-events` | `appointment.*` | Tell the patient the doctor is absent | Topology ready |
| `appointment.cancelled_doctor_absent` | `appointment.cancelled_doctor_absent` | appointment-service | queue-resource-service | `clinilink.events` | `queue-resource-service.appointment-events` | `appointment.*` | Remove the queue entry | Topology ready |
| `appointment.cancelled_doctor_absent` | `appointment.cancelled_doctor_absent` | appointment-service | doctor-availability-service | `clinilink.events` | `doctor-availability-service.appointment-events` | `appointment.*` | Free the slot (the doctor is absent, so it stays unbookable through the absence) | Topology ready |
| `appointment.no_show` | `appointment.no_show` | appointment-service | queue-resource-service | `clinilink.events` | `queue-resource-service.appointment-events` | `appointment.*` | Remove the queue entry | Topology ready |
| `appointment.no_show` | `appointment.no_show` | appointment-service | notification-service | `clinilink.events` | `notification-service.appointment-events` | `appointment.*` | **No documented business use.** Delivered by the wildcard; acknowledge and ignore. | Bound, justification missing |
| `appointment.no_show` | `appointment.no_show` | appointment-service | doctor-availability-service | `clinilink.events` | `doctor-availability-service.appointment-events` | `appointment.*` | **No use.** Delivered by the wildcard; acknowledge and ignore. | Bound, no use |
| `appointment.expired` | `appointment.expired` | appointment-service | queue-resource-service | `clinilink.events` | `queue-resource-service.appointment-events` | `appointment.*` | Remove the queue entry | Topology ready |
| `appointment.expired` | `appointment.expired` | appointment-service | notification-service | `clinilink.events` | `notification-service.appointment-events` | `appointment.*` | **No documented business use.** Delivered by the wildcard; acknowledge and ignore. | Bound, justification missing |
| `appointment.expired` | `appointment.expired` | appointment-service | doctor-availability-service | `clinilink.events` | `doctor-availability-service.appointment-events` | `appointment.*` | **No use.** Delivered by the wildcard; acknowledge and ignore. | Bound, no use |
| `doctor.absence_recorded` | `doctor.absence_recorded` | doctor-availability-service | appointment-service | `clinilink.events` | `appointment-service.doctor-absence` | `doctor.absence_recorded` | Cancel the affected appointments | Topology ready |
| `doctor.absence_recorded` | `doctor.absence_recorded` | doctor-availability-service | notification-service | `clinilink.events` | `notification-service.doctor-absence` | `doctor.absence_recorded` | Inform the affected patients / handle absence alerts | Topology ready |
| `doctor.rated` | `doctor.rated` | feedback-service | doctor-availability-service | `clinilink.events` | `doctor-availability-service.doctor-rated` | `doctor.rated` | Update the doctor's average rating and rating count | Topology ready |
| `report.created` | `report.created` | medical-records-service | notification-service | `clinilink.events` | `notification-service.report-events` | `report.created` | Tell the patient a report is available (report section 6.5) | Topology ready |
| `user.registered` | `user.registered` | user-auth-service | — | — | — | — | No consumer requirement defined | Proposed, no topology |

## Queue ownership

| Queue | Owning consumer | Queue type | Delivery limit | Dead-letter route | DLQ | Intended consumer |
|---|---|---|---|---|---|---|
| `appointment-service.doctor-absence` | appointment-service | quorum | 3 | `clinilink.dlx` → `appointment-service.doctor-absence` | `appointment-service.doctor-absence.dlq` | Yes |
| `notification-service.appointment-events` | notification-service | quorum | 3 | `clinilink.dlx` → `notification-service.appointment-events` | `notification-service.appointment-events.dlq` | Yes |
| `notification-service.doctor-absence` | notification-service | quorum | 3 | `clinilink.dlx` → `notification-service.doctor-absence` | `notification-service.doctor-absence.dlq` | Yes |
| `queue-resource-service.appointment-events` | queue-resource-service | quorum | 3 | `clinilink.dlx` → `queue-resource-service.appointment-events` | `queue-resource-service.appointment-events.dlq` | Yes (implemented) |
| `medical-records-service.appointment-completed` | medical-records-service | quorum | 3 | `clinilink.dlx` → `medical-records-service.appointment-completed` | `medical-records-service.appointment-completed.dlq` | Yes |
| `doctor-availability-service.appointment-events` | doctor-availability-service | quorum | 3 | `clinilink.dlx` → `doctor-availability-service.appointment-events` | `doctor-availability-service.appointment-events.dlq` | Yes |
| `notification-service.report-events` | notification-service | quorum | 3 | `clinilink.dlx` → `notification-service.report-events` | `notification-service.report-events.dlq` | Yes |
| `doctor-availability-service.doctor-rated` | doctor-availability-service | quorum | 3 | `clinilink.dlx` → `doctor-availability-service.doctor-rated` | `doctor-availability-service.doctor-rated.dlq` | Yes |
| `*.dlq` (eight queues) | None by design | quorum | — | — | — | No; inspected/replayed manually |

## Subscriptions reviewed and found unnecessary or unsupported

These findings do **not** change the existing topology; they are recorded so implementation decisions are explicit.

1. **notification-service receives `appointment.checked_in`, `appointment.completed`, `appointment.no_show` and `appointment.expired`.** Its README lists booking confirmations, reminders and absence/change alerts, not these notices. The wildcard `appointment.*` binding is broader than the documented use. Options after the consumer is implemented:
   - Keep the wildcard and have notification-service acknowledge/ignore events it has no template for. This preserves the existing topology and allows future templates without a topology change.
   - Narrow the binding to the notification-relevant routing keys. This requires a `definitions.json` change and a consumer restart.
   The current recommendation is to keep the wildcard for now and log ignored event types; revisit once the notification templates exist.
2. **queue-resource-service receives all appointment events.** This is justified: it needs bookings/reschedules to prepare/update the projection, check-in to activate entries, completion to close them, and cancellations to remove them. No over-subscription identified.
3. **`appointment.completed` is consumed by medical-records-service and doctor-availability-service, as report section 6.5 specifies.** Their own READMEs still say they consume nothing and should be updated when those services are built. feedback-service keeps its synchronous check against appointment-service before accepting a rating.
4. **No subscription for `user.registered`.** There is no documented consumer. Creating a queue "for the future" would violate the rule against speculative subscriptions.
5. **DLQs have no consumer.** This is intentional: they are terminal stores for inspection and replay. They are not an unintended queue.
6. **No service subscribes to its own event.** A publisher must not rely on consuming its own message to update its own state; it updates its database in the same transaction (plus outbox).
7. **doctor-availability-service receives all appointment events** (`appointment.*`, queue renamed from `doctor-availability-service.appointment-completed`). It keeps its own copy of the booked slots, so `GET /doctors/{id}/slots` can list free slots without calling appointment-service. The copy may lag by a moment; double booking is still prevented by appointment-service, which checks the slot synchronously and holds a unique constraint on (doctor, date, start). See [architecture section 7](../../docs/messaging/architecture.md#7-synchronous-rest-versus-asynchronous-events).

## Consistency checks

The following are verified by `shared/events/validate.py`:

- Every queue referenced by a binding exists.
- Every queue with `x-dead-letter-exchange` has a matching DLX binding and a `.dlq` queue.
- Every exchange and queue is durable and non-auto-delete.
- All application bindings originate from `clinilink.events`.
- All dead-letter bindings originate from `clinilink.dlx`.
- No duplicate bindings.
- Every approved subscription in this document has a queue and a binding in `definitions.json`, except `user.registered`, which is explicitly proposed without topology.
