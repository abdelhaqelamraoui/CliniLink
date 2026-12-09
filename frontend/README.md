This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

Client application for CliniLink. It talks only to the API Gateway.
Next.js 16 (App Router) · React 19 · Tailwind CSS 4 · TypeScript.

The UI is complete for every area, in English and Arabic. Sign-in is real (Keycloak), and the
pages call the API gateway for the services that exist: **user-auth-service** (profile, staff
administration) and **queue-resource-service** (queues, live WebSocket). Functions of the services
not built yet (doctors, availability, appointments, reports, ratings) still return sample data (see
[Connecting to the API](#connecting-to-the-api)). A yellow banner in the app says so.

Run it with the rest of the platform (`../run.sh`): it needs the gateway and Keycloak.

| Area | URL | Pages |
|---|---|---|
| Public | `/en`, `/en/sign-in`, `/en/sign-up` | landing page, sign-in and sign-up (on Keycloak's pages) |
| Patient | `/en/patient` | home, find a doctor, doctor profile and booking, appointments (cancel, reschedule, rate), live queue, medical reports |
| Doctor | `/en/doctor` | today's agenda (check-in, no-show), queue (call next, status changes), working hours / absences / price, reports |
| Back-office | `/en/admin` | overview, queue board and per-queue management, doctors, facilities and resources, users and roles |
| Waiting-room screen | `/en/screen/doctors/{id}`, `/en/screen/resources/{id}` | full-screen, anonymized live queue (no sign-in) |

The sign-in page lists the development accounts (`*@clinilink.test`, created by `../run.sh`; their
password is `KEYCLOAK_DEV_USER_PASSWORD` in `../user-auth-service/.env`). Each area requires its role:
signed-out visitors go to sign-in, and other roles go to their own area.

## Run

```bash
npm install
npm run dev          # http://localhost:3000
npm run build && npm start
npm run lint
```

## Docker

From this folder, with `compose.yaml`:

```bash
# Production build: same image as the platform compose
docker compose up -d --build                           # http://localhost:3000

# Development: next dev with hot reload, your local files are mounted
docker compose --profile dev up --build frontend-dev   # http://localhost:3001

docker compose --profile dev down
```

| File | Purpose |
|---|---|
| `Dockerfile` | Production. Multi-stage: `npm ci` → `next build` → Next's standalone server only. Runs as a non-root user, with a health check |
| `Dockerfile.dev` | Development. Installs dependencies; compose mounts the source and runs `next dev` |
| `compose.yaml` | `frontend` (production, port 3000) and `frontend-dev` (profile `dev`, port 3001) |

The dev container keeps its own `node_modules` and `.next` (Linux builds), so it never mixes them
with the ones on your machine. `WATCHPACK_POLLING` makes hot reload reliable on macOS and Windows.

The frontend is also included in the root `compose.yaml`, to start it with the rest of the platform:

```bash
docker compose -f ../compose.yaml up -d --build frontend
```

`NEXT_PUBLIC_SITE_URL` (build argument) is the public URL used for canonical and hreflang links.

## Languages (English / Arabic)

- Every page lives under `app/[lang]/`, so the URLs are `/en/...` and `/ar/...`.
- `proxy.ts` (Next 16's name for middleware) redirects `/` to the visitor's language. It uses the
  `NEXT_LOCALE` cookie if set, then the browser's `Accept-Language`, then English. Visiting
  `/en` or `/ar` saves that choice in the cookie.
- For Arabic, the layout sets `lang="ar" dir="rtl"` and uses the IBM Plex Sans Arabic font. Components
  use logical Tailwind classes (`ms-`, `me-`, `start-`, `text-start`), so the layout mirrors on its
  own. Directional icons use `rtl:-scale-x-100`.
- Translations are in `i18n/dictionaries/en.ts` and `ar.ts`. English defines the `Dictionary` type,
  so a key missing or misspelled in Arabic is a TypeScript error at build time.
- Server components read the text with `await getDictionary()`, which finds the locale through
  `next/root-params`. The dictionaries never reach the client bundle.

To add a language: add it to `i18n/config.ts`, add `i18n/dictionaries/<code>.ts` typed as
`Dictionary`, and register it in `i18n/get-dictionary.ts`.

## Connecting to the API

The browser never calls a microservice, and never sees a token:

```
Browser ──► Next.js server ──► API gateway (/api/v1) ──► microservices
   │              │
   │              └─ sign-in code exchange and token refresh only ──► Keycloak
   └─ Keycloak login page (redirect), live-queue WebSocket ──► gateway
```

- **Sign-in** (`app/api/auth/`): OpenID Connect, authorization code + PKCE, client `clinilink-web`.
  `login/` asks the gateway (user-auth-service `/auth/login` or `/auth/register`) for Keycloak's
  URL; `callback/` exchanges the code, stores the tokens in httpOnly cookies and, on a patient's
  first sign-in, creates the profile (`POST /users/me`); `logout/` ends the Keycloak session
  through the gateway. `proxy.ts` refreshes the 5-minute access token before pages render.
- **Session**: `lib/auth/session.ts` (`getSession(area)`, server only) reads the user from the token.
  Pass Client Components `clientSession(session)`: it drops the token.
- **`apiFetch()`** (`lib/api/client.ts`): on the server, calls the gateway (`API_GATEWAY_URL`,
  `http://api-gateway:8000/api/v1` in Docker) with the session's token. In the browser, calls
  `/api/gateway/...` (`app/api/gateway/[...path]/route.ts`), which adds the token from the cookie and
  forwards to the gateway. Both add `X-Correlation-ID`, `Idempotency-Key`, a timeout, and turn
  RFC 7807 errors into `ApiError(status, code)`.
- **`lib/api/<service>.ts`**: one file per service. `queues.ts` and `admin.ts` call the gateway. The
  others still return mock data; each function has its final signature and a `TODO(api)` comment
  with the exact `apiFetch()` call (paths that match the gateway's route table). To connect one,
  replace its body with that call.
- **Live queues**: `subscribeToQueue()` opens the gateway's public WebSocket route
  (`NEXT_PUBLIC_WS_URL`, default `ws://localhost:8090/api/v1/ws`) and reconnects with backoff.
- `lib/api/mock-data.ts`: sample data for the services not built yet. Its user, doctor and resource
  ids are the development accounts' ids, so the sample data belongs to the signed-in dev user.

Settings (see `compose.yaml`): `API_GATEWAY_URL` and `KEYCLOAK_INTERNAL_URL` at run time (server
side); `NEXT_PUBLIC_SITE_URL` and `NEXT_PUBLIC_WS_URL` at build time (written into the bundle).
Outside Docker the defaults (`localhost:8090`, `localhost:8080`, `localhost:3000`) work as they are.

`grep -rn "TODO(api)" lib components app` lists everything left to connect.

The remaining mocks follow the services' rules, so the UI already shows every outcome: a booking at
**11:30** answers `409 SLOT_TAKEN` (someone was faster); one at **16:30** times out, and "Check the
booking status" finds it confirmed with the same idempotency key, without booking twice.

## Structure

```
app/[lang]/
  layout.tsx, page.tsx       html lang/dir, fonts, metadata; landing page
  sign-in/, sign-up/         authentication (Keycloak)
app/api/
  auth/login, callback, logout   OpenID Connect sign-in / sign-out
  gateway/[...path]              browser calls -> API gateway, with the token from the cookie
  patient/                   home, doctors/, doctors/[doctorId]/, appointments/, queue/, reports/
  doctor/                    today, queue/, schedule/, reports/
  admin/                     overview, queues/, queues/[queueId]/, doctors/, facilities/, users/
  screen/[kind]/[ownerId]/   waiting-room display
components/
  ui/                        buttons, cards, badges, form fields, notices, tables
  app/                       app shell (sidebar / tab bar, user, language)
  patient/ doctor/ admin/    interactive parts of each area
  queue/                     queue manager (doctor + staff), patient live queue, waiting-room screen
  auth/ landing/             sign-in / sign-up forms; landing sections
  logo.tsx, icons.tsx, language-switcher.tsx
lib/
  api/                       client, types, one module per service, mock data
  session.ts                 session type and role helpers (client-safe)
  auth/                      tokens and cookies, getSession() (server only)
  format.ts                  dates, times, prices, {placeholders}
  queue-rules.ts, errors.ts, names.ts
i18n/
  dictionaries/en.ts, ar.ts  landing text
  dictionaries/app.en.ts, app.ar.ts  app text (same keys in both, checked by TypeScript)
proxy.ts                     language redirect + cookie
```
