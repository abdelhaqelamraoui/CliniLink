# Messaging Documentation

Architecture and contracts for asynchronous communication between Clinilink services.

| Document | What it covers |
|---|---|
| [Current architecture analysis](current-architecture-analysis.md) | What exists today, each service's responsibility, evidence, inconsistencies and gaps. Start here. |
| [Architecture](architecture.md) | How RabbitMQ and REST fit together; publisher/subscriber responsibilities; exchanges, queues, bindings and routing keys. |
| [Event flows](event-flow.md) | Concrete business sequences: booking, reschedule, cancellation, check-in, completion, doctor absence, auto-cancel, rating and registration. |
| [RabbitMQ topology](rabbitmq-topology.md) | Exact exchanges, queues, bindings, routing keys, DLQs and validation. |
| [Reliability](reliability.md) | Persistent messages, publisher confirms, manual ack, at-least-once delivery, idempotency, retries, DLQs, outbox, quorum queues. |
| [Security](security.md) | Credentials, least privilege, TLS, management UI, PII and deployment hardening. |
| [Conventions](conventions.md) | Naming, envelope, versioning, error handling, correlation IDs and review checklist. |

## Contracts

- [Event catalog](../../shared/events/event-catalog.md)
- [Event subscriptions](../../shared/events/event-subscriptions.md)
- [JSON Schemas](../../shared/events/schemas/)
- [Validation script](../../shared/events/validate.py)

## Scope

This defines the event architecture, contracts and topology; services implement them. The envelope is the one of report section 6.5. queue-resource-service already consumes appointment events with this contract; appointment-service (in progress) and the other services do not publish or consume yet. See the [current architecture analysis](current-architecture-analysis.md) for the evidence and open questions.
