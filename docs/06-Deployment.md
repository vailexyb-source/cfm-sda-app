# CFM App — Deployment and Installation Guide

| Item | Value |
|---|---|
| Version | 1.0 (Draft) |
| Method | **Native installation** on one server: packages from apt, services run by **systemd**. No Docker. |
| Target OS | Ubuntu Server 24.04 LTS (or newer LTS) |
| Related | [02-System-Design.md](02-System-Design.md) §8, [03-Security.md](03-Security.md) §8–9, [05-Technology-Stack.md](05-Technology-Stack.md) §4 |

> **Status:** the scripts and unit files named here (`deploy/…`) are still to be written. The repository currently holds Docker files from an earlier plan, which this guide replaces (see [PROJECT-STATUS.md](PROJECT-STATUS.md)).
>
> **Until gap G12 is fixed,** the migrations grant to `'cfm_app'@'%'`. On a development machine, create `cfm_app` and `cfm_migrate` with host `'%'` instead of `'localhost'` in §3.3 (MariaDB still listens on 127.0.0.1 only). Do not install a server before G12 is fixed.

---

## 1. What runs on the server

```mermaid
flowchart LR
    U((Users)) -- HTTPS :443 --> N["Nginx<br/>TLS, security headers,<br/>rate limits"]
    N -- "/ (static files)" --> F["/opt/cfm/current/frontend/dist"]
    N -- "/api → 127.0.0.1:8000" --> A["cfm-api.service<br/>Gunicorn + Uvicorn workers"]
    A --> D[("MariaDB 11.8<br/>127.0.0.1:3306")]
    A --> UP[("/var/lib/cfm/uploads")]
    S["cfm-scheduler.service<br/>APScheduler jobs"] --> D
    T["cfm-backup.timer<br/>02:00 daily"] --> BK[("/var/backups/cfm<br/>+ off-site copy")]
```

| Component | Installed from | Runs as | Listens on |
|---|---|---|---|
| Nginx (stable) | Ubuntu apt | `www-data` | 0.0.0.0:80, 0.0.0.0:443 |
| MariaDB 11.8 LTS | **MariaDB's own apt repository** (Ubuntu 24.04 ships only 10.11) | `mysql` | 127.0.0.1:3306 only |
| CFM API (FastAPI under Gunicorn) | Release folder + Python virtual environment | system user `cfm` | 127.0.0.1:8000 only |
| CFM scheduler (APScheduler) | Same release folder | system user `cfm` | — |
| Python 3.12 | Ubuntu apt (default on 24.04) | — | — |
| uv | Official installer, system-wide | — | — |
| Node.js 22 LTS | NodeSource apt repository | — (build time only) | — |
| certbot | Ubuntu apt | root (timer) | — |
| WeasyPrint system libraries | Ubuntu apt (`libpango-1.0-0`, `libpangoft2-1.0-0`, `libharfbuzz-subset0`, fonts) | — | — |
| age | Ubuntu apt | root (backup job) | — |

Only ports 22 (SSH), 80 and 443 are open in the firewall. MariaDB and the API are never reachable from outside the server.

---

## 2. Server layout

| Path | Owner / mode | Contents |
|---|---|---|
| `/opt/cfm/releases/<version>/` | `root:root` 755 | One folder per release: `backend/` (with its `.venv`), `frontend/dist/`, `deploy/` |
| `/opt/cfm/current` | symlink | Points to the live release. Switching it is how a release goes live or is rolled back |
| `/etc/cfm/cfm.env` | `root:cfm` 640 | Production settings and secrets (the `.env` of this server) |
| `/var/lib/cfm/uploads/` | `cfm:cfm` 750 | Attachments and photos (outside the web root) |
| `/var/backups/cfm/` | `root:root` 700 | Encrypted database dumps and upload archives |
| `/etc/nginx/sites-available/cfm.conf` | `root:root` 644 | Nginx site (from `deploy/nginx/cfm.conf`) |
| `/etc/systemd/system/cfm-*.service`, `cfm-backup.timer` | `root:root` 644 | Service units (from `deploy/systemd/`) |
| `/etc/mysql/mariadb.conf.d/90-cfm.cnf` | `root:root` 644 | MariaDB settings (from `deploy/mariadb/cfm.cnf`) |
| Logs | journald; `/var/log/nginx/` | `journalctl -u cfm-api`, `journalctl -u cfm-scheduler` |

The release folders are read-only for the `cfm` user: the running app can write only to `/var/lib/cfm`.

---

## 3. First installation

Run as an administrator with `sudo`. Values in `<…>` are chosen at install time.

### 3.1 Base system
1. Ubuntu Server 24.04 LTS, timezone UTC (`timedatectl set-timezone UTC`), NTP on (`timedatectl set-ntp true`).
2. Automatic security updates: `apt install unattended-upgrades`.
3. SSH: key-only login, no root login; `apt install fail2ban`.
4. Firewall:
   ```bash
   ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw enable
   ```
