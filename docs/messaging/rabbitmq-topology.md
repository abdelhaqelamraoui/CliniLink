# RabbitMQ Topology

The topology is declared in [`../../message-broker/definitions.json`](../../message-broker/definitions.json) and loaded when the broker starts. Services only connect, publish and consume; they do not declare exchanges or queues.

## 1. Review outcome

The definitions were reviewed against the event catalog and report section 6.5. The five original queues covered most subscriptions; **three queues were added** for subscriptions the report specifies:

- appointment-service consumes `doctor.absence_recorded`;
- notification-service consumes `appointment.*`, `doctor.absence_recorded` and `report.created` (**added**: `notification-service.report-events`);
- queue-resource-service consumes `appointment.*` (consumer implemented);
- doctor-availability-service consumes `doctor.rated` and `appointment.*` (**added**: `doctor-availability-service.appointment-events`; it keeps the booked slots for the free-slot list and records completed visits);
- medical-records-service consumes `appointment.completed` (**added**: `medical-records-service.appointment-completed`);
- every queue has a matching `.dlq` and a dead-letter binding.

`user.registered` is proposed and has no consumer, so it deliberately has no queue or binding: a queue nobody consumes is idle infrastructure that implies a subscription that does not exist.

## 2. Virtual host and users

| Item | Value | Notes |
|---|---|---|
| Virtual host | `clinilink` | All exchanges, queues and bindings live here. |
| User | `clinilink` | `administrator` tag, password hash in definitions, password in compose. **Development only.** |

See [`security.md`](security.md) for the least-privilege recommendation. No per-service users were added in this phase because most services have no messaging code yet and the task requires checking operational requirements before introducing a complicated permission model.

## 3. Exchanges

| Exchange | Type | Durable | Auto-delete | Internal | Purpose |
|---|---|---|---|---|---|
| `clinilink.events` | topic | yes | no | no | All domain events. The routing key is the event name (`appointment.booked`). |
| `clinilink.dlx` | direct | yes | no | no | Dead-letter routing. Routing key is the original queue name. |

The topic exchange is the correct choice because subscribers bind patterns such as `appointment.*`. The direct DLX is correct because each failed queue maps to exactly one DLQ by queue name; no pattern matching is needed.

## 4. Queues

All application queues are quorum queues, durable, non-auto-delete, with a delivery limit of 3 and a dead-letter route.

| Queue | Consumer | Queue type | `x-delivery-limit` | Dead-letter exchange | Dead-letter routing key |
|---|---|---|---|---|---|
| `appointment-service.doctor-absence` | appointment-service | quorum | 3 | `clinilink.dlx` | `appointment-service.doctor-absence` |
| `notification-service.appointment-events` | notification-service | quorum | 3 | `clinilink.dlx` | `notification-service.appointment-events` |
| `notification-service.doctor-absence` | notification-service | quorum | 3 | `clinilink.dlx` | `notification-service.doctor-absence` |
| `queue-resource-service.appointment-events` | queue-resource-service | quorum | 3 | `clinilink.dlx` | `queue-resource-service.appointment-events` |
| `doctor-availability-service.doctor-rated` | doctor-availability-service | quorum | 3 | `clinilink.dlx` | `doctor-availability-service.doctor-rated` |
| `medical-records-service.appointment-completed` | medical-records-service | quorum | 3 | `clinilink.dlx` | `medical-records-service.appointment-completed` |
| `doctor-availability-service.appointment-events` | doctor-availability-service | quorum | 3 | `clinilink.dlx` | `doctor-availability-service.appointment-events` |
| `notification-service.report-events` | notification-service | quorum | 3 | `clinilink.dlx` | `notification-service.report-events` |

### Dead-letter queues

