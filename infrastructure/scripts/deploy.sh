#!/bin/sh
set -eu

ROOT="$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

if [ ! -f .env.production ]; then
  echo "Create .env.production from .env.production.example before deploying." >&2
  exit 1
fi

if grep -Eq 'change-me|replace-with' .env.production; then
  echo "Replace placeholder secrets in .env.production before deploying." >&2
  exit 1
fi

if docker info >/dev/null 2>&1; then
  docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
else
  sudo docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
fi

echo "Production stack started. Open https://localhost after DNS or hosts mapping is in place."
echo "Health: curl -k https://127.0.0.1/api/v1/health"