5. System user with no login shell:
   ```bash
   useradd --system --home /opt/cfm --shell /usr/sbin/nologin cfm
   mkdir -p /opt/cfm/releases /etc/cfm /var/lib/cfm/uploads /var/backups/cfm
   chown -R cfm:cfm /var/lib/cfm && chmod 750 /var/lib/cfm /var/lib/cfm/uploads
   chmod 700 /var/backups/cfm
   ```

### 3.2 Software
```bash
# MariaDB 11.8 LTS from MariaDB's repository (see mariadb.org/download → "Repositories")
apt install mariadb-server mariadb-client

# Web server, TLS, Python, PDF libraries, backup encryption
apt install nginx certbot python3-certbot-nginx python3.12 python3.12-venv \
            libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core age git

# uv (Python package manager) for all users
curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh

# Node.js 22 LTS, only to build the frontend (see nodesource.com)
apt install nodejs
```

### 3.3 Database
1. Harden: `mariadb-secure-installation` (root keeps unix-socket login; remove anonymous users and the test database).
2. Copy `deploy/mariadb/cfm.cnf` to `/etc/mysql/mariadb.conf.d/90-cfm.cnf`. It sets `bind-address = 127.0.0.1`, utf8mb4, UTC, `local_infile = 0` and binary logs (7-day retention). Then `systemctl restart mariadb`.
3. Create the database and the three accounts (Security §8). Run `sudo mariadb` and enter:
   ```sql
   CREATE DATABASE cfm CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

   -- Runtime account: no database-wide rights. Each migration grants it table-level
   -- rights (append-only audit log, no DELETE on business and finance tables).
   CREATE USER 'cfm_app'@'localhost' IDENTIFIED BY '<app password>';

   -- Schema changes; used only while deploying. GRANT OPTION lets migrations grant cfm_app.
   CREATE USER 'cfm_migrate'@'localhost' IDENTIFIED BY '<migrate password>';
   GRANT ALL PRIVILEGES ON cfm.* TO 'cfm_migrate'@'localhost' WITH GRANT OPTION;

   -- Backups only.
   CREATE USER 'cfm_backup'@'localhost' IDENTIFIED BY '<backup password>';
   GRANT SELECT, SHOW VIEW, TRIGGER, LOCK TABLES, EVENT ON cfm.* TO 'cfm_backup'@'localhost';
   GRANT RELOAD, BINLOG MONITOR ON *.* TO 'cfm_backup'@'localhost';
   ```

### 3.4 Settings file
Create `/etc/cfm/cfm.env` from `.env.example` (`chown root:cfm`, `chmod 640`) and set at least:

| Setting | Production value |
|---|---|
| `APP_ENV` | `production` |
| `APP_BASE_URL` | `https://<domain>` |
| `CFM_DOMAIN` | `<domain>` |
| `DB_HOST` / `DB_PORT` | `127.0.0.1` / `3306` |
| `DB_PASSWORD`, `DB_MIGRATE_PASSWORD` | the passwords from §3.3 |
| `JWT_SECRET` | `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `ENCRYPTION_KEY` | `python3 -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"` |
| `UPLOAD_DIR` | `/var/lib/cfm/uploads` |
| `BACKUP_DIR` / `BACKUP_PASSPHRASE` | `/var/backups/cfm` / see §6 |

Keep a sealed paper or password-manager copy of `ENCRYPTION_KEY`: without it, MFA secrets cannot be read after a restore.

### 3.5 First release
Follow §4 (steps 1–5) for the first version, then:
```bash
# Services
cp /opt/cfm/current/deploy/systemd/cfm-*.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now cfm-api cfm-scheduler cfm-backup.timer

# First administrator (prints a temporary password once)
cd /opt/cfm/current/backend
set -a; . /etc/cfm/cfm.env; set +a
.venv/bin/python -m app.cli create-admin --username admin --full-name "<name>"
```