| DLQ | Source queue | Consumer | Purpose |
|---|---|---|---|
| `appointment-service.doctor-absence.dlq` | `appointment-service.doctor-absence` | none | Inspect/replay failed absence events. |
| `notification-service.appointment-events.dlq` | `notification-service.appointment-events` | none | Inspect/replay failed appointment notifications. |
| `notification-service.doctor-absence.dlq` | `notification-service.doctor-absence` | none | Inspect/replay failed absence notifications. |
| `queue-resource-service.appointment-events.dlq` | `queue-resource-service.appointment-events` | none | Inspect/replay failed queue projections. |
| `doctor-availability-service.doctor-rated.dlq` | `doctor-availability-service.doctor-rated` | none | Inspect/replay failed rating updates. |
| `medical-records-service.appointment-completed.dlq` | `medical-records-service.appointment-completed` | none | Inspect/replay failed report-eligibility updates. |
| `doctor-availability-service.appointment-events.dlq` | `doctor-availability-service.appointment-events` | none | Inspect/replay failed booked-slot and completed-visit updates. |
| `notification-service.report-events.dlq` | `notification-service.report-events` | none | Inspect/replay failed report notifications. |

DLQs are quorum queues with no dead-letter route of their own. They are terminal: a message stays there until an operator inspects or replays it. They have no consumer by design.

## 5. Bindings

### Application bindings

| Source | Routing key | Destination | Destination type |
|---|---|---|---|
| `clinilink.events` | `doctor.absence_recorded` | `appointment-service.doctor-absence` | queue |
| `clinilink.events` | `appointment.*` | `notification-service.appointment-events` | queue |
| `clinilink.events` | `doctor.absence_recorded` | `notification-service.doctor-absence` | queue |
| `clinilink.events` | `appointment.*` | `queue-resource-service.appointment-events` | queue |
| `clinilink.events` | `doctor.rated` | `doctor-availability-service.doctor-rated` | queue |
| `clinilink.events` | `appointment.completed` | `medical-records-service.appointment-completed` | queue |
| `clinilink.events` | `appointment.*` | `doctor-availability-service.appointment-events` | queue |
| `clinilink.events` | `report.created` | `notification-service.report-events` | queue |

### Dead-letter bindings

| Source | Routing key | Destination | Destination type |
|---|---|---|---|
| `clinilink.dlx` | `appointment-service.doctor-absence` | `appointment-service.doctor-absence.dlq` | queue |
| `clinilink.dlx` | `notification-service.appointment-events` | `notification-service.appointment-events.dlq` | queue |
| `clinilink.dlx` | `notification-service.doctor-absence` | `notification-service.doctor-absence.dlq` | queue |
| `clinilink.dlx` | `queue-resource-service.appointment-events` | `queue-resource-service.appointment-events.dlq` | queue |
| `clinilink.dlx` | `doctor-availability-service.doctor-rated` | `doctor-availability-service.doctor-rated.dlq` | queue |
| `clinilink.dlx` | `medical-records-service.appointment-completed` | `medical-records-service.appointment-completed.dlq` | queue |
| `clinilink.dlx` | `doctor-availability-service.appointment-events` | `doctor-availability-service.appointment-events.dlq` | queue |
| `clinilink.dlx` | `notification-service.report-events` | `notification-service.report-events.dlq` | queue |

## 6. Routing key matrix

| Published routing key | Matched queues |
|---|---|
| `appointment.booked` | `notification-service.appointment-events`, `queue-resource-service.appointment-events`, `doctor-availability-service.appointment-events` |
| `appointment.rescheduled` | `notification-service.appointment-events`, `queue-resource-service.appointment-events`, `doctor-availability-service.appointment-events` |
| `appointment.cancelled` | `notification-service.appointment-events`, `queue-resource-service.appointment-events`, `doctor-availability-service.appointment-events` |
| `appointment.checked_in` | `notification-service.appointment-events`, `queue-resource-service.appointment-events`, `doctor-availability-service.appointment-events` |
| `appointment.completed` | `notification-service.appointment-events`, `queue-resource-service.appointment-events`, `medical-records-service.appointment-completed`, `doctor-availability-service.appointment-events` |
| `appointment.auto_cancelled_late` | `notification-service.appointment-events`, `queue-resource-service.appointment-events`, `doctor-availability-service.appointment-events` |
| `appointment.cancelled_doctor_absent` | `notification-service.appointment-events`, `queue-resource-service.appointment-events`, `doctor-availability-service.appointment-events` |
| `appointment.no_show` | `notification-service.appointment-events`, `queue-resource-service.appointment-events`, `doctor-availability-service.appointment-events` |
| `appointment.expired` | `notification-service.appointment-events`, `queue-resource-service.appointment-events`, `doctor-availability-service.appointment-events` |
| `doctor.absence_recorded` | `appointment-service.doctor-absence`, `notification-service.doctor-absence` |
| `doctor.rated` | `doctor-availability-service.doctor-rated` |
| `report.created` | `notification-service.report-events` |
| `user.registered` | none (proposed, no binding) |

