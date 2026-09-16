#!/usr/bin/env bash
# Nightly SQLite backup + optional off-server sync (Oracle ARM64)
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/autoshorts}"
BACKUP_DIR="${BACKUP_DIR:-$APP_DIR/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

cd "$APP_DIR"

# Safe online SQLite backup inside the web container (or local python)
if command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -q '^autoshorts_web$'; then
  docker exec autoshorts_web python -m app.cli backup-db --dest /app/data/backups
  mkdir -p "$BACKUP_DIR"
  cp -n "$APP_DIR"/data/backups/autoshorts_*.db "$BACKUP_DIR"/ || true
else
  python3 -m app.cli backup-db --dest "$BACKUP_DIR"
fi

# Optional off-server copy via rclone (e.g. BACKUP_RCLONE_REMOTE="gdrive:autoshorts-backups")
if [ -n "${BACKUP_RCLONE_REMOTE:-}" ] && command -v rclone >/dev/null 2>&1; then
  rclone copy "$BACKUP_DIR" "$BACKUP_RCLONE_REMOTE" --max-age 24h
fi

# Prune old local backups
find "$BACKUP_DIR" -name "autoshorts_*.db" -type f -mtime +"$RETENTION_DAYS" -delete
echo "[Backup] Completed at $(date -u +%Y-%m-%dT%H:%M:%SZ)"
