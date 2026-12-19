#!/usr/bin/env bash
# Encrypted backup of the database and the uploads (Deployment Guide §6.1). Run by
# cfm-backup.service (daily timer, and by deploy.sh before migrations). Runs as root.
#
# Writes three files per run to ${BACKUP_DIR}/daily, named cfm-<UTC time>.<part>.age:
#   db.sql.gz       mariadb-dump of the cfm database, as the read-only cfm_backup account
#   grants.sql      the cfm_app grants (mariadb-dump leaves them out); needed on a new server
#   uploads.tar.gz  the uploads folder
# Each is encrypted with age to the public keys in ${BACKUP_AGE_RECIPIENTS_FILE}. The
# matching private key is kept off the server (by the Treasurer, decision D9), so a copy of this
# folder is useless to whoever takes it.
#
# Retention (Database Design §8): the first backup of each month is also linked into
# monthly/, the first of each year into yearly/. daily/ keeps 30 days, monthly/ about a
# year, yearly/ 10 years.
set -euo pipefail
umask 077

# shellcheck source=deploy/scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"

require_root
load_env
require_env DB_NAME DB_USER DB_BACKUP_USER DB_BACKUP_PASSWORD BACKUP_DIR \
    BACKUP_AGE_RECIPIENTS_FILE UPLOAD_DIR
app_host="${DB_APP_HOST:-localhost}"
[[ -s ${BACKUP_AGE_RECIPIENTS_FILE} ]] || die "no age public keys in ${BACKUP_AGE_RECIPIENTS_FILE}"

stamp="$(date -u +%Y-%m-%dT%H%M%SZ)"
daily="${BACKUP_DIR}/daily"
mkdir -p "${daily}" "${BACKUP_DIR}/monthly" "${BACKUP_DIR}/yearly"

work="$(mktemp -d -p "${BACKUP_DIR}" .work.XXXXXX)"
trap 'rm -rf -- "${work}"' EXIT

encrypt() { age --encrypt --recipients-file "${BACKUP_AGE_RECIPIENTS_FILE}"; }

# Each part is written under a temporary name and renamed only when complete, so a file
# without the .part suffix is always a whole backup.
part() { printf '%s/cfm-%s.%s.age' "${daily}" "${stamp}" "$1"; }

log "database dump of ${DB_NAME}"
options="$(mariadb_options_file "${work}" "${DB_BACKUP_USER}" "${DB_BACKUP_PASSWORD}")"
mariadb-dump --defaults-extra-file="${options}" \
    --single-transaction --routines --triggers --events --hex-blob \
    --master-data=2 --default-character-set=utf8mb4 "${DB_NAME}" \
    | gzip -6 | encrypt > "$(part db.sql.gz).part"
mv "$(part db.sql.gz).part" "$(part db.sql.gz)"

log "grants of ${DB_USER}@${app_host}"
# SHOW GRANTS needs the mysql schema, which cfm_backup cannot read: use root's socket login.
mariadb --batch --skip-column-names \
    --execute="SHOW GRANTS FOR '${DB_USER//\'/\'\'}'@'${app_host//\'/\'\'}'" \
    | sed 's/$/;/' | encrypt > "$(part grants.sql).part"
mv "$(part grants.sql).part" "$(part grants.sql)"

log "uploads from ${UPLOAD_DIR}"
mkdir -p "${UPLOAD_DIR}"
tar --create --gzip --directory "$(dirname "${UPLOAD_DIR}")" "$(basename "${UPLOAD_DIR}")" \
    | encrypt > "$(part uploads.tar.gz).part"
mv "$(part uploads.tar.gz).part" "$(part uploads.tar.gz)"

# Monthly and yearly copies are hard links: no extra space until the daily copy is pruned.
keep_copy() {
    local tier="$1" period="$2" file
    if ! compgen -G "${BACKUP_DIR}/${tier}/cfm-${period}*" >/dev/null; then
        log "keeping this backup as the ${tier} backup for ${period}"
        for file in "${daily}/cfm-${stamp}".*.age; do
            ln "${file}" "${BACKUP_DIR}/${tier}/"
        done
    fi
}
keep_copy monthly "${stamp:0:7}"
keep_copy yearly "${stamp:0:4}"

prune() {
    local tier="$1" days="$2"
    find "${BACKUP_DIR}/${tier}" -maxdepth 1 -type f -name 'cfm-*' -mtime "+${days}" \
        -print -delete
}
prune daily 30
prune monthly 370
prune yearly 3660
# Leftovers of runs that failed part-way.
find "${daily}" -maxdepth 1 -type f -name '*.part' -mmin +60 -print -delete

touch "${BACKUP_DIR}/last-success"
log "backup cfm-${stamp} complete: $(du -ch "${daily}/cfm-${stamp}".*.age | tail -n 1 | cut -f1)"
