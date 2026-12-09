# Mailpit

The one fake SMTP server and web inbox for local development. Nothing leaves the machine: every
email lands in the inbox.

## Who sends email

- **notification-service:** every email to patients and staff (booking, cancellation, doctor
  absence, medical report, ...). It reacts to events from the other services.
- **Keycloak** (`user-auth-service/keycloak`): account verification and setup emails. The SMTP
  settings are in the realm file (`smtpServer`, host `mailpit`, port 1025).

The other services never send email themselves: they publish an event on RabbitMQ
(`../message-broker`) and notification-service sends it.

## Run

```bash
cp .env.example .env   # optional: only to change the host ports
docker compose up -d
```

`../run.sh` starts it with the whole platform. notification-service and user-auth-service include
this compose file, and every compose file uses the project name `clinilink`, so starting a
service folder on its own reuses the running Mailpit instead of creating a second one.

- Inbox: http://localhost:8025
- SMTP: `mailpit:1025` from containers, `localhost:1025` from the host (no TLS, any login accepted)
