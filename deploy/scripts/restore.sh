#!/usr/bin/env bash
# Restores a backup made by backup.sh (Deployment Guide §6.2). Runs as root.
#
#   sudo restore.sh --identity /path/to/age-key.txt /var/backups/cfm/daily/cfm-2026-12-07T230000Z
#   sudo restore.sh --identity key.txt --grants  <backup>    # new server: also apply cfm_app grants
#
# <backup> is the common start of the three files (any one of the files also works). The
# age identity (private key) is brought to the server only for the restore: delete it after.
#
# Steps: decrypt and check everything first → confirm → stop the app → best-effort backup of
# the current state → replace the database → (with --grants) apply the saved grants →
# replace the uploads (the old folder is kept beside it) → start the app again.
set -euo pipefail
umask 077

# shellcheck source=deploy/scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"

usage() { die "usage: $0 --identity KEYFILE [--grants] [--yes] BACKUP"; }

identity="" apply_grants=0 assume_yes=0 backup=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --identity) identity="${2:-}"; shift 2 || usage ;;
        --grants) apply_grants=1; shift ;;
        --yes) assume_yes=1; shift ;;
        -*) usage ;;
        *) [[ -z ${backup} ]] || usage; backup="$1"; shift ;;
    esac
done
[[ -n ${identity} && -n ${backup} ]] || usage
[[ -r ${identity} ]] || die "cannot read identity file ${identity}"

require_root
load_env
require_env DB_NAME DB_USER BACKUP_DIR UPLOAD_DIR
[[ ${DB_NAME} =~ ^[A-Za-z0-9_]+$ ]] || die "unexpected DB_NAME ${DB_NAME}"

# Accept either the common prefix or one of the files.
prefix="${backup%.age}"
prefix="${prefix%.db.sql.gz}"
prefix="${prefix%.grants.sql}"
prefix="${prefix%.uploads.tar.gz}"
db_file="${prefix}.db.sql.gz.age"
grants_file="${prefix}.grants.sql.age"
uploads_file="${prefix}.uploads.tar.gz.age"
[[ -r ${db_file} ]] || die "missing ${db_file}"
[[ ${apply_grants} -eq 0 || -r ${grants_file} ]] || die "missing ${grants_file}"

work="$(mktemp -d -p "${BACKUP_DIR}" .restore.XXXXXX)"
trap 'rm -rf -- "${work}"' EXIT

decrypt() { age --decrypt --identity "${identity}" "$1"; }

log "decrypting and checking ${db_file}"
decrypt "${db_file}" | gunzip > "${work}/db.sql"
tail -n 1 "${work}/db.sql" | grep -q '^-- Dump completed' \
    || die "the dump is incomplete (no 'Dump completed' line); choose another backup"
if [[ ${apply_grants} -eq 1 ]]; then
    # The USAGE line would reset the account's password to the one on the old server, so it
    # is left out: the account and its new password come from Deployment Guide §3.3.
    decrypt "${grants_file}" > "${work}/grants.all.sql"
    grep -v '^GRANT USAGE ON \*\.\* TO ' "${work}/grants.all.sql" > "${work}/grants.sql" || true
fi
has_uploads=0
if [[ -r ${uploads_file} ]]; then
    decrypt "${uploads_file}" > "${work}/uploads.tar.gz"
    gzip --test "${work}/uploads.tar.gz"
    has_uploads=1
else
    log "WARNING: no uploads file ${uploads_file}; the uploads folder is left as it is"
fi

if [[ ${assume_yes} -eq 0 ]]; then
    printf 'This REPLACES database "%s"%s with %s.\nType the database name to continue: ' \
        "${DB_NAME}" "$([[ ${has_uploads} -eq 1 ]] && printf ' and %s' "${UPLOAD_DIR}")" \
        "$(basename "${prefix}")"
    read -r answer
    [[ ${answer} == "${DB_NAME}" ]] || die "cancelled"
fi

mapfile -t running < <(for unit in cfm-api cfm-scheduler; do
    systemctl is-active --quiet "${unit}" && printf '%s\n' "${unit}"
done)
if [[ ${#running[@]} -gt 0 ]]; then
    log "stopping ${running[*]}"
    systemctl stop "${running[@]}"
fi

if systemctl cat cfm-backup.service >/dev/null 2>&1; then
    log "backing up the current state first (failure here does not stop the restore)"
    systemctl start cfm-backup.service || log "WARNING: backup of the current state failed"
fi

log "replacing database ${DB_NAME}"
# Table-level grants live in MariaDB's own grant tables and survive DROP DATABASE.
mariadb --execute="DROP DATABASE IF EXISTS \`${DB_NAME}\`;
    CREATE DATABASE \`${DB_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mariadb "${DB_NAME}" < "${work}/db.sql"

if [[ ${apply_grants} -eq 1 ]]; then
    log "applying the saved grants of ${DB_USER}"
    mariadb < "${work}/grants.sql"
fi

if [[ ${has_uploads} -eq 1 ]]; then
    kept="${UPLOAD_DIR}.before-restore-$(date -u +%Y%m%dT%H%M%SZ)"
    log "replacing uploads (previous folder kept as ${kept})"
    if [[ -e ${UPLOAD_DIR} ]]; then
        mv -T "${UPLOAD_DIR}" "${kept}"
    fi
    tar --extract --gzip --file "${work}/uploads.tar.gz" --directory "$(dirname "${UPLOAD_DIR}")"
    chown -R cfm:cfm "${UPLOAD_DIR}"
    chmod 750 "${UPLOAD_DIR}"
fi

if [[ ${#running[@]} -gt 0 ]]; then
    log "starting ${running[*]}"
    systemctl start "${running[@]}"
fi
log "restore complete. Compare report totals with the last printed Taarifa ya Mwezi."
