#!/usr/bin/env bash
# Daily backup of a Compose deployment (task Q15; docs/OPERATIONS.md section 5): the database as a pg_dump
# custom-format file and the uploaded materials (the tutor-data volume) as a tar file, both checked before they
# are kept, and copies older than BACKUP_KEEP_DAYS removed. Run it from the repository folder, e.g. by cron:
#
#   15 3 * * *  cd /opt/tutor && scripts/backup.sh >> /var/log/tutor-backup.log 2>&1
#
# Settings (environment): BACKUP_DIR (default /var/backups/tutor), BACKUP_KEEP_DAYS (14), COMPOSE_FILES (the
# production files), DB_USER (tutor). The files hold course material and pseudonymous learner data: they are
# readable by the backup's owner only; copy them off the host encrypted (OPERATIONS.md).
set -euo pipefail

BACKUP_DIR=${BACKUP_DIR:-/var/backups/tutor}
KEEP_DAYS=${BACKUP_KEEP_DAYS:-14}
read -r -a COMPOSE <<< "docker compose ${COMPOSE_FILES:--f docker-compose.yml -f docker-compose.prod.yml}"
DB_USER=${DB_USER:-tutor}
stamp=$(date -u +%Y-%m-%dT%H%MZ)

umask 077
mkdir -p "$BACKUP_DIR"
db="$BACKUP_DIR/db-$stamp.dump"
files="$BACKUP_DIR/files-$stamp.tar.gz"
trap 'rm -f "$db.part" "$files.part"' EXIT

# the database: a consistent snapshot while the app runs
"${COMPOSE[@]}" exec -T db pg_dump -U "$DB_USER" -d tutor -Fc > "$db.part"
# a dump that pg_restore cannot list is not kept
tables=$("${COMPOSE[@]}" exec -T db pg_restore --list < "$db.part" | grep -c " TABLE DATA ")
mv "$db.part" "$db"

# the uploaded materials and the indexes (the indexes could be rebuilt; the materials could not)
"${COMPOSE[@]}" exec -T api tar -czf - -C /app/var . > "$files.part"
gzip -t "$files.part"
mv "$files.part" "$files"

find "$BACKUP_DIR" -maxdepth 1 \( -name 'db-*.dump' -o -name 'files-*.tar.gz' \) -mtime +"$KEEP_DAYS" -delete
echo "$(date -u +%FT%TZ) backup done: $(basename "$db") ($tables tables, $(du -h "$db" | cut -f1)), $(basename "$files") ($(du -h "$files" | cut -f1))"
