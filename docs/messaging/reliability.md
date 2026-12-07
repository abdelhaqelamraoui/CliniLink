# Reliability

This document separates what the current topology guarantees from what the services must implement. The topology is in place. On the consumer side, queue-resource-service implements every guarantee below (`app/consumer.py`, on its branch and in `develop`) and is the reference for the other consumers. No publisher exists yet.

## 1. Current state

| Concern | Current state | Assessment |
|---|---|---|
| Durable exchanges | `clinilink.events` and `clinilink.dlx` are durable | Good |
| Durable queues | All eight application queues and eight DLQs are quorum, durable, non-auto-delete | Good |
| Persistent messages | Documented in `message-broker/README.md` as `delivery_mode=2`; no publisher exists | Must be implemented |
| Publisher confirms | Documented as "should"; no publisher exists | Must be implemented |
| Mandatory publish / returns | Not configured in code | Must be implemented |
| Manual acknowledgements | queue-resource-service acks only after its database commit | Implemented there; required for every consumer |
| At-least-once delivery | Inherent in RabbitMQ with manual ack | Implemented by queue-resource-service |
| Idempotent consumers | queue-resource-service stores `event_id` in `processed_events` in the same transaction as the change | Implemented there; required for every consumer |
| Retry | `x-delivery-limit=3`. The broker requeues immediately; queue-resource-service waits min(2^attempt, 10) s before nacking | Backoff only where the consumer implements it |
| Dead-letter queues | Eight DLQs, one per queue, with correct bindings | Good, but no tooling/alerting |
| Transactional outbox | Not implemented | Main consistency gap |
| Quorum replication | Single node in compose | No HA in development |
| Ordering | Not promised by RabbitMQ; handled with `aggregate_version` (§7) | Implemented by queue-resource-service |
| Monitoring | queue-resource-service exposes `/metrics` (events per outcome, event lag) and reports `DEGRADED` when the broker is down; no queue-depth alerts | Alerts must be added |

## 2. Delivery guarantee

The design targets **at-least-once delivery**:

- The publisher writes the event to an outbox in the same database transaction as the business change.
- A relay publishes it and waits for a broker confirm.
- If the confirm is lost, the relay retries; the event may be published twice.
- Consumers may therefore receive duplicates, out of order, or after a restart.

There is no exactly-once delivery. Consumers must make side effects idempotent.

### Idempotency

Every event has a UUID `event_id`. A consumer should:

1. Begin a local transaction.
2. Insert `event_id` into a processed-events/inbox table with a unique constraint.
3. If the insert conflicts, the event was already processed: commit/ack and stop.
4. Otherwise apply the side effect and commit.
5. Acknowledge the message after the commit.

The inbox row and the side effect must commit together. A separate "mark as processed" after the side effect creates a window where a crash duplicates the effect.

For projections, a natural key can also provide idempotency (for example, one queue entry per `appointment_id`, or one rating per `appointment_id`). Use both when possible: `event_id` for the transport, natural keys for the business invariant.

## 3. Publisher reliability

### 3.1 Transactional outbox

Recommended publisher sequence:

```text
BEGIN
  apply business change (appointment row, absence row, rating row, ...)
  INSERT INTO outbox(event_id, event_type, payload, occurred_at, correlation_id, status)
COMMIT
-- separate relay process/thread
SELECT ... FROM outbox WHERE status = 'PENDING' ORDER BY id
publish persistent message to clinilink.events
wait for publisher confirm
UPDATE outbox SET status = 'SENT'
```

Why: a database commit and an AMQP publish cannot be made atomic. Publishing inside the transaction can produce an event for a rolled-back change; publishing after the commit can lose the event if the process crashes. The outbox closes both gaps.

The outbox table belongs to each publishing service. It is not shared.

### 3.2 Publisher confirms

- Enable confirms on the channel (`confirm.select`).
- Publish with a unique `message_id` (the `event_id`).
- Wait for `basic.ack` before marking the outbox row sent.
- On `basic.nack` or a timeout, retry with backoff.
- Keep the outbox row until a confirm is received; do not delete it on publish.

