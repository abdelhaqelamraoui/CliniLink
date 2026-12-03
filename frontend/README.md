This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

Client application for CliniLink. It talks only to the API Gateway.
Next.js 16 (App Router) · React 19 · Tailwind CSS 4 · TypeScript.

The UI is complete for every area, in English and Arabic. It is **static for now**: the pages call the
functions in `lib/api/`, which return sample data instead of calling the gateway (see
[Connecting to the API](#connecting-to-the-api)). A yellow banner in the app says so.

| Area | URL | Pages |
|---|---|---|
| Public | `/en`, `/en/sign-in`, `/en/sign-up` | landing page, sign-in (with demo accounts), sign-up |
| Patient | `/en/patient` | home, find a doctor, doctor profile and booking, appointments (cancel, reschedule, rate), live queue, medical reports |
| Doctor | `/en/doctor` | today's agenda (check-in, no-show), queue (call next, status changes), working hours / absences / price, reports |
| Back-office | `/en/admin` | overview, queue board and per-queue management, doctors, facilities and resources, users and roles |
| Waiting-room screen | `/en/screen/doctors/{id}`, `/en/screen/resources/{id}` | full-screen, anonymized live queue (no sign-in) |

## Sign-in and access

Each area needs a signed-in user with the right role. Signed out, a page sends you to sign-in and
back after it; with the wrong role you get a 403 "access denied" page. `proxy.ts` checks before
rendering, the pages check again (`requireSession`), and the services check every API call.

| Role | Patient app | Doctor portal | Back-office |
|---|---|---|---|
| `PATIENT` | ✓ | | |
| `DOCTOR` | | ✓ | |
| `STAFF` | | | Overview, queues and resources, **only for their assigned facilities**; can change a resource's status |
| `ADMIN` | | | Everything; invites only doctors and staff, cannot disable admin accounts |
| `SUPER_ADMIN` | | | Everything |

The rules are in one place, `lib/access.ts` (roles per path, permissions, who may invite whom); the
menus hide what a role cannot open. Role names and the ADMIN / SUPER_ADMIN rules are those of the
Keycloak realm and `shared/policy/role-permissions.yaml` (user-auth-service).

Demo accounts (sign-in page, one click, or the form with any password):
`patient@clinilink.test`, `doctor@clinilink.test`, `staff@clinilink.test`, `admin@clinilink.test`,
`superadmin@clinilink.test`, the same emails as the Keycloak dev accounts.

`TODO(auth)`: the session is a demo cookie (`lib/session-cookie.ts`). With Keycloak, sign-in redirects
to the realm `clinilink` with the public client `clinilink-web` (PKCE), a route handler stores the
tokens in an httpOnly cookie, and the role is read from the verified token. Only
`lib/session-cookie.ts`, `lib/session.ts` and `lib/auth-actions.ts` change.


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

The frontend is also in `infra/docker-compose.yml`, to start it with the rest of the platform:

```bash
docker compose -f ../infra/docker-compose.yml up -d --build frontend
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

- `lib/api/client.ts`: `apiFetch()` is the real HTTP client, already written: gateway base URL
  (`NEXT_PUBLIC_API_URL`, default `http://localhost:8080/api/v1`), bearer token, `X-Correlation-ID`,
  `Idempotency-Key`, timeout, and RFC 7807 errors turned into `ApiError(status, code)`.
- `lib/api/<service>.ts`: one file per service (`doctors`, `availability`, `appointments`, `queues`,
  `reports`, `ratings`, `admin`, `auth`). Each function has its final signature, and a
  `TODO(api)` comment with the exact `apiFetch()` call it will make. To connect one, replace its body
  with that call. Nothing else changes: the pages already handle loading, errors and empty states.
- `lib/api/types.ts`: the data shapes. The queue types match `queue-resource-service`'s OpenAPI
  contract field for field.
- `lib/api/mock-data.ts`: the sample data, relative to today. Delete it once nothing imports it.
- `lib/session.ts`: the signed-in user (server only); see [Sign-in and access](#sign-in-and-access).
- `subscribeToQueue()` in `lib/api/queues.ts`: `TODO(api)` shows the WebSocket code for live queues
  (`NEXT_PUBLIC_WS_URL`).

`grep -rn "TODO(api)\|TODO(auth)" lib components app` lists everything left to connect.

The mocks follow the services' rules, so the UI already shows every outcome:

- Queue: same ordering, positions and allowed status changes as the queue service
  (`lib/queue-rules.ts`). Patients see anonymized entries plus their own; staff see names.
- Booking: an **11:30** slot answers `409 SLOT_TAKEN` (someone was faster). A **16:30** slot times
  out, and "Check the booking status" finds it confirmed with the same idempotency key, without booking twice.
- Users: an `ADMIN` inviting another admin gets `403 FORBIDDEN` (only `SUPER_ADMIN` may).

Pages under `/patient`, `/doctor`, `/admin` and `/screen` render on each request (per-user and live
data); the landing, sign-in and sign-up pages are static.

## Logo and icons

- `public/logo-mark.svg`: the logo mark (medical cross with a "link" node). In pages, use
  `<Logo id="..." />` or `<LogoMark />` from `components/logo.tsx`.
- `app/icon.svg`, `app/favicon.ico` (16/32/48 px), `app/apple-icon.png` (180 px) are generated from
  the mark with `npm run icons`. Next.js adds the `<link rel="icon">` tags automatically.

## Structure

```
app/[lang]/
  layout.tsx, page.tsx       html lang/dir, fonts, metadata; landing page
  sign-in/, sign-up/         authentication (demo)
  forbidden/                 403 page (shown by proxy.ts)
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
  access.ts                  who may open what (roles, permissions)
  session.ts, user.ts        signed-in user (server only) / session type and helpers (client-safe)
  session-cookie.ts, auth-actions.ts   demo session cookie; sign-in / sign-out Server Functions
  format.ts                  dates, times, prices, {placeholders}
  queue-rules.ts, errors.ts, names.ts
i18n/
  dictionaries/en.ts, ar.ts  landing text
  dictionaries/app.en.ts, app.ar.ts  app text (same keys in both, checked by TypeScript)
proxy.ts                     language redirect + cookie
```
