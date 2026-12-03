#!/usr/bin/env bash
# Update and rollback test (project spec section 4) on the standalone stack (compose.yaml):
#   1. build both versions from their git tags (queue-resource-service/v<version>)
#   2. deploy FROM, add a patient to a queue through RabbitMQ
#   3. update to TO: check version, health, data kept, measure downtime
#   4. roll back to FROM: same checks
#
# Usage (from queue-resource-service/):  ./scripts/update-rollback.sh 1.0.0 1.1.0
# Leaves the stack running on FROM. Stop it with: docker compose down -v
set -euo pipefail

FROM=${1:?usage: $0 <from-version> <to-version>}
TO=${2:?usage: $0 <from-version> <to-version>}
cd "$(dirname "$0")/.."
REPO=$(git rev-parse --show-toplevel)
SERVICE_DIR=$(git rev-parse --show-prefix); SERVICE_DIR=${SERVICE_DIR%/}
BASE=http://localhost:8004
RABBIT_API=http://localhost:15674/api
IMAGE=clinilink/queue-resource-service

log() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
fail() { printf '\033[31mFAILED: %s\033[0m\n' "$*"; exit 1; }

build() {  # build <version>: image from the tagged sources, not the working tree
  local tag="queue-resource-service/v$1"
  git -C "$REPO" rev-parse -q --verify "refs/tags/$tag" >/dev/null || fail "git tag $tag not found"
  log "Building $IMAGE:$1 from tag $tag"
  git -C "$REPO" archive "$tag:$SERVICE_DIR" | docker build -q -t "$IMAGE:$1" - >/dev/null
}

deploy() {  # deploy <version>: recreate only the service container, the data stays
  QUEUE_SERVICE_VERSION=$1 docker compose up -d --no-build --wait queue-resource-service >/dev/null 2>&1 \
    || fail "version $1 did not become healthy (docker compose logs queue-resource-service)"
}

running_version() {
  curl -fs "$BASE/api/v1/queues/openapi.json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["info"]["version"])'
}

token() {  # unsigned dev token (the standalone stack runs with AUTH_ALLOW_UNVERIFIED=true)
  python3 -c 'import base64,json,sys
e = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
print(e({"alg": "none"}) + "." + e({"sub": sys.argv[1], "realm_access": {"roles": ["STAFF"]}}) + ".")' "$(uuid)"
}

uuid() { python3 -c 'import uuid; print(uuid.uuid4())'; }

waiting_count() {
  curl -fs -H "Authorization: Bearer $(token)" "$BASE/api/v1/queues/doctors/$DOCTOR?date=$DAY" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["waiting_count"])'
}

check() {  # check <expected version>
  local v; v=$(running_version)
  [ "$v" = "$1" ] || fail "expected version $1, running $v"
  curl -fs "$BASE/health/ready" | grep -q '"status":"UP"' || fail "not ready: $(curl -s "$BASE/health/ready")"
  [ "$(waiting_count)" = "1" ] || fail "queue data lost (waiting_count=$(waiting_count))"
  echo "version $v, ready, queue data kept"
}

switch() {  # switch <version>: deploy while polling, report how long the API was unreachable
  local stop=$(mktemp); local fails=$(mktemp)
  ( while [ ! -s "$stop" ]; do curl -fs -m 1 "$BASE/health/live" >/dev/null || echo x >>"$fails"; sleep 0.2; done ) &
  local poller=$! start=$(date +%s)
  deploy "$1"
  echo done >"$stop"; wait "$poller"
  echo "switched in $(( $(date +%s) - start ))s, ~$(awk "BEGIN{print $(wc -l <"$fails") * 0.2}")s without answer"
  rm -f "$stop" "$fails"
}

build "$FROM"
build "$TO"

log "Starting the stack on $FROM"
docker compose up -d --no-build --wait queue-db queue-rabbitmq queue-redis >/dev/null 2>&1
deploy "$FROM"

log "Booking an appointment through RabbitMQ"
DOCTOR=$(uuid); DAY=$(python3 -c 'import datetime; print(datetime.date.today())')
EVENT=$(mktemp)
python3 - "$(uuid)" "$(uuid)" "$(uuid)" "$DOCTOR" "$DAY" <<'EOF' >"$EVENT"
import json, sys
event_id, appointment, patient, doctor, day = sys.argv[1:]
body = {"event_id": event_id, "event_type": "AppointmentBooked", "aggregate_id": appointment,
        "aggregate_version": 1, "occurred_at": f"{day}T08:00:00Z",
        "payload": {"patient_id": patient, "doctor_id": doctor, "appointment_date": day, "start_time": "10:00"}}
print(json.dumps({"properties": {"content_type": "application/json", "delivery_mode": 2},
                  "routing_key": "appointment.booked", "payload": json.dumps(body), "payload_encoding": "string"}))
EOF
curl -fs -u clinilink:clinilink -H 'content-type: application/json' \
  -X POST "$RABBIT_API/exchanges/clinilink/clinilink.events/publish" -d @"$EVENT" | grep -q '"routed":true' \
  || fail "event not routed"
for _ in $(seq 1 25); do [ "$(waiting_count)" = "1" ] && break; sleep 0.2; done
check "$FROM"

log "Update $FROM -> $TO"
switch "$TO"
check "$TO"

log "Rollback $TO -> $FROM"
switch "$FROM"
check "$FROM"

log "Update and rollback OK"
