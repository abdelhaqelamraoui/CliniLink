#!/bin/sh
set -e

# Apply database migrations before starting. With several replicas, set RUN_MIGRATIONS=false and
# run "alembic upgrade head" once instead.
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  echo "Applying database migrations..."
  alembic upgrade head
fi

exec "$@"
