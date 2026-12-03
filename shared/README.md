# Shared

Code and contracts shared between services. Keep it small: contracts and common documentation, not a shared domain-model library.

- [Event contracts](events/README.md): catalog, subscriptions and JSON Schemas for every approved event.
- Event envelope: [`events/schemas/common/event-envelope.schema.json`](events/schemas/common/event-envelope.schema.json).
- Messaging documentation: [`../docs/messaging/`](../docs/messaging/).

The shared directory does **not** contain service-internal models, database entities or business logic. Each service implements its own models and uses the JSON contracts as the wire format.
