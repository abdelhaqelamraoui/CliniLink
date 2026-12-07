# CliniLink

Microservices platform for clinic appointments, doctor availability, waiting queues, medical
reports, ratings and notifications.

## Layout

Every top-level folder is one microservice (plus the shared message broker, the frontend, `shared/`
and `docs/`), and keeps its own Docker files: `Dockerfile`,
`.dockerignore`, `compose.yaml` (its containers, including its database) and `.env.example`
(copy to `.env`, untracked). Running `docker compose up` inside one folder starts that component
with what it needs (each service's `compose.yaml` includes the message broker).

| Folder | Contents |
|---|---|
| [`message-broker/`](message-broker) | RabbitMQ with the CliniLink topology (`definitions.json`) |
| `*-service/`, [`api-gateway/`](api-gateway) | Each microservice and its database |
| [`user-auth-service/keycloak/`](user-auth-service/keycloak) | Keycloak (realm `clinilink`), part of user-auth-service |
| [`notification-service/mailpit/`](notification-service/mailpit) | Fake SMTP server and inbox, part of notification-service (Keycloak sends through it too) |
| [`frontend/`](frontend) | Web client |
| [`shared/`](shared) | Event contracts, role policy, dev accounts |
| [`docs/`](docs) | Documentation, including the [messaging architecture](docs/messaging/README.md) |

## Whole platform

[`compose.yaml`](compose.yaml) at the root only includes every folder's `compose.yaml`:

```bash
# once: create each folder's .env from its template (dev-only values)
for d in message-broker user-auth-service notification-service; do cp $d/.env.example $d/.env; done
docker compose up -d --build
```

Services without code yet (api-gateway, appointment, doctor-availability, feedback, medical-records)
are in the `planned` profile and are not built by a plain `up`.

## Host ports (127.0.0.1)

| Port | What |
|---|---|
| 3000 | frontend |
| 5432 / 5433 / 5434 | notification / user-auth / queue-resource databases |
| 5436–5439 | doctor-availability / appointment / feedback / medical-records databases (planned) |
| 5672, 15672 | RabbitMQ AMQP, management UI |
| 8000 | user-auth-service |
| 8002, 8003, 8005, 8006 | doctor-availability, appointment, feedback, medical-records (planned) |
| 8004 | queue-resource-service |
| 8007 | notification-service |
| 8025, 1025 | Mailpit inbox, SMTP |
| 8080, 9000 | Keycloak, its management port |
| 8090 | api-gateway (planned) |

## Not here yet

- Kubernetes manifests, one per service, plus the nightly database backup job
