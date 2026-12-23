#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
  echo "Usage: restore.sh <backup-directory>" >&2
  exit 1
fi

BACKUP_PATH="$1"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-.env.production}"
PROJECT="${COMPOSE_PROJECT_NAME:-jobpilot-prod}"

if [ ! -f "${BACKUP_PATH}/database.dump" ] || [ ! -f "${BACKUP_PATH}/documents.tar.gz" ]; then
  echo "Backup directory must contain database.dump and documents.tar.gz." >&2
  exit 1
fi

if [ -f "${BACKUP_PATH}/SHA256SUMS" ]; then
  (cd "$BACKUP_PATH" && sha256sum -c SHA256SUMS)
fi
if [ ! -r "${BACKUP_PATH}/database.dump" ] || [ ! -r "${BACKUP_PATH}/documents.tar.gz" ]; then
  echo "Backup files must be readable by the restore user." >&2
  exit 1
fi

docker_compose() {
  if docker info >/dev/null 2>&1; then
    docker compose "$@"
  else
    sudo docker compose "$@"
  fi
}

docker_compose -p "$PROJECT" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" stop api worker scheduler backup monitor

set +e
docker_compose -p "$PROJECT" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T postgres \
  pg_restore \
    --username="${POSTGRES_USER}" \
    --dbname="${POSTGRES_DB}" \
    --clean \
    --if-exists \
    --no-owner \
    < "${BACKUP_PATH}/database.dump"
restore_status=$?
set -e
if [ "$restore_status" -gt 1 ]; then
  echo "pg_restore failed with status ${restore_status}." >&2
  exit "$restore_status"
fi

docker_compose -p "$PROJECT" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" run --rm --no-deps \
  -v "${BACKUP_PATH}:/restore:ro" \
  --entrypoint /bin/sh \
  api -c 'rm -rf /data/documents/* /data/documents/.[!.]* 2>/dev/null || true; tar -C /data/documents -xzf /restore/documents.tar.gz; chmod 700 /data/documents'

docker_compose -p "$PROJECT" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" start api worker scheduler backup monitor
docker_compose -p "$PROJECT" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" restart proxy

echo "Restore completed from ${BACKUP_PATH}"
