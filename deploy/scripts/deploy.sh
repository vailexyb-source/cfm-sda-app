#!/usr/bin/env bash
# Installs a tagged release and makes it live (Deployment Guide §4).
#
#   sudo /opt/cfm/current/deploy/scripts/deploy.sh v1.2.0
#
# For the first installation run it from a checkout of the repository instead:
#   sudo ./deploy/scripts/deploy.sh v1.0.0
#
# Steps: clone the tag → backend deps (uv, as locked) → frontend build → backup → migrations
# → switch /opt/cfm/current → restart → health check → keep the last three releases.
# Stops at the first failure. A failure before the migrations leaves the running version
# untouched; a failed migration needs the rollback in Deployment Guide §4.1.
set -euo pipefail
umask 022

# shellcheck source=deploy/scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"

RELEASES=/opt/cfm/releases
CURRENT=/opt/cfm/current
KEEP_RELEASES=3
HEALTH_URL=http://127.0.0.1:8000/api/v1/health

version="${1:-}"
[[ ${version} =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9.]+)?$ ]] \
    || die "usage: $0 vMAJOR.MINOR.PATCH   (a git tag that passed CI)"
require_root
load_env
require_env CFM_REPO_URL DB_MIGRATE_PASSWORD
release="${RELEASES}/${version}"
[[ ! -e ${release} ]] || die "${release} already exists; to redeploy it, switch ${CURRENT} by hand (§4.1)"
previous="$(readlink -f "${CURRENT}" 2>/dev/null || true)"

# Until the new release is live, a failure removes its half-built folder.
cleanup_release=1
on_exit() {
    local status=$?
    if [[ ${status} -ne 0 && ${cleanup_release} -eq 1 && -d ${release} ]]; then
        log "removing incomplete ${release}"
        rm -rf -- "${release}"
    fi
}
trap on_exit EXIT

log "1/7 fetching ${version}"
git clone --quiet --depth 1 --branch "${version}" -c advice.detachedHead=false \
    "${CFM_REPO_URL}" "${release}"

log "2/7 backend dependencies"
# System Python only (no uv-managed interpreter under /root), and copies rather than links
# into root's uv cache, so the cfm user can run the virtual environment.
(cd "${release}/backend" \
    && UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy \
        uv sync --frozen --no-dev --compile-bytecode --python python3.12)

log "3/7 frontend build"
(cd "${release}/frontend" && npm ci --no-audit --no-fund && npm run build)

if systemctl cat cfm-backup.service >/dev/null 2>&1; then
    log "4/7 backup before migrating"
    systemctl start cfm-backup.service
else
    log "4/7 backup skipped: cfm-backup.service not installed yet (first installation)"
fi

log "5/7 database migrations"
# From here on the database may already be changed: keep the release folder for diagnosis.
cleanup_release=0
if ! (cd "${release}/backend" && .venv/bin/alembic upgrade head); then
    die "migration failed; the previous version is still live. Restore the backup from step 4
before starting it again if the migration changed the database (Deployment Guide §4.1)."
fi

log "6/7 going live"
ln -sfn "${release}" "${CURRENT}.new"
mv -T "${CURRENT}.new" "${CURRENT}"
mapfile -t services < <(enabled_app_services)
if [[ ${#services[@]} -gt 0 ]]; then
    systemctl restart "${services[@]}"
fi
if systemctl is-active --quiet nginx; then
    systemctl reload nginx
fi

if [[ " ${services[*]} " == *" cfm-api "* ]]; then
    log "7/7 health check"
    for _ in $(seq 1 30); do
        if curl -fsS --max-time 2 "${HEALTH_URL}" >/dev/null 2>&1; then
            break
        fi
        sleep 1
    done
    curl -fsS --max-time 2 "${HEALTH_URL}" >/dev/null \
        || die "API not healthy after the switch: see journalctl -u cfm-api. Previous release: ${previous:-none}"
else
    log "7/7 health check skipped: cfm-api is not enabled yet (first installation, §3.5)"
fi

# Installed copies of unit files and the proxy snippet are not replaced automatically.
for pair in \
    "deploy/systemd/cfm-api.service:/etc/systemd/system/cfm-api.service" \
    "deploy/systemd/cfm-scheduler.service:/etc/systemd/system/cfm-scheduler.service" \
    "deploy/systemd/cfm-backup.service:/etc/systemd/system/cfm-backup.service" \
    "deploy/systemd/cfm-backup.timer:/etc/systemd/system/cfm-backup.timer" \
    "deploy/nginx/cfm-proxy.conf:/etc/nginx/snippets/cfm-proxy.conf"; do
    src="${release}/${pair%%:*}"
    dst="${pair#*:}"
    if [[ -e ${dst} ]] && ! cmp -s "${src}" "${dst}"; then
        log "NOTE: ${dst} differs from this release's ${pair%%:*}; review and copy it"
    fi
done

# Keep the newest releases, and never the live or the previous one.
mapfile -t old < <(find "${RELEASES}" -mindepth 1 -maxdepth 1 -type d -printf '%T@ %p\n' \
    | sort -rn | tail -n +$((KEEP_RELEASES + 1)) | cut -d' ' -f2-)
for dir in "${old[@]}"; do
    if [[ ${dir} != "${release}" && ${dir} != "${previous}" ]]; then
        log "removing old release ${dir}"
        rm -rf -- "${dir}"
    fi
done

log "done: ${version} is live (previous: ${previous:-none})"
