#!/usr/bin/env bash
# Nightly PostgreSQL backup helper for self-hosted Ohlad VM deployments.
set -euo pipefail
umask 077

BACKUP_DIR="${BACKUP_DIR:-./deploy/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
COMPOSE_FILE="${COMPOSE_FILE:-deploy/docker-compose.prod.yml}"
DB_USER="${POSTGRES_USER:-ohlad}"
DB_NAME="${POSTGRES_DB:-ohlad}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"

mkdir -p "${BACKUP_DIR}"
OUT_FILE="${BACKUP_DIR}/ohlad_${TIMESTAMP}.sql.gz"

echo "[ohlad-backup] Dumping ${DB_NAME} to ${OUT_FILE}..."
docker compose -f "${COMPOSE_FILE}" exec -T db pg_dump -U "${DB_USER}" "${DB_NAME}" | gzip > "${OUT_FILE}"
chmod 600 "${OUT_FILE}"

echo "[ohlad-backup] Pruning backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}" -name "ohlad_*.sql.gz" -type f -mtime +"${RETENTION_DAYS}" -delete
echo "[ohlad-backup] Backup completed successfully."
