#!/bin/sh
set -eu

ROOT="$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

if docker info >/dev/null 2>&1; then
  COMPOSE="docker compose -p jobpilot-prod -f docker-compose.prod.yml --env-file .env.production"
else
  COMPOSE="sudo docker compose -p jobpilot-prod -f docker-compose.prod.yml --env-file .env.production"
fi

if [ -f .env.production ]; then
  POSTGRES_USER="${POSTGRES_USER:-$(grep '^POSTGRES_USER=' .env.production | cut -d= -f2-)}"
  POSTGRES_DB="${POSTGRES_DB:-$(grep '^POSTGRES_DB=' .env.production | cut -d= -f2-)}"
fi

MARKER="restore-probe-$(date -u +%Y%m%dT%H%M%SZ)"

$COMPOSE exec -T postgres psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -v ON_ERROR_STOP=1 \
  -c "CREATE TABLE IF NOT EXISTS restore_probe (id text primary key);" \
  -c "DELETE FROM restore_probe;" \
  -c "INSERT INTO restore_probe (id) VALUES ('${MARKER}');"

$COMPOSE exec -T backup /bin/sh /scripts/backup.sh

BACKUP_NAME="$($COMPOSE exec -T backup sh -c 'ls -1 /backups | grep -v incomplete | sort | tail -n 1' | tr -d '\r')"
HOST_BACKUP="$(mktemp -d)"
$COMPOSE cp "backup:/backups/${BACKUP_NAME}/." "$HOST_BACKUP"
if [ "$(id -u)" -ne 0 ]; then
  sudo chown -R "$(id -u):$(id -g)" "$HOST_BACKUP"
fi
chmod -R u+rwX "$HOST_BACKUP"

$COMPOSE exec -T postgres psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -v ON_ERROR_STOP=1 \
  -c "UPDATE restore_probe SET id = 'mutated-after-backup';"

export POSTGRES_USER POSTGRES_DB
/bin/sh infrastructure/scripts/restore.sh "$HOST_BACKUP"

RESTORED="$($COMPOSE exec -T postgres psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -tAc "SELECT id FROM restore_probe;" | tr -d '[:space:]')"
if [ "$RESTORED" != "$MARKER" ]; then
  echo "Restore test failed: expected ${MARKER}, got ${RESTORED}" >&2
  exit 1
fi

$COMPOSE exec -T postgres psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -c "DROP TABLE restore_probe;"
echo "Restore test passed for marker ${MARKER}"
