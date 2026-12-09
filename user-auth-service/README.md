# CliniLink — `user-auth-service` (`MS1`) README & Verification Guide

`user-auth-service` (`MS1`) is the identity, user profile, role/status lifecycle, staff-assignment, and internal authorization-context service for **CliniLink**. It pairs **Keycloak** (authentication, OIDC/PKCE, password policy, email verification, session revocation) with a dedicated **PostgreSQL** database owned exclusively by `MS1`, **RabbitMQ** for domain events, and **Mailpit** for local email inspection.

---

## Table of Contents

1. [Architecture & Core Concepts](#1-architecture--core-concepts)
2. [Key Architectural & Design Decisions](#2-key-architectural--design-decisions)
3. [Environment & Configuration (`user-auth-service/.env`)](#3-environment--configuration-user-auth-serviceenv)
4. [Running Docker & Infrastructure](#4-running-docker--infrastructure)
5. [Complete API Reference & Usage](#5-complete-api-reference--usage)
6. [Manual Testing Guide (Swagger UI & PowerShell)](#6-manual-testing-guide-swagger-ui--powershell)
7. [Automated & Docker Test Execution](#7-automated--docker-test-execution)
8. [Observability, Outbox & Troubleshooting](#8-observability-outbox--troubleshooting)

---

## 1. Architecture & Core Concepts

### Service Boundaries
* **Keycloak (`clinilink` realm):** Acts as the OpenID Connect (OIDC) / OAuth2 identity provider. Issues JWT access tokens and refresh tokens, enforces password complexity, sends verification/setup emails (routed to Mailpit in local dev), and terminates sessions on logout.
* **`user-auth-service` (`MS1`):** Exposes the HTTP REST API (defaulting to `http://127.0.0.1:8000`, Swagger UI at `/docs`). Validates Keycloak JWTs (`KeycloakBearer`) for user/admin routes and a shared internal API key (`InternalApiKey` / `X-Internal-Api-Key`) for service-to-service routes.
* **PostgreSQL (`user_auth` DB):** Dedicated database owned solely by `MS1` (published on `127.0.0.1:5433` in dev). Stores user profiles, roles, statuses, optimistic-concurrency versions, idempotency records, staff assignments, and outbox events. *(Keycloak uses its own separate PostgreSQL database.)*
* **RabbitMQ:** Message broker (management UI at `http://127.0.0.1:15672`) used to publish domain events from the outbox without coupling HTTP request latency to broker availability.
* **Mailpit:** Local SMTP catch-all server and web inbox (`http://127.0.0.1:8025`) used by Keycloak in development for account verification and password/setup emails.

### Authentication & Authorization Models
1. **User & Admin Routes (`/api/v1/...`):** Require a valid `Authorization: Bearer <access_token>` JWT issued by Keycloak.
   * **Roles:** `PATIENT`, `DOCTOR`, `STAFF`, `ADMIN`, `SUPER_ADMIN` (exact casing depends on your realm/model—verify against seeded users or `/api/v1/admin/users`).
   * **Self-service (`/api/v1/users/me`):** Authenticated users manage their own profile.
   * **Admin (`/api/v1/admin/...`):** Restricted to privileged roles (`ADMIN` / `SUPER_ADMIN`). Non-privileged roles (e.g., `PATIENT`) receive `403 Forbidden`.
2. **Internal Service-to-Service Routes (`/internal/v1/...`):** Services call them with a token of their own Keycloak service account (client-credentials grant); only the clients listed in `INTERNAL_CLIENT_IDS` (today `notification-service`) are accepted, and user tokens are refused. For manual use, `X-Internal-Api-Key: <MS1_INTERNAL_API_KEY>` also works. Endpoints: authorization context, staff-assignment snapshot, and `GET /internal/v1/users/{id}/contact` (name, and email for an active account, used by notification-service). The gateway never routes them.

### OAuth2 / OIDC Authorization Code + PKCE
* **Why PKCE (`S256`):** Public clients (SPAs, mobile apps) cannot safely hold a confidential client secret. The client generates a high-entropy `code_verifier`, computes `code_challenge = base64url(SHA-256(code_verifier))` with **no `=` padding**, sends `code_challenge` on login/registration, and sends the plain `code_verifier` when exchanging `code` at Keycloak's `/token` endpoint.
* **`state` & `nonce`:** `state` mitigates login CSRF and must match when returning to `redirect_uri`; `nonce` binds the authentication response/ID token to the session attempt.

---

## 2. Key Architectural & Design Decisions

| Decision | Rationale & Behavior |
| :--- | :--- |
| **MS1 never handles raw passwords on login/register** | Login and registration redirect to Keycloak's hosted pages. Credentials stay inside Keycloak's security boundary, and `MS1` avoids password storage, reset flows, and brute-force handling. |
| **Idempotent profile provisioning (`POST /api/v1/users/me`)** | After OIDC token exchange, frontends can safely call `POST /api/v1/users/me` on every login/callback to ensure the `MS1` user record exists; repeating it returns `200 OK` with the existing record rather than creating duplicates. |
| **`Idempotency-Key` header on mutating admin `POST` operations** | Endpoints like `POST /api/v1/admin/users`, `POST /api/v1/admin/users/{user_id}/deactivate`, and `POST /api/v1/admin/users/{user_id}/reactivate` accept a UUID `Idempotency-Key` header so network retries replay the original outcome safely; reusing the same key with a *different* payload triggers a conflict (`409`/`422`). |
| **Optimistic concurrency (`version` field) on `PUT /api/v1/admin/staff/{staff_id}/assignments`** | Full replacement of staff targets checks the caller's `version` against the persisted record. Sending a stale `version` (such as `0` when the record is already at `2`) fails with `409 VERSION_CONFLICT` (*"the assignments were modified; reload them and retry"*), preventing accidental overwrites. |
| **Explicit session revocation on `POST /api/v1/auth/logout`** | Revokes the caller's Keycloak session(s) (`refresh_token` or `all_sessions: true`) while requiring the client to discard local tokens immediately and accounting for short access-token TTLs (up to 5 minutes). |
| **Transactional Outbox + RabbitMQ** | Domain state changes and outbox records commit atomically in PostgreSQL before publishing to RabbitMQ, preventing lost events or dual-write drift. |

---

## 3. Environment & Configuration (`user-auth-service/.env`)

Copy `.env.example` to `.env` (untracked) in this folder. Docker Compose reads it automatically, for MS1 **and** for its Keycloak (`keycloak/compose.yaml` is included with this `.env`), so every value is set once. RabbitMQ's host ports are in `message-broker/.env`.

> **Important rules:**
> * Set `APP_ENV=dev` (the only value allowing `seed-dev`).
> * Never use characters `@`, `:`, `/`, `?`, `#`, or `%` inside passwords, as they break connection URLs.
> * Replace dev-only secrets (`MS1_KC_ADMIN_CLIENT_SECRET`, `MS1_INTERNAL_API_KEY`, DB/RabbitMQ passwords) before any non-local deployment.

Key variables in `user-auth-service/.env`:
* `APP_ENV=dev`
* `MS1_APP_MODULE=src.main:app`
* `MS1_HOST_PORT=8000` -> API & Swagger UI at `http://127.0.0.1:8000/docs`
* `MS1_DB_NAME=user_auth`, `MS1_DB_USER=user_auth`, `MS1_DB_PASSWORD=...`, `MS1_DB_HOST_PORT=5433`
* `MS1_INTERNAL_API_KEY=...`
* Keycloak: `KEYCLOAK_ADMIN_USER=kcadmin`, `KEYCLOAK_ADMIN_PASSWORD=...`, `KEYCLOAK_DB_NAME/USER/PASSWORD`, `KEYCLOAK_HTTP_PORT=8080`, `KEYCLOAK_MGMT_PORT=9000`, `MS1_KC_ADMIN_CLIENT_SECRET=...`, `KEYCLOAK_DEV_USER_PASSWORD=DevOnly-Passw0rd-123!`
* `RABBITMQ_USER=clinilink`, `RABBITMQ_PASSWORD=clinilink` (vhost `clinilink`, from `message-broker/definitions.json`)

### Seeded Test Accounts (`KEYCLOAK_DEV_USER_PASSWORD` = `DevOnly-Passw0rd-123!`)

| Account | Role | Seeded UUID |
| :--- | :--- | :--- |
| `patient@clinilink.test` | `PATIENT` | `00000000-0000-4000-8000-000000000001` |
| `doctor@clinilink.test` | `DOCTOR` | `00000000-0000-4000-8000-000000000002` |
| `staff@clinilink.test` | `STAFF` | `00000000-0000-4000-8000-000000000003` |
| `admin@clinilink.test` | `ADMIN` | `00000000-0000-4000-8000-000000000004` |
| `superadmin@clinilink.test` | `SUPER_ADMIN` | `00000000-0000-4000-8000-000000000005` |

---

## 4. Running Docker & Infrastructure

Run Docker Compose commands from the `user-auth-service/` directory (or pass `-f user-auth-service/compose.yaml` from the repo root). Its `compose.yaml` includes its Keycloak (`keycloak/`), Mailpit (`../notification-service/mailpit`) and RabbitMQ (`../message-broker`), so one command starts all of them:

```powershell
cd user-auth-service
cp .env.example .env
docker compose up -d
```

To run the whole platform instead: `docker compose up -d` from the repo root.

Useful lifecycle commands:

```powershell
# Check container health and running services
docker compose ps

# Follow logs for MS1 and Keycloak
docker compose logs -f user-auth-service keycloak

# Seed development data (requires APP_ENV=dev; run inside MS1 container or service command)
docker compose exec user-auth-service python -m src.cli seed-dev   # adjust module/command if your entrypoint differs

# Stop services while preserving volumes
docker compose stop

# Tear down containers (add -v only if you intentionally want to wipe DB/Keycloak volumes)
docker compose down
```

Local service endpoints:
* **MS1 Swagger UI:** `http://127.0.0.1:8000/docs`
* **MS1 Prometheus Metrics:** `http://127.0.0.1:8000/metrics`
* **Keycloak:** `http://localhost:8080` (realm: `clinilink`)
* **RabbitMQ Management UI:** `http://127.0.0.1:15672`
* **Mailpit Web Inbox:** `http://127.0.0.1:8025`
* **MS1 PostgreSQL:** `127.0.0.1:5433` (DB: `user_auth`, user: `user_auth`)

---

## 5. Complete API Reference & Usage

### Health & Metrics
* **`GET /health/live`** *(Public)*: Liveness probe confirming the process is responsive (`200 OK`).
* **`GET /health/ready`** *(Public)*: Readiness probe checking dependencies (PostgreSQL, RabbitMQ, Keycloak JWKS). Returns `200 OK` when ready.
* **`GET /metrics`** *(Public/Scrape)*: Exposes Prometheus metrics in text format (`http_requests_total`, runtime counters, etc.).

### Auth Flows (`/api/v1/auth/...`)
* **`GET /api/v1/auth/login`** *(Public — PKCE)*:
  * **Query params:** `redirect_uri` (required, allow-listed), `state` (required, 8–256 chars, `^[A-Za-z0-9._~\-]+$`), `code_challenge` (required, 43–128 chars, `^[A-Za-z0-9_\-]+$`, base64url SHA-256 without padding), `code_challenge_method` (default `S256`), `scope` (default `openid profile email`), `nonce` (optional), `ui_locales` (optional: `en` or `fr`), `format` (`redirect` returns `302`; `json` returns JSON containing `authorization_url`).
  * **Flow:** Client stores `state` and `code_verifier`, redirects browser to Keycloak, receives `?code=...&state=...` at `redirect_uri`, exchanges `code` + `code_verifier` at Keycloak's token endpoint, and calls `POST /api/v1/users/me`.
* **`GET /api/v1/auth/register`** *(Public — PKCE Registration)*:
  * **Query params:** Same PKCE/OIDC query parameters as `/login` (`redirect_uri`, `state`, `code_challenge`, `code_challenge_method=S256`, `scope`, `nonce`, `ui_locales`, `format`).
  * **Flow:** Redirects to Keycloak's registration page. Newly registered users receive the `PATIENT` role and must verify their email (delivered via Mailpit in dev) before completing login, followed by `POST /api/v1/users/me`.
* **`POST /api/v1/auth/logout`** *(Bearer token required)*:
  * **Body:** `{"refresh_token": "<token>", "all_sessions": false}` (set `"all_sessions": true` to revoke all active sessions for the caller).
  * **Behavior:** Revokes session(s) in Keycloak (idempotent on repeat calls). The client must discard stored tokens immediately; any existing access token remains valid until its short TTL expires (at most 5 minutes).

### Self-Service User Profile (`/api/v1/users/me`)
* **`GET /api/v1/users/me`** *(Bearer token)*: Fetches the authenticated caller's profile (`200 OK`).
* **`POST /api/v1/users/me`** *(Bearer token)*: Idempotently provisions/syncs the caller's profile record (`200 OK` when already present or provisioned).
* **`PUT /api/v1/users/me`** *(Bearer token)*: Updates profile fields (e.g., `first_name`, `last_name`, `phone`, `date_of_birth`), increments `version`, and emits domain events via outbox (`200 OK`; `400` on validation errors).

### Admin — User Management (`/api/v1/admin/users`)
Requires an admin bearer token (`ADMIN` / `SUPER_ADMIN`). Non-admin tokens receive `403 Forbidden`.
* **`GET /api/v1/admin/users`**: Lists and searches user accounts with pagination (`page`, `limit`, `total_records`, `total_pages`) and optional filters.
* **`POST /api/v1/admin/users`**: Creates an account for a doctor, staff member, or administrator (`DOCTOR`, `STAFF`, `ADMIN`, etc.—not `PATIENT`). Requires a fresh UUID in the **`Idempotency-Key`** header. Typically sends a setup/invitation email (`setup_email_sent: true`).
* **`GET /api/v1/admin/users/{user_id}`**: Reads a single user account by UUID (`200 OK`, or `404` if not found).
* **`PUT /api/v1/admin/users/{user_id}/roles`**: Replaces the role assignment on an account and increments `version`.
* **`POST /api/v1/admin/users/{user_id}/deactivate`**: Deactivates an account (typically requires a fresh `Idempotency-Key` UUID) and updates status/version.
* **`POST /api/v1/admin/users/{user_id}/reactivate`**: Reactivates a deactivated account (requires a **new** `Idempotency-Key` UUID) and sets status back to `ACTIVE`.

### Admin — Staff Assignments (`/api/v1/admin/staff/{staff_id}/assignments`)
Requires an admin bearer token (`ADMIN` / `SUPER_ADMIN`).
* **`GET /api/v1/admin/staff/{staff_id}/assignments`**: Returns `{ "staff_user_id": "...", "targets": [ { "kind": "DOCTOR" | "FACILITY", "id": "<uuid>" } ], "version": <int> }`.
* **`PUT /api/v1/admin/staff/{staff_id}/assignments`**: Replaces the list of `targets` (`DOCTOR` and/or `FACILITY` IDs) for `staff_id`. Requires the current `"version"` integer; a stale `"version"` returns `409 VERSION_CONFLICT`.

### Internal Service-to-Service (`/internal/v1/...`)
Services send `Authorization: Bearer <token>` with a token of their own Keycloak service account (client-credentials grant). The token is validated like any other, and its `azp` (the client) must be listed in `INTERNAL_CLIENT_IDS` (today `notification-service`); user tokens are refused. For manual use, send **`X-Internal-Api-Key`** instead (`InternalApiKey` in Swagger UI, set to `MS1_INTERNAL_API_KEY`). Anything else returns `401`.
* **`GET /internal/v1/users/{user_id}/contact`**: Returns `user_id`, `status`, `first_name`, `last_name` and `email` (null unless the account is `ACTIVE`). Used by notification-service, which may cache it for a few minutes but keeps no copy.
* **`GET /internal/v1/users/{user_id}/authorization-context`**: Returns the user's `user_id`, `status`, `roles`, `permissions`, `version`, `staff_assignments`, and `staff_assignments_version`.
* **`GET /internal/v1/staff-assignments`**: Returns a paginated bootstrap snapshot (`generated_at`, `data`, `pagination`) of staff assignments and versions for downstream services.

---

## 6. Manual Testing Guide (Swagger UI & PowerShell)

### Step 1: PowerShell PKCE Helper (`Get-CliniLinkToken`)
Use this helper in PowerShell to run a full S256 PKCE login against Keycloak and copy the `access_token` to your clipboard:

```powershell
function Get-CliniLinkToken {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $stateBytes = New-Object byte[] 24
    $rng.GetBytes($stateBytes)
    $state = ([Convert]::ToBase64String($stateBytes)).TrimEnd('=').Replace('+','-').Replace('/','_')

    $verifierBytes = New-Object byte[] 32
    $rng.GetBytes($verifierBytes)
    $codeVerifier = ([Convert]::ToBase64String($verifierBytes)).TrimEnd('=').Replace('+','-').Replace('/','_')
    $rng.Dispose()

    $sha256 = [System.Security.Cryptography.SHA256]::Create()
    $challengeBytes = $sha256.ComputeHash([System.Text.Encoding]::ASCII.GetBytes($codeVerifier))
    $codeChallenge = ([Convert]::ToBase64String($challengeBytes)).TrimEnd('=').Replace('+','-').Replace('/','_')

    $redirectUri = "http://localhost:5173/callback"
    $qs = "redirect_uri=$([Uri]::EscapeDataString($redirectUri))&state=$([Uri]::EscapeDataString($state))&code_challenge=$([Uri]::EscapeDataString($codeChallenge))&code_challenge_method=S256&scope=$([Uri]::EscapeDataString('openid profile email'))&format=json"

    $authResp = Invoke-RestMethod -Uri "[http://127.0.0.1:8000/api/v1/auth/login?$qs](http://127.0.0.1:8000/api/v1/auth/login?$qs)" -Method Get
    Start-Process $authResp.authorization_url

    do {
        $callbackUrl = (Read-Host "`nPaste the full callback URL from your browser address bar").Trim()
    } while ([string]::IsNullOrWhiteSpace($callbackUrl))

    $code = ([Uri]$callbackUrl).Query.TrimStart('?').Split('&') |
        Where-Object { $_ -like 'code=*' } |
        ForEach-Object { [Uri]::UnescapeDataString($_.Substring(5)) }

    $tokenResp = Invoke-RestMethod -Uri "http://localhost:8080/realms/clinilink/protocol/openid-connect/token" `
        -Method Post `
        -ContentType "application/x-www-form-urlencoded" `
        -Body @{
            grant_type    = "authorization_code"
            client_id     = "clinilink-web"
            code          = $code
            redirect_uri  = $redirectUri
            code_verifier = $codeVerifier
        }

    $tokenResp.access_token | Set-Clipboard
    Write-Host "Token copied to clipboard!" -ForegroundColor Green
    return $tokenResp.access_token
}
```

*(Tip: Generate fresh `Idempotency-Key` UUIDs anytime in PowerShell with `[guid]::NewGuid().ToString() | Set-Clipboard`.)*

### Step 2: Health, Metrics & Auth Discovery
1. Open `http://127.0.0.1:8000/docs` with no auth set.
2. Execute `GET /health/live` -> expect `200 OK`.
3. Execute `GET /health/ready` -> expect `200 OK`.
4. Visit `http://127.0.0.1:8000/metrics` -> expect Prometheus metrics output.
5. Execute `GET /api/v1/auth/login` with `format=json` and valid PKCE params -> expect `200 OK` with `authorization_url`.

### Step 3: Self-Service `/me` & RBAC Checks (`PATIENT`)
1. Sign in as `patient@clinilink.test` (`DevOnly-Passw0rd-123!`) via `Get-CliniLinkToken` and authorize `KeycloakBearer` in Swagger UI.
2. Call `POST /api/v1/users/me` -> expect `200 OK`.
3. Call `PUT /api/v1/users/me` with valid profile fields -> expect `200 OK` and incremented `version`. Call with `{}` -> expect `400`.
4. Call `GET /api/v1/users/me` -> expect `200 OK` with updated fields.
5. Call an `/api/v1/admin/...` route as `PATIENT` -> expect `403 Forbidden`. Log out of `KeycloakBearer` and call `GET /api/v1/users/me` -> expect `401 Unauthorized`.

### Step 4: Admin Users, Lifecycle & Staff Assignments (`ADMIN` / `SUPER_ADMIN`)
1. Log out of Keycloak in your browser (or use an Incognito window), run `Get-CliniLinkToken` as `admin@clinilink.test`, and authorize `KeycloakBearer`.
2. Call `GET /api/v1/admin/users` -> expect `200 OK` with paginated `data`.
3. Call `POST /api/v1/admin/users` with a new `Idempotency-Key` UUID and a `DOCTOR`/`STAFF`/`ADMIN` payload -> expect `201`/`200` and check Mailpit (`http://127.0.0.1:8025`) if an email was sent. Replay with the same key and body to confirm idempotency.
4. Test `GET /api/v1/admin/users/{user_id}`, `PUT /api/v1/admin/users/{user_id}/roles`, `POST /api/v1/admin/users/{user_id}/deactivate` (fresh `Idempotency-Key`), and `POST /api/v1/admin/users/{user_id}/reactivate` (another fresh `Idempotency-Key`).
5. For staff assignments (`00000000-0000-4000-8000-000000000003`):
   * Call `GET /api/v1/admin/staff/00000000-0000-4000-8000-000000000003/assignments` and note the current `"version"`.
   * Test `PUT /api/v1/admin/staff/00000000-0000-4000-8000-000000000003/assignments` with a stale `"version"` (e.g., `0`) to confirm `409 VERSION_CONFLICT`.
   * Retry `PUT` with the current `"version"` and `targets` (`DOCTOR` and/or `FACILITY`) -> expect `200 OK` and incremented `"version"`.

### Step 5: Internal Endpoints (`InternalApiKey`)
1. Read `MS1_INTERNAL_API_KEY` from `user-auth-service/.env`.
2. In Swagger UI, click **Authorize**, enter the key into **`InternalApiKey`**, and close the modal.
3. Call `GET /internal/v1/users/{user_id}/authorization-context` -> expect `200 OK` with roles, permissions, and staff assignments.
4. Call `GET /internal/v1/staff-assignments` -> expect `200 OK` with the snapshot.
5. Log out of `InternalApiKey` and call `GET /internal/v1/staff-assignments` -> expect `401` or `403`.

---

## 7. Automated & Docker Test Execution

Depending on how your repository is structured, run unit/integration tests either locally or inside Docker against the compose stack:

### Running Tests Locally (Python / `pytest`)
```powershell
# From the user-auth-service root directory
pytest
```

### Running Tests Inside Docker
If `MS1` runs in Docker Compose (`user-auth-service/compose.yaml`), you can execute `pytest` directly inside the service container (or a one-off test container attached to the compose network):

```powershell
# Run pytest inside the running user-auth-service container
docker compose -f user-auth-service/compose.yaml exec user-auth-service pytest

# Or run a one-off container if your Dockerfile defines a test target/stage
docker compose -f user-auth-service/compose.yaml run --rm user-auth-service pytest
```

If you have separate test suites (for example `tests/unit` vs. `tests/integration` or E2E scripts), target them explicitly:

```powershell
docker compose -f user-auth-service/compose.yaml exec user-auth-service pytest tests/unit
docker compose -f user-auth-service/compose.yaml exec user-auth-service pytest tests/integration
```

---

## 8. Observability, Outbox & Troubleshooting

* **`409 VERSION_CONFLICT` on staff assignments:** Fetch the latest assignment state via `GET /api/v1/admin/staff/{staff_id}/assignments`, copy its `"version"`, and resend `PUT` with that `"version"`.
* **`401` / `403` on `/api/v1/...`:** Verify the `Bearer` token has not expired (access tokens are short-lived), comes from `http://localhost:8080/realms/clinilink`, and carries the required role for admin endpoints.
* **`401` / `403` on `/internal/v1/...`:** Confirm `X-Internal-Api-Key` matches `MS1_INTERNAL_API_KEY` in `user-auth-service/.env` without extra whitespace or quotes.
* **PKCE token exchange failure (`invalid_grant`):** Ensure `code_challenge` uses base64url encoding of SHA-256 without `=` padding, `code_verifier` matches the challenge, `redirect_uri` matches identically across `/login` and `/token`, and each authorization `code` is exchanged only once.
* **RabbitMQ & Mailpit checks:** Open `http://127.0.0.1:15672` to inspect exchanges/queues and dead-letter queues after mutations, and open `http://127.0.0.1:8025` to inspect outgoing verification/setup emails.