# Shared helpers for the CFM server scripts. Sourced, not run.
# shellcheck shell=bash

CFM_ENV_FILE="${CFM_ENV_FILE:-/etc/cfm/cfm.env}"

log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

require_root() {
    [[ ${EUID} -eq 0 ]] || die "run as root (sudo)"
}

# Exports every KEY=value line of the settings file without running it as shell code, so a
# secret containing $, ` or spaces is taken literally. Matches what systemd's EnvironmentFile
# accepts: whole-line comments, blank lines, optional surrounding quotes around the value.
load_env() {
    local file="${1:-$CFM_ENV_FILE}" line key value
    [[ -r ${file} ]] || die "cannot read ${file}"
    while IFS= read -r line || [[ -n ${line} ]]; do
        line="${line%$'\r'}"
        [[ ${line} =~ ^[[:space:]]*(#|$) ]] && continue
        [[ ${line} =~ ^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]] || continue
        key="${BASH_REMATCH[1]}"
        value="${BASH_REMATCH[2]}"
        if [[ ${value} =~ ^\"(.*)\"$ || ${value} =~ ^\'(.*)\'$ ]]; then
            value="${BASH_REMATCH[1]}"
        fi
        export "${key}=${value}"
    done < "${file}"
}

# Fails with a clear message when a setting the script needs is missing.
require_env() {
    local name
    for name in "$@"; do
        [[ -n ${!name:-} ]] || die "${name} is not set in ${CFM_ENV_FILE}"
    done
}

# Writes a MariaDB client options file holding a password, so the password never appears in
# the process list. Prints the file's path; the caller deletes it.
mariadb_options_file() {
    local dir="$1" user="$2" password="$3" file
    file="$(mktemp -p "${dir}" my.XXXXXX.cnf)"
    chmod 600 "${file}"
    # Option files treat \ and " specially inside double quotes; escape both.
    password="${password//\\/\\\\}"
    password="${password//\"/\\\"}"
    printf '[client]\nuser="%s"\npassword="%s"\n' "${user}" "${password}" > "${file}"
    printf '%s' "${file}"
}

# The app's services that are installed and enabled on this server.
enabled_app_services() {
    local unit
    for unit in cfm-api cfm-scheduler; do
        if systemctl is-enabled --quiet "${unit}" 2>/dev/null; then
            printf '%s\n' "${unit}"
        fi
    done
}
