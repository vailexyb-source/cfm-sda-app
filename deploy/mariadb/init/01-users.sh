#!/bin/bash
# Runs once, when the MariaDB data volume is first created.
# Creates the two application accounts described in Security §8:
#   cfm_app     - runtime account. Gets NO database-wide privileges here: each
#                 Alembic migration grants it table-level privileges (e.g. only
#                 INSERT + SELECT on audit_logs, no DELETE on finance tables).
#   cfm_migrate - schema changes, used only by Alembic during deployment. Holds
#                 GRANT OPTION so migrations can grant cfm_app its table rights.
set -euo pipefail

sql_escape() { printf "%s" "$1" | sed -e "s/\\\\/\\\\\\\\/g" -e "s/'/''/g"; }

db="$(sql_escape "${MARIADB_DATABASE}")"
app_user="$(sql_escape "${DB_USER}")"
app_pass="$(sql_escape "${DB_PASSWORD}")"
mig_user="$(sql_escape "${DB_MIGRATE_USER}")"
mig_pass="$(sql_escape "${DB_MIGRATE_PASSWORD}")"

docker_process_sql <<SQL
CREATE USER IF NOT EXISTS '${app_user}'@'%' IDENTIFIED BY '${app_pass}';

CREATE USER IF NOT EXISTS '${mig_user}'@'%' IDENTIFIED BY '${mig_pass}';
GRANT ALL PRIVILEGES ON \`${db}\`.* TO '${mig_user}'@'%' WITH GRANT OPTION;

FLUSH PRIVILEGES;
SQL
