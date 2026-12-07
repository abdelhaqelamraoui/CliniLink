# Security

This document reviews the current RabbitMQ security configuration and the event contracts. It records risks and recommendations; it does not change the running configuration automatically.

## 1. Current configuration

| Item | Current value | Risk |
|---|---|---|
| RabbitMQ user | `clinilink` | Shared by every component; a compromise affects the whole broker. |
| Tag | `administrator` | The application user can manage users, policies, queues and the broker. |
| Permissions | configure `.*`, write `.*`, read `.*` on vhost `clinilink` | Full control of every exchange, queue and routing key. |
| Password | `clinilink` in the services' `compose.yaml` and `.env.example` files; SHA-256 hash in `definitions.json` | Dev-only credential committed to source. |
| AMQP listener | `5672` plain TCP | No encryption or server authentication. |
| Management UI | `15672` published by compose | Exposed on the host; must not be public. |
| `loopback_users` | `none` | Allows non-loopback connections (needed in Docker); not a production hardening setting. |
| TLS | Not configured | Credentials and event payloads travel in clear text. |
| Event payloads | Identifiers and minimal business fields; no names, emails, phones or free text medical data | Good; keep it that way. |

## 2. Risks and why they matter

1. **Single administrator account.** Every service would use the same credentials. One compromised service can publish to any routing key, consume or purge any queue, delete exchanges, change users or read all messages.
2. **Credentials in source.** The compose file contains a working password and the definitions file contains its hash. Source access equals broker access in any environment where those credentials are reused.
3. **No TLS.** A network observer can read event payloads and steal credentials. Even identifier-only events reveal appointment/doctor relationships.
4. **Management UI exposure.** The management API can purge queues, publish messages and change permissions. Publishing port 15672 on all interfaces is a development convenience, not a production posture.
5. **No per-service accountability.** With one user, broker audit logs cannot distinguish appointment-service from notification-service.
6. **Quorum queues are not a security control.** They improve availability, not authorization. A single-node deployment has no replication benefit.

## 3. Least-privilege recommendation

Introduce separate application users **when the services are implemented**, not before. A workable target:

| User | Tags | Configure | Write | Read | Used by |
|---|---|---|---|---|---|
| `appointment-service` | none | `` (none) | `^appointment\.(booked|rescheduled|cancelled|checked_in|completed|auto_cancelled_late|cancelled_doctor_absent)$` | `^appointment-service\.` | appointment-service |
| `doctor-availability-service` | none | none | `^doctor\.absence_recorded$` | `^doctor-availability-service\.` | doctor-availability-service |
| `feedback-service` | none | none | `^doctor\.rated$` | none | feedback-service |
| `notification-service` | none | none | none | `^(notification-service\.)` | notification-service |
| `queue-resource-service` | none | none | none | `^(queue-resource-service\.)` | queue-resource-service |
| `user-auth-service` | none | none | `^user\.registered$` | none | user-auth-service (only if the event is approved) |
| `clinilink-admin` | administrator | `.*` | `.*` | `.*` | Human operators only, not services |
| `clinilink-monitor` | monitoring | none | none | management API | Monitoring |

Notes and caveats:

- RabbitMQ permission regexes are matched against resource names and routing keys depending on the operation. The exact `read`/`write` semantics for bindings and consumption must be verified against the deployed RabbitMQ version before relying on them. Do not assume a regex that looks right in the management UI covers every operation.
- A consumer needs `read` on its queue. A publisher needs `write` on the exchange and permission to use its routing key. Creating bindings is an administrative operation; services should not declare topology.
- If the permission model becomes too restrictive for a legitimate operation, grant the smallest additional resource, not `.*`.
- Keep the admin user for humans and automation that genuinely needs administration. Never configure a service with it.
- Do not introduce per-service users until the service code and its exact queue/routing-key usage exist; otherwise the permissions will be guesswork and will be widened later.

## 4. Credential management

- Remove the plaintext password from the services' compose and env files for any shared or deployed environment. Use environment variables from a secret store or Docker secrets.
- Do not commit production password hashes to `definitions.json`. Generate users and permissions through a deployment secret or an operator step.
- Rotate the dev credentials if the repository is shared outside the team.
- The `definitions.json` hash is a SHA-256 RabbitMQ password hash, not encryption; it is crackable if the password is weak.
- Use different credentials per environment (local, staging, production).

## 5. Transport security

- Enable TLS on a dedicated AMQP listener (typically 5671) with a server certificate from the platform CA.
- Disable or restrict plaintext 5672 in production; at minimum, keep it on a private network.
- Use `amqps://` connection URLs and verify the server certificate.
- Enable TLS for the management UI and restrict it to an administrative network.
- Do not publish 15672 to the public internet. In Kubernetes, use an internal Service/Ingress with authentication and network policy.

## 6. Management UI and API

- Bind the management UI to an internal interface in production.
- Use a separate human admin account, strong password and, where possible, SSO/ LDAP.
- Restrict who can purge queues, delete exchanges or change permissions.
- Audit management actions.
- The frontend and services never need the management API.

## 7. Event payload privacy

The contracts deliberately exclude:

- patient/doctor names;
- email addresses and phone numbers;
- free-text medical data;
- full database entities;
- the rating comment (it can contain sensitive text);
- patient identifiers in `doctor.rated` (doctor-availability only needs the doctor and score).

Rules:

- Events carry opaque identifiers and the minimum business fields.
- If a consumer needs contact data, it obtains it through an authorized API or a controlled local projection, not by adding PII to a broadcast event.
- RabbitMQ messages are not encrypted at rest by default. TLS protects transit; disk encryption and access control protect storage.
- Do not put secrets, tokens or passwords in event payloads or headers.

## 8. Authorization and trust boundaries

- The API Gateway validates Keycloak JWTs and forwards identity to services. Services must still enforce authorization on every call; the gateway is not the only line of defense.
- Events are internal. A consumer must not trust an event as proof of a user's authorization; events carry business facts, not user sessions.
- A publisher must be the legitimate owner of the fact. With per-service credentials and routing-key restrictions, a compromised feedback-service cannot publish `appointment.cancelled`.
- Consumers must validate schemas and treat malformed events as untrusted input.
- Do not expose the broker to the public network. Only services and operators connect.

## 9. Deployment hardening checklist

- [ ] Separate application users with least-privilege permissions.
- [ ] No plaintext credentials in source or compose for shared environments.
- [ ] TLS on AMQP and management.
- [ ] Management UI not publicly exposed.
- [ ] `loopback_users` reviewed for the deployment model.
- [ ] Disk encryption and backup encryption for RabbitMQ data.
- [ ] Network policy restricting 5672/5671/15672 to known clients.
- [ ] Audit logging for management actions.
- [ ] Alerting on permission changes and queue purges.
- [ ] Rotate the committed dev credentials.
- [ ] Review event payloads for PII before adding a field.

## 10. What was changed in this phase

- No broker user or permission was changed.
- No TLS or network setting was changed.
- The event contracts were designed to exclude PII.
- `message-broker/README.md` was updated to document the current single-user setup as development-only and to point to this security review.
