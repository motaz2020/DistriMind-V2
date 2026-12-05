#!/usr/bin/env sh
# Container entrypoint.
#
# The backend service runs Alembic migrations on boot when RUN_MIGRATIONS=true.
# Workers and beat leave it false so migrations run exactly once per deployment.
set -e

if [ "${RUN_MIGRATIONS:-false}" = "true" ]; then
  echo "[entrypoint] applying database migrations..."
  alembic upgrade head
fi

if [ "${RUN_SEED:-false}" = "true" ]; then
  echo "[entrypoint] seeding synthetic demo data..."
  python -m scripts.seed
fi

exec "$@"