`appointment.*` matches exactly one word after `appointment.`. All nine appointment events have that shape. A future event such as `appointment.foo.bar` would **not** match and would need an additional binding, which is a deliberate constraint.

## 7. Naming conventions used by the topology

| Object | Pattern | Examples |
|---|---|---|
| Event/routing key | `<domain>.<action>` | `appointment.booked`, `doctor.absence_recorded` |
| Consumer queue | `<consuming-service>.<event-family>` | `notification-service.appointment-events` |
| Dead-letter queue | `<queue>.dlq` | `notification-service.appointment-events.dlq` |
| Dead-letter routing key | the original queue name | `notification-service.appointment-events` |
| Exchange | `<platform>.<purpose>` | `clinilink.events`, `clinilink.dlx` |

## 8. Why the wildcard binding is acceptable

`notification-service.appointment-events` and `queue-resource-service.appointment-events` bind `appointment.*` instead of nine separate keys. This is intentional:

- every appointment event has the same `appointment.<action>` shape;
- both consumers need most of the family;
- adding a future appointment event automatically reaches them without a topology change;
- a consumer that does not use an event can acknowledge and ignore it.

The trade-off is over-delivery. The notification README does not document a use for `appointment.checked_in` or `appointment.completed`; those messages still arrive. This is recorded in [`../../shared/events/event-subscriptions.md`](../../shared/events/event-subscriptions.md) as a subscription to revisit when notification templates are implemented. The current recommendation is to keep the topology stable and filter in the consumer.

## 9. Quorum queues and deployment

All queues use `x-queue-type: quorum`. Quorum queues are replicated via Raft and survive node failure **only when the cluster has multiple nodes**. The current `message-broker/compose.yaml` runs a single RabbitMQ node, so:

- quorum queues work in development but provide no high availability;
- `x-delivery-limit` is supported (a quorum-queue feature);
- a production deployment should run at least three RabbitMQ nodes, or the team must explicitly accept single-node risk.

Quorum queues also have operational costs: more disk, more CPU, and a Raft leader per queue. For the current eight low-volume queues this is acceptable. If the deployment stays single-node permanently, classic durable queues would use fewer resources, but that would be a deliberate change and is not recommended while the platform is expected to grow.

## 10. Applying topology changes

The broker image copies `definitions.json` at build time. The definitions are imported at startup with `definitions.skip_if_unchanged = true`.

To apply a change:

```bash
# from the repository root
docker compose -f message-broker/compose.yaml up -d --build
```

If the broker already has a data volume, the import may be skipped or may conflict with existing objects. For local development, recreate the volume:

```bash
docker compose -f message-broker/compose.yaml down -v
docker compose -f message-broker/compose.yaml up -d --build
```

In production, apply definitions through the management UI/API or a controlled rollout, not by deleting data.

## 11. Topology validation

`shared/events/validate.py` checks the definitions file mechanically:

- JSON parses;
- every binding source/destination exists;
- every queue with a dead-letter route has a matching DLX binding and `.dlq` queue;
- all exchanges/queues are durable and not auto-delete;
- no duplicate bindings;
- every application binding comes from `clinilink.events` and every dead-letter binding from `clinilink.dlx`.

Run it from the repository root:

```bash
python3 shared/events/validate.py
```
