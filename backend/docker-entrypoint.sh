#!/bin/sh
# Container start-up for the API.
#
# Database migrations are OFF by default. Set RUN_MIGRATIONS=1 only after the
# production database has been stamped at the baseline (see
# backend/docs/deployment.md). With it on, the container applies any pending
# Alembic migrations before starting; if a migration fails the container stops
# instead of serving against a half-migrated schema.
set -e

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  echo "Applying database migrations"
  MIGRATE_REMOTE=1 alembic upgrade head
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers
