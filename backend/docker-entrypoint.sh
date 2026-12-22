#!/bin/sh
set -eu

attempt=1
until alembic upgrade head; do
  if [ "$attempt" -ge 30 ]; then
    echo "Database migrations failed after ${attempt} attempts." >&2
    exit 1
  fi
  echo "Database is not ready for migrations (attempt ${attempt}). Retrying..." >&2
  attempt=$((attempt + 1))
  sleep 2
done

exec uvicorn app.main:app --host "${API_HOST:-0.0.0.0}" --port "${API_PORT:-8000}"
