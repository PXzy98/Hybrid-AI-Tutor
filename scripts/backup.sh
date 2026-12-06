#!/usr/bin/env bash
# Daily backup of a Compose deployment (task Q15; docs/OPERATIONS.md section 5): the database as a pg_dump
# custom-format file and the uploaded materials (the tutor-data volume) as a tar file, taken together while
# the api and the worker are paused for a few seconds, both checked before they are kept, and copies older
# than BACKUP_KEEP_DAYS removed. Run it from the repository folder, e.g. by cron:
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
stamp=$(date -u +%Y-%m-%dT%H%M%SZ)

umask 077
mkdir -p "$BACKUP_DIR"
# one run at a time (mkdir is atomic); a run killed with SIGKILL leaves the folder: remove it by hand
lock="$BACKUP_DIR/.lock"
mkdir "$lock" 2>/dev/null || { echo "another backup is running (or remove $lock)" >&2; exit 1; }
# each run writes into its own folder; the pair is moved into place only when both files are checked
work=$(mktemp -d "$BACKUP_DIR/.partial-$stamp-XXXXXX")
paused=
cleanup() {
  [ -z "$paused" ] || "${COMPOSE[@]}" unpause api worker
  rm -rf "$work"
  rmdir "$lock"
}
trap cleanup EXIT
db="db-$stamp.dump"
files="files-$stamp.tar.gz"
[ ! -e "$BACKUP_DIR/$db" ] && [ ! -e "$BACKUP_DIR/$files" ] || { echo "$db already exists" >&2; exit 1; }

# api and worker are paused (not stopped) while both are taken, so a material deleted or added meanwhile
# cannot leave a database row without its file or the other way round; requests wait a few seconds
"${COMPOSE[@]}" pause api worker
paused=1
"${COMPOSE[@]}" exec -T db pg_dump -U "$DB_USER" -d tutor -Fc > "$work/$db"
# the uploaded materials and the indexes (the indexes could be rebuilt; the materials could not), read by a
# one-off container on the same volume because the paused api cannot run a command
"${COMPOSE[@]}" run --rm --no-deps -T --entrypoint tar api -czf - -C /app/var . > "$work/$files"
"${COMPOSE[@]}" unpause api worker
paused=

# a dump that pg_restore cannot list, or an archive that gzip cannot read, is not kept
tables=$("${COMPOSE[@]}" exec -T db pg_restore --list < "$work/$db" | grep -c " TABLE DATA ")
gzip -t "$work/$files"
mv "$work/$db" "$work/$files" "$BACKUP_DIR/"

find "$BACKUP_DIR" -maxdepth 1 \( -name 'db-*.dump' -o -name 'files-*.tar.gz' \) -mtime +"$KEEP_DAYS" -delete
size() { du -h "$BACKUP_DIR/$1" | cut -f1; }
echo "$(date -u +%FT%TZ) backup done: $db ($tables tables, $(size "$db")), $files ($(size "$files"))"