### 3.3 Mandatory publish and returns

Publish with `mandatory=true`. If no queue matches the routing key, the broker returns the message. Treat a return as an operational error:

- the event type may be misspelled;
- the topology may be missing a binding;
- a subscriber may have been removed.

A returned message must not be marked as sent. Alert on returns.

### 3.4 Message properties

| Property | Value | Reason |
|---|---|---|
| `content_type` | `application/json` | Contract |
| `delivery_mode` | `2` | Persistent; survives broker restart when the queue is durable |
| `message_id` | `event_id` | Idempotency and tracing |
| `correlation_id` | `correlation_id` | End-to-end trace |
| `type` | `event_type` | Human/tooling readability |
| `timestamp` | event occurrence time | Optional; `occurred_at` is authoritative |

## 4. Consumer reliability

### 4.1 Manual acknowledgement

- Disable auto-ack.
- Acknowledge (`basic_ack`) only after the local database transaction commits.
- If the process crashes before the ack, the broker redelivers; idempotency handles the duplicate.
- Do not acknowledge before the side effect; a crash would lose the event.

### 4.2 Prefetch

Set a bounded `basic.qos` prefetch (for example 10–50 per consumer instance). Unbounded prefetch hides overload and increases memory use.

### 4.3 Retry and `x-delivery-limit`

The current queues have `x-delivery-limit: 3`. The intended behavior:

1. A consumer hits a transient failure (database unavailable, downstream timeout).
2. It nacks with `requeue=true`.
3. The broker increments the delivery count and requeues the message.
4. After the third failed delivery, the broker dead-letters it to `clinilink.dlx` with the queue's routing key.
5. The DLX routes it to the queue's `.dlq`.

Limitations:

- **No broker-side backoff.** RabbitMQ requeues immediately; without a delay in the consumer, a failing message is retried three times in milliseconds. queue-resource-service waits min(2^attempt, 10) seconds (from `x-delivery-count`) before nacking. That delay holds one prefetch slot, which is acceptable at this volume.
- **`requeue=false` bypasses the delivery count.** If a consumer rejects with `requeue=false`, the message is dead-lettered immediately (subject to the queue's dead-letter configuration), not after three attempts.
- **Poison messages still consume three attempts.** A deterministic schema error will fail three times before reaching the DLQ. Validate before side effects and reject permanent errors deliberately.
- **Redelivery can reorder.** A requeued message may be processed after newer messages.

Recommended evolution (not implemented): instead of waiting in the consumer, a delayed retry queue per consumer, or a retry exchange with per-attempt TTL, and a clear policy for which errors are retryable. Do not add this without defining the delay, attempt count and DLQ behavior.

### 4.4 Error policy

| Error type | Action |
|---|---|
| Transient infrastructure error (DB down, network timeout) | Nack with `requeue=true`; let the delivery limit apply. |
| Permanent validation error (unknown `event_type`, schema mismatch, missing required field) | Do not retry forever. Log, publish to the DLQ (or reject with `requeue=false` if that is the agreed policy), and alert. |
| Business rule conflict that may resolve (for example, referenced entity not yet projected) | Short retry with backoff, then DLQ. |
| Duplicate `event_id` | Ack immediately; no side effect. |
| Unknown event version | If the envelope is understandable, ack and log; do not crash the consumer. If the payload cannot be safely interpreted, DLQ. |

## 5. Dead-letter handling

Current DLQs are terminal stores. Recommended operational process:

1. Alert when any `.dlq` has messages (threshold > 0 for critical queues).
2. Inspect the message headers and payload in the management UI or via `rabbitmqadmin`.
3. Classify: transient (replay after fixing), permanent (discard with an audit note), or a contract bug (fix schema/consumer, then replay).
4. Replay by publishing the original message back to `clinilink.events` with its original routing key, or by moving it to the source queue through the management UI. Replays are subject to the same idempotency rules.
5. Record the outcome; do not silently purge DLQs.

Do not add automatic DLQ replay without an idempotency guarantee and a poison-message limit; a broken replay loop can amplify failures.

## 6. Quorum queues

All queues are quorum queues. Properties:

- Raft replication across cluster nodes.
- Durable by design; messages are written to disk.
- `x-delivery-limit` is a quorum-queue feature.
- A single-node deployment has no replication; the quorum is a quorum of one.
- Quorum queues use more disk and CPU than classic queues and have a leader per queue.

Recommendation: run at least three RabbitMQ nodes in production, with a load balancer or service discovery in front of AMQP. Keep the single-node compose setup for local development only.

## 7. Ordering

RabbitMQ does not guarantee global ordering across queues, and redelivery can reorder messages. The design must not depend on:

- `appointment.booked` arriving before `appointment.checked_in` for the same appointment (in practice it should, but a retry can change it);
- two appointment events being processed in publication order after a failure;
- events from different appointments being ordered.

Every event carries `aggregate_id` and `aggregate_version` (report section 6.5): the version of the entity after the change, 1 when created and +1 per change. A consumer:

1. stores the last applied version per `aggregate_id`, in the same transaction as its change;
2. ignores (acks without effect) an event whose `aggregate_version` is not higher than the stored one.

So a late `appointment.booked` (version 1) arriving after `appointment.cancelled` (version 2) cannot put a cancelled patient back in a queue. Comparing `occurred_at` is not enough: two changes can share a timestamp, and publishers' clocks drift. queue-resource-service implements this with its `appointment_versions` table and a row lock per appointment.

## 8. Schema validation and versioning

- Validate the envelope and `payload` against the JSON Schema before applying side effects.
- Reject unknown required fields? No: JSON Schema's `additionalProperties: false` means unknown fields are a contract violation for the current version. For forward compatibility, a consumer should be prepared to receive a newer `event_version`; do not assume version 1 forever.
- Compatible changes (new optional fields) keep `event_version`.
- Breaking changes increment `event_version`; retain the old schema and support both versions during a migration window.
- A schema validation failure is a permanent error; do not requeue it indefinitely.

## 9. Monitoring and operations

Minimum dashboard/alert set:

- Queue depth and age of the oldest message per queue.
- Publish rate, confirm rate, nack/return rate.
- Consumer count per queue; alert if a queue has zero consumers while messages are arriving.
- Redelivery rate and delivery-limit hits.
- DLQ depth; alert on any message in a critical DLQ.
- Broker disk free, memory, file descriptors, network partitions.
- Outbox backlog per publisher (pending rows and age).
- Consumer processing latency and error rate.

Use the RabbitMQ management API or Prometheus plugin; do not expose the management UI publicly. See [`security.md`](security.md).

## 10. Recommended implementation order

1. Add the transactional outbox table and relay to each publisher, starting with appointment-service.
2. Implement one publisher end-to-end (appointment.booked) with confirms, mandatory publish and schema validation.
3. Implement one consumer end-to-end (notification-service) with manual ack, inbox idempotency, prefetch and DLQ handling.
4. Add the `doctor.absence_recorded` → appointment-service chain, including correlation propagation and per-appointment cancellation idempotency.
5. Add `doctor.rated` → doctor-availability-service.
6. Add queue-resource-service projection and WebSocket updates.
7. Add `user.registered` only after a consumer is agreed.
8. Add delayed retry only after the basic DLQ path is observed in operation.
9. Add monitoring/alerting and a DLQ runbook.

## 11. What not to do

- Do not publish inside a database transaction without an outbox.
- Do not use auto-ack for business events.
- Do not acknowledge before the side effect commits.
- Do not retry permanent validation errors forever.
- Do not replay DLQ messages without idempotency.
- Do not assume exactly-once or global ordering.
- Do not make a consumer depend on another consumer having processed an event first.
- Do not add a retry queue without a defined delay, attempt count and terminal DLQ.
