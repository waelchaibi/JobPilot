#!/bin/sh
set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
DOCUMENT_STORAGE_DIR="${DOCUMENT_STORAGE_DIR:-/data/documents}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TARGET="${BACKUP_DIR}/${STAMP}"
STAGING="${BACKUP_DIR}/.incomplete-${STAMP}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"

mkdir -p "$STAGING"
chmod 700 "$BACKUP_DIR" "$STAGING"

export PGPASSWORD="${POSTGRES_PASSWORD}"
pg_dump \
  --host="${POSTGRES_HOST:-postgres}" \
  --username="${POSTGRES_USER}" \
  --dbname="${POSTGRES_DB}" \
  --format=custom \
  --no-owner \
  --file="${STAGING}/database.dump"

if [ ! -s "${STAGING}/database.dump" ]; then
  echo "Database dump is empty." >&2
  rm -rf "$STAGING"
  exit 1
fi

if [ -d "$DOCUMENT_STORAGE_DIR" ]; then
  tar -C "$DOCUMENT_STORAGE_DIR" -czf "${STAGING}/documents.tar.gz" .
else
  tar -czf "${STAGING}/documents.tar.gz" --files-from /dev/null
fi

(
  cd "$STAGING"
  sha256sum database.dump documents.tar.gz > SHA256SUMS
)
chmod 600 "${STAGING}/database.dump" "${STAGING}/documents.tar.gz" "${STAGING}/SHA256SUMS"
mv "$STAGING" "$TARGET"

find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -mtime "+${RETENTION_DAYS}" -exec rm -rf {} +
find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -name '.incomplete-*' -mmin +30 -exec rm -rf {} +

echo "Backup written to ${TARGET}"
