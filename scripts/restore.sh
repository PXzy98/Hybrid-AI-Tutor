#!/usr/bin/env bash
# Restore a backup of scripts/backup.sh into the running Compose deployment (task Q15; docs/OPERATIONS.md
# section 5). Everything in the database is replaced by the dump; with a files archive, the tutor-data volume
# too. The api and the worker are stopped meanwhile and started again at the end.
#
#   scripts/restore.sh /var/backups/tutor/db-2026-12-05T0315Z.dump [/var/backups/tutor/files-2026-12-05T0315Z.tar.gz]
#
# Settings (environment): COMPOSE_FILES (the production files), DB_USER (tutor). Asks before it starts unless
# RESTORE_YES=1. The database must use the same SETTINGS_ENCRYPTION_KEY as the one backed up, or stored API keys
# cannot be read.
set -euo pipefail

db=${1:?usage: scripts/restore.sh DB_DUMP [FILES_TAR_GZ]}
files=${2:-}
read -r -a COMPOSE <<< "docker compose ${COMPOSE_FILES:--f docker-compose.yml -f docker-compose.prod.yml}"
DB_USER=${DB_USER:-tutor}

[ -r "$db" ] || { echo "cannot read $db" >&2; exit 1; }
[ -z "$files" ] || gzip -t "$files"
"${COMPOSE[@]}" exec -T db pg_restore --list < "$db" > /dev/null

if [ "${RESTORE_YES:-}" != 1 ]; then
  read -r -p "Replace the database${files:+ and the uploaded files} with $(basename "$db")? [y/N] " answer
  [ "$answer" = y ] || { echo "nothing changed"; exit 1; }
fi

"${COMPOSE[@]}" stop api worker
# one transaction: a dump that fails half-way leaves the database as it was
"${COMPOSE[@]}" exec -T db pg_restore -U "$DB_USER" -d tutor --clean --if-exists --no-owner \
  --single-transaction --exit-on-error < "$db"
if [ -n "$files" ]; then
  "${COMPOSE[@]}" run --rm --no-deps -T --entrypoint sh api \
    -c 'find /app/var -mindepth 1 -delete && tar -xzf - -C /app/var' < "$files"
fi
"${COMPOSE[@]}" start api worker
for _ in $(seq 1 60); do
  if "${COMPOSE[@]}" ps api | grep -q "(healthy)"; then
    echo "restore done: $(basename "$db")${files:+ and $(basename "$files")}; the api is healthy"
    exit 0
  fi
  sleep 5
done
echo "restored, but the api is not healthy after 5 minutes: docker compose logs api" >&2
exit 1