### 3.6 Nginx and TLS
1. Copy `deploy/nginx/cfm.conf` to `/etc/nginx/sites-available/cfm.conf`, set the domain, link it into `sites-enabled`, remove the default site.
2. Certificate: `certbot --nginx -d <domain>` (renewal runs from certbot's own systemd timer).
3. `nginx -t && systemctl reload nginx`.

The site config serves `/opt/cfm/current/frontend/dist`, proxies `/api/` to `127.0.0.1:8000`, and adds the security headers and rate limits from Security §6.1.

---

## 4. Releasing a new version

Releases are git tags on commits that passed CI (for example `v1.2.0`). Downtime is a few seconds (service restart).

```bash
V=v1.2.0
R=/opt/cfm/releases/$V

# 1. Fetch the tagged code
git clone --depth 1 --branch $V https://github.com/<org>/cfm-sda-app.git $R

# 2. Backend dependencies, exactly as locked
cd $R/backend && uv sync --frozen --no-dev

# 3. Frontend build
cd $R/frontend && npm ci && npm run build

# 4. Back up before migrating
systemctl start cfm-backup.service

# 5. Database migrations (cfm_migrate account)
cd $R/backend && (set -a; . /etc/cfm/cfm.env; set +a; .venv/bin/alembic upgrade head)

# 6. Go live and restart
ln -sfn $R /opt/cfm/current
systemctl restart cfm-api cfm-scheduler && systemctl reload nginx

# 7. Check
curl -fsS https://<domain>/api/v1/health
```

`deploy/scripts/deploy.sh <version>` will run these steps in order and stop at the first failure.

### 4.1 Rolling back
- **No migration in the release:** point `/opt/cfm/current` back to the previous release folder and restart `cfm-api` and `cfm-scheduler`.
- **The release migrated the database:** stop `cfm-api` and `cfm-scheduler`, restore the backup taken in step 4 (§6.2), point `current` back, start the services. Entries made after the backup must be re-entered.

Keep the last three release folders; delete older ones.

---

## 5. Services (systemd)

| Unit | What it runs | Notes |
|---|---|---|
| `cfm-api.service` | `.venv/bin/gunicorn app.main:app -k uvicorn_worker.UvicornWorker -w 2 -b 127.0.0.1:8000 --forwarded-allow-ips 127.0.0.1` | `Restart=on-failure`; 2–4 workers |
| `cfm-scheduler.service` | `.venv/bin/python -m app.jobs` | One instance only, so jobs never run twice |
| `cfm-backup.service` + `cfm-backup.timer` | `deploy/scripts/backup.sh` daily at 02:00 | Also started by hand before each release |

Both app services use `User=cfm`, `EnvironmentFile=/etc/cfm/cfm.env`, `WorkingDirectory=/opt/cfm/current/backend`, and systemd sandboxing: `NoNewPrivileges=yes`, `ProtectSystem=strict`, `ReadWritePaths=/var/lib/cfm`, `ProtectHome=yes`, `PrivateTmp=yes`.

Useful commands: `systemctl status cfm-api`, `journalctl -u cfm-api -f`, `systemctl list-timers cfm-backup.timer`.

---

## 6. Backups and restore

### 6.1 Daily backup (`deploy/scripts/backup.sh`)
1. `mariadb-dump --single-transaction --routines --triggers --events cfm` as `cfm_backup`, compressed and encrypted with **age** (passphrase or public key from `cfm.env`).
2. The `cfm_app` grants (`SHOW GRANTS FOR 'cfm_app'@'localhost'`), saved next to the dump: `mariadb-dump` does not include grants.
3. A `tar` of `/var/lib/cfm/uploads`, encrypted the same way.
4. Retention: 30 daily, 12 monthly, 1 yearly kept for 10 years (Database Design §8).
5. Monthly off-site copy (cloud storage or an external drive held by the Treasurer or Pastor).
6. Failure is logged to journald and alerts the admin (Security §7.3).

Binary logs (7 days) allow recovery to a point in time between daily dumps.

### 6.2 Restore (`deploy/scripts/restore.sh <backup file>`)
1. Stop `cfm-api` and `cfm-scheduler`.
2. Decrypt, then load into a fresh `cfm` database (`sudo mariadb cfm < dump.sql`); restore uploads.
3. Grants: on the **same server** the `cfm_app` table grants survive, because MariaDB keeps them in its own grant tables. On a **new server**, create the accounts as in §3.3, then run the saved grants file.
4. Start the services and compare report totals with the last printed Taarifa ya Mwezi.

Test a restore every quarter on a separate machine (Security §9).

---

## 7. Staging

A second, smaller installation (VM or old PC) set up the same way, restored from a production backup. Used for user acceptance tests and to rehearse each release before production.

---

## 8. Monitoring checklist

| Check | How |
|---|---|
| Site up | External uptime check on `/api/v1/health` (e.g. Uptime Kuma) |
| Services running | `systemctl is-active cfm-api cfm-scheduler mariadb nginx` |
| Disk space | Alert below 20 % free on `/` and `/var` |
| Backups | `cfm-backup.timer` last run succeeded; newest file in `/var/backups/cfm` < 26 h old |
| Certificate | certbot renewal timer active; expiry > 14 days |
| Updates | `unattended-upgrades` log; monthly window for MariaDB, Nginx and app dependency updates |

---

## 9. Development machines

Developers install the same software natively (no Docker): MariaDB 11.8 (Windows MSI installer, Homebrew or apt), Python via uv, Node.js 22. Create the `cfm` database and accounts with the SQL in §3.3 (using the passwords in the local `.env`), then follow the root `README.md`. CI on GitHub runs the same tests against a MariaDB 11.8 service provided by GitHub Actions; that is part of CI only, not of deployment.
