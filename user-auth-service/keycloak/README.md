# Keycloak for CliniLink (realm `clinilink`)

Version: `quay.io/keycloak/keycloak:26.8.2`. Source of truth: `clinilink-realm.json`
(placeholders `${...}` are filled from `user-auth-service/.env` when the realm is imported).
Part of user-auth-service: [`compose.yaml`](compose.yaml) (Keycloak, its PostgreSQL, and Mailpit from
notification-service) is included by [`../compose.yaml`](../compose.yaml) with MS1's `.env`
([template](../.env.example)). Service `keycloak` (start-dev); optional production-style mode: `keycloak-prodlike`.

## Endpoints

Realm base path: `/realms/clinilink`. Replace `8080` if you changed `KEYCLOAK_HTTP_PORT`.

| Purpose | From your Windows host | From another container (docker network) |
|---|---|---|
| Issuer (`iss` claim, ALWAYS this exact string) | `http://localhost:8080/realms/clinilink` | `http://localhost:8080/realms/clinilink` |
| Discovery document | `http://localhost:8080/realms/clinilink/.well-known/openid-configuration` | `http://keycloak:8080/realms/clinilink/.well-known/openid-configuration` |
| Authorization (browser redirect) | `http://localhost:8080/realms/clinilink/protocol/openid-connect/auth` | same `localhost` URL (only browsers use it) |
| Token | `http://localhost:8080/realms/clinilink/protocol/openid-connect/token` | `http://keycloak:8080/realms/clinilink/protocol/openid-connect/token` |
| JWKS (public signing keys) | `http://localhost:8080/realms/clinilink/protocol/openid-connect/certs` | `http://keycloak:8080/realms/clinilink/protocol/openid-connect/certs` |
| Userinfo | `http://localhost:8080/realms/clinilink/protocol/openid-connect/userinfo` | `http://keycloak:8080/realms/clinilink/protocol/openid-connect/userinfo` |
| End session (logout, browser) | `http://localhost:8080/realms/clinilink/protocol/openid-connect/logout` | same `localhost` URL |
| Admin REST base | `http://localhost:8080/admin/realms/clinilink` | `http://keycloak:8080/admin/realms/clinilink` |
| Health / metrics (management port) | `http://localhost:9000/health/ready`, `/metrics` | `http://keycloak:9000/health/ready`, `/metrics` |

## Login pages (theme `clinilink`)

Sign-in, sign-up, password reset and e-mail verification are Keycloak pages, drawn with the
frontend's look by the login theme in [`themes/clinilink/login`](themes/clinilink/login): logo,
colours, fonts (Geist, IBM Plex Sans Arabic), rounded card on the teal gradient, English and Arabic
(right to left). It extends Keycloak's `keycloak.v2` theme: only the page layout (`template.ftl`),
the stylesheet (`resources/css/clinilink.css`) and a few messages are CliniLink's, so every page
and field still comes from Keycloak.

- `keycloak` (start-dev) mounts the folder and does not cache themes: edit, then reload the page.
- `keycloak-prodlike` copies it into its image (`docker compose --profile prodlike build`).
- The realm uses it through `"loginTheme": "clinilink"`. A realm imported before that keeps its old
  settings: `../../run.sh` applies the theme, the languages (`en`, `ar`) and the frontend's address
  (logo link) to it on every start.
- The frontend sends `ui_locales`, so the page opens in the user's language.

## The issuer problem and how it is solved

A token's `iss` must equal what the verifier expects, but a browser reaches Keycloak at
`http://localhost:8080` while containers reach it at `http://keycloak:8080`.
The configuration:

- `KC_HOSTNAME=http://localhost:8080` fixes the public URL, so every token has
  `iss = http://localhost:8080/realms/clinilink`, whoever requested it.
- `KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true` makes the discovery document's back-channel URLs
  (token, jwks, userinfo) follow the caller's host, so containers get `http://keycloak:8080/...`.

Rule for services (MS1, gateway): configure the expected issuer as the fixed `localhost` string,
and fetch keys from the container address:

- expected issuer: `http://localhost:8080/realms/clinilink`
- JWKS URL: `http://keycloak:8080/realms/clinilink/protocol/openid-connect/certs`
- expected audience: `clinilink-api`
- signing algorithm: `RS256` only
- roles: claim `realm_access.roles`; keep only the five CliniLink roles and ignore
  `default-roles-clinilink`, `offline_access`, `uma_authorization`.

"Invalid issuer" almost always means a service compared the token issuer with the
`http://keycloak:8080/...` URL it fetched keys from.

## Identity of a user

`sub` = the user's id = MS1 `UserId`. Never use the email as an identifier.