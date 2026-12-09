#!/usr/bin/env bash
# Runs the whole CliniLink platform (every microservice, its database, the broker, Keycloak,
# Mailpit, the gateway and the frontend) from the root compose.yaml.
#
#   ./run.sh                 build and start everything, wait until healthy, print the URLs
#   ./run.sh up --no-build   start without rebuilding images
#   ./run.sh ports           check that no two services share a host port and that all are free
#   ./run.sh status          containers and their health
#   ./run.sh logs [service]  follow logs (all services, or one)
#   ./run.sh stop            stop containers, keep them and their data
#   ./run.sh down            remove containers, keep data volumes
#   ./run.sh reset           remove containers AND data volumes (asks first)
#
# Dev-only: every .env is created from its .env.example on first run.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# Folders whose .env is read by compose. Missing ones are copied from .env.example.
ENV_DIRS=(message-broker mailpit user-auth-service queue-resource-service notification-service
          doctor-availability-service appointment-service feedback-service
          medical-records-service api-gateway)

# user-auth-service itself is in the "app" profile (a plain `up` starts only its infrastructure).
PROFILES=(--profile app)

if [ -t 1 ]; then B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; N=$'\e[0m'; else B= G= Y= R= N=; fi
info() { printf '%s==>%s %s\n' "$B" "$N" "$*"; }
warn() { printf '%s!!%s %s\n' "$Y" "$N" "$*" >&2; }
die()  { printf '%sxx%s %s\n' "$R" "$N" "$*" >&2; exit 1; }

compose() { docker compose "${PROFILES[@]}" "$@"; }

check_docker() {
  command -v docker >/dev/null 2>&1 || die "docker is not installed"
  docker info >/dev/null 2>&1 || die "Docker is not running: start Docker Desktop and retry"
  docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is required (docker compose ...)"
}

ensure_env_files() {
  local d
  for d in "${ENV_DIRS[@]}"; do
    if [ -f "$d/.env.example" ] && [ ! -f "$d/.env" ]; then
      cp "$d/.env.example" "$d/.env"
      info "created $d/.env from .env.example"
    fi
  done
}

# Host ports published by the services that `compose` would start (one per line).
published_ports() {
  compose "$@" config 2>/dev/null | awk '$1 == "published:" { gsub(/"/, "", $2); print $2 }'
}

# 1) No two services may publish the same host port, in ANY profile: the second could not start.
# 2) Every port must be free, or already held by this project's own containers.
check_ports() {
  local all_profiles=(--profile app --profile tools --profile dev
                      --profile prodlike --profile monitoring)
  local dups
  dups=$(docker compose "${all_profiles[@]}" config 2>/dev/null \
    | awk '/^  [a-zA-Z0-9_-]+:$/ { svc = $1; sub(/:$/, "", svc) } $1 == "published:" { gsub(/"/, "", $2); print $2, svc }' \
    | sort -n | awk '{ n[$1]++; s[$1] = s[$1] " " $2 } END { for (p in n) if (n[p] > 1) print "  " p ":" s[p] }')
  [ -z "$dups" ] || die "host ports used by more than one service (change one in its .env):
$dups"

  local port holder busy=""
  for port in $(published_ports | sort -un); do
    # Something listens on it? (bash built-in, works on macOS, Linux and Git Bash)
    (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null || continue
    holder=$(docker ps --filter "publish=$port" \
      --format '{{.Names}} (compose project: {{.Label "com.docker.compose.project"}})' | head -1)
    case "$holder" in
      *"compose project: clinilink)") continue ;;  # ours, from a previous run: `up` reuses it
      "") holder="a program on this machine"
          command -v lsof >/dev/null 2>&1 && holder=$(lsof -nP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null \
            | awk 'NR == 2 { print $1 " (pid " $2 ")" }') ;;
    esac
    busy+="  $port  taken by ${holder:-a program on this machine}"$'\n'
  done
  [ -n "$busy" ] || return 0
  printf '%s' "$busy" | grep -o 'compose project: [^)]*' | sort -u | sed 's/compose project: /  stop it: docker compose -p /; s/$/ stop/' >&2 || true
  die "these host ports are already in use; stop what holds them (see above) or change the port in the service's .env:
$busy"
}

# Keycloak imports clinilink-realm.json only when the realm does not exist yet. These settings are
# applied to an existing realm too (idempotent): the CliniLink login theme, the languages of the
# frontend (en, ar), the web client's addresses (sign-in and sign-out redirects for the frontend on
# :3000, its dev server on :3001 and :5173; PKCE S256; the logo link on the login page), and the
# secret of user-auth-service's admin client, taken from user-auth-service/.env (MS1_KC_ADMIN_CLIENT_SECRET).
# Without that last one, changing the secret in .env after the first import makes every admin
# action of user-auth-service (create, deactivate, reactivate users...) fail with 503.
sync_keycloak_realm() {
  compose exec -T keycloak bash -c '
    kc() { /opt/keycloak/bin/kcadm.sh "$@" --config /tmp/kcadm.config; }
    kc config credentials --server http://localhost:8080 --realm master \
      --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null &&
    kc update realms/clinilink -s loginTheme=clinilink -s internationalizationEnabled=true \
      -s "supportedLocales=[\"en\",\"ar\"]" -s defaultLocale=en &&
    id=$(kc get clients -r clinilink -q clientId=clinilink-web --fields id --format csv --noquotes) &&
    kc update "clients/$id" -r clinilink -s baseUrl=http://localhost:3000 \
      -s "redirectUris=[\"http://localhost:3000/*\",\"http://localhost:3001/*\",\"http://localhost:5173/*\"]" \
      -s "webOrigins=[\"http://localhost:3000\",\"http://localhost:3001\",\"http://localhost:5173\"]" \
      -s "attributes.\"post.logout.redirect.uris\"=http://localhost:3000/*##http://localhost:3001/*##http://localhost:5173/*" \
      -s "attributes.\"pkce.code.challenge.method\"=S256" &&
    id=$(kc get clients -r clinilink -q clientId=user-auth-service-admin --fields id --format csv --noquotes) &&
    kc update "clients/$id" -r clinilink -s "secret=$MS1_KC_ADMIN_CLIENT_SECRET"
  ' || warn "could not sync the clinilink realm (Keycloak admin login failed?)"
}

print_urls() {
  cat <<EOF

${G}CliniLink is up.${N}
  Frontend              http://localhost:3000
  API gateway           http://localhost:8090      (health: /health/ready)
  user-auth-service     http://localhost:8000/docs
  doctor-availability   http://localhost:8002/api/v1/doctors/docs
  appointment-service   http://localhost:8003/api/v1/appointments/docs
  queue-resource        http://localhost:8004/api/v1/queues/docs
  feedback-service      http://localhost:8005/api/v1/ratings/docs
  medical-records       http://localhost:8006/api/v1/reports/docs
  notification-service  http://localhost:8007/docs
  Keycloak              http://localhost:8080      (realm clinilink)
  RabbitMQ UI           http://localhost:15672     (clinilink / clinilink)
  Mailpit inbox         http://localhost:8025
  Prometheus            http://localhost:9094      (Status > Targets: every service)

  ./run.sh status | ./run.sh logs <service> | ./run.sh down
EOF
}

cmd_up() {
  local build=(--build) arg
  for arg in "$@"; do
    case "$arg" in
      --no-build) build=() ;;
      *) die "unknown option for up: $arg" ;;
    esac
  done

  check_docker
  ensure_env_files
  info "checking host ports"
  check_ports

  if [ ${#build[@]} -gt 0 ]; then
    info "building images"
    compose build
  fi

  # user-auth-service needs its schema, its roles and (dev only) its accounts before it starts.
  info "starting user-auth database: migrations, role policy, dev accounts"
  compose up -d --wait ms1-db
  compose run --rm migrate
  compose run --rm ms1-cli sync-policy   # roles and permissions from shared/policy (idempotent)
  # Profiles of the dev accounts that exist in Keycloak (shared/dev/dev-accounts.json).
  # Refused unless APP_ENV=dev; already-created accounts are skipped.
  compose run --rm ms1-cli seed-dev || warn "seed-dev skipped (APP_ENV is not dev?)"

  info "starting every service (waits until all health checks pass)"
  if ! compose up -d --wait --wait-timeout 300; then
    warn "some containers are not healthy:"
    compose ps -a
    die "see the logs: ./run.sh logs <service>"
  fi
  info "syncing the Keycloak realm (login theme, languages, admin client secret)"
  sync_keycloak_realm
  compose ps
  print_urls
}

cmd_reset() {
  read -r -p "Delete every CliniLink container AND its data (databases, broker, Keycloak)? [y/N] " ok
  [ "$ok" = y ] || [ "$ok" = Y ] || { info "nothing deleted"; exit 0; }
  compose --profile tools down -v --remove-orphans
}

case "${1:-up}" in
  up)      shift || true; cmd_up "$@" ;;
  ports)   check_docker; ensure_env_files; check_ports; info "ports OK: every host port is unique and free" ;;
  status)  check_docker; compose ps -a ;;
  logs)    check_docker; shift; compose logs -f --tail 100 "$@" ;;
  stop)    check_docker; compose stop ;;
  down)    check_docker; compose --profile tools down --remove-orphans ;;
  reset)   check_docker; cmd_reset ;;
  -h|--help|help) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//' ;;
  *) die "unknown command: $1 (try ./run.sh help)" ;;
esac
