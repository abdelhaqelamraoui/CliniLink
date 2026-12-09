# CliniLink

Microservices platform for clinic appointments, doctor availability, waiting queues, medical
reports, ratings and notifications.

## Layout

Every top-level folder is one microservice (plus the shared message broker and Mailpit, the
frontend, `shared/` and `docs/`), and keeps its own Docker files: `Dockerfile`,
`.dockerignore`, `compose.yaml` (its containers, including its database) and `.env.example`
(copy to `.env`, untracked). Running `docker compose up` inside one folder starts that component
with what it needs (each service's `compose.yaml` includes the message broker, and
notification-service and Keycloak include Mailpit).

There is **one RabbitMQ and one Mailpit** for the whole platform. Every `compose.yaml` uses the
project name `clinilink`, so a service started from its own folder joins the containers, network
and volumes already running instead of creating its own broker or inbox. In turn,
`docker compose down` in a service folder also stops the broker (and Mailpit, for
notification-service and user-auth-service); `down -v` also deletes their data.

| Folder | Contents |
|---|---|
| [`message-broker/`](message-broker) | The one RabbitMQ, with the CliniLink topology (`definitions.json`) |
| `*-service/`, [`api-gateway/`](api-gateway) | Each microservice and its database |
| [`user-auth-service/keycloak/`](user-auth-service/keycloak) | Keycloak (realm `clinilink`), part of user-auth-service |
| [`mailpit/`](mailpit) | The one fake SMTP server and inbox: notification-service and Keycloak send through it |
| [`frontend/`](frontend) | Web client |
| [`shared/`](shared) | Event contracts, role policy, dev accounts |
| [`docs/`](docs) | Documentation, including the [messaging architecture](docs/messaging/README.md) |

## Whole platform

[`compose.yaml`](compose.yaml) at the root only includes every folder's `compose.yaml`.
[`run.sh`](run.sh) runs it all in one command: it creates each missing `.env` from its
`.env.example`, builds the images, applies the user-auth migrations, starts everything and waits
until every health check passes.

```bash
./run.sh            # build and start the whole platform
./run.sh status     # containers and their health
./run.sh logs api-gateway
./run.sh down       # stop and remove containers (data volumes are kept)
```

`./run.sh help` lists every command. By hand, the same thing is
`docker compose --profile app up -d --build` (the `app` profile adds user-auth-service itself).

Services without code yet (appointment, doctor-availability, feedback, medical-records)
are in the `planned` profile and are not built by a plain `up`.

## Host ports (127.0.0.1)

Every published port is unique across all services and profiles, so any combination can run at
once. `./run.sh ports` checks this, and that none is already taken on your machine; `./run.sh`
runs the same check before starting anything.

| Port | What |
|---|---|
| 3000, 3001 | frontend, frontend-dev (profile `dev`) |
| 5433 / 5434 / 5435 | user-auth / queue-resource / notification databases |
| 5436–5439 | doctor-availability / appointment / feedback / medical-records databases (planned) |
| 5672, 15672 | RabbitMQ AMQP, management UI |
| 8000 | user-auth-service |
| 8002, 8003, 8005, 8006 | doctor-availability, appointment, feedback, medical-records (planned) |
| 8004 | queue-resource-service |
| 8007 | notification-service |
| 8025, 1025 | Mailpit inbox, SMTP |
| 8080, 9000 | Keycloak, its management port |
| 8081, 9001 | keycloak-prodlike (profile `prodlike`) |
| 8090 | api-gateway |
| 9094 | queue-resource Prometheus (profile `monitoring`) |

5432 is left free on purpose: it is the default port of a PostgreSQL installed on the machine.

## Not here yet

- Kubernetes manifests, one per service, plus the nightly database backup job
