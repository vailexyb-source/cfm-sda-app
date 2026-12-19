# CFM App — Deployment and Installation Guide

| Item | Value |
|---|---|
| Version | 1.0 (Draft) |
| Method | **Native installation** on one server: packages from apt, services run by **systemd**. No Docker. |
| Target OS | Ubuntu Server 24.04 LTS (or newer LTS) |
| Related | [02-System-Design.md](02-System-Design.md) §8, [03-Security.md](03-Security.md) §8–9, [05-Technology-Stack.md](05-Technology-Stack.md) §4 |

> **Status:** the files named here are in `deploy/` (Nginx site, MariaDB settings, systemd units, `deploy.sh`, `backup.sh`, `restore.sh`). They have not yet been run on a real Ubuntu server: do a full trial install on a test VM first (see [PROJECT-STATUS.md](PROJECT-STATUS.md)).

---

## 1. What runs on the server

```mermaid
flowchart LR
    U((Users)) -- HTTPS :443 --> N["Nginx<br/>TLS, security headers,<br/>rate limits"]
    N -- "/ (static files)" --> F["/opt/cfm/current/frontend/dist"]
    N -- "/api → 127.0.0.1:8000" --> A["cfm-api.service<br/>Gunicorn + Uvicorn workers"]
    A --> D[("MariaDB 11.8<br/>127.0.0.1:3306")]
    A --> UP[("/var/lib/cfm/uploads")]
    S["cfm-scheduler.service<br/>daily jobs, alert emails"] --> D
    T["cfm-backup.timer<br/>02:00 daily"] --> BK[("/var/backups/cfm<br/>+ off-site copy")]
```

| Component | Installed from | Runs as | Listens on |
|---|---|---|---|
| Nginx (stable) | Ubuntu apt | `www-data` | 0.0.0.0:80, 0.0.0.0:443 |
| MariaDB 11.8 LTS | **MariaDB's own apt repository** (Ubuntu 24.04 ships only 10.11) | `mysql` | 127.0.0.1:3306 only |
| CFM API (FastAPI under Gunicorn) | Release folder + Python virtual environment | system user `cfm` | 127.0.0.1:8000 only |
| CFM scheduler (`python -m app.jobs`) | Same release folder | system user `cfm` | — (sends mail through the church's SMTP account) |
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
| `/etc/cfm/backup-recipients.txt` | `root:root` 644 | age public keys that backups are encrypted to (§3.4) |
| `/etc/nginx/sites-available/cfm.conf` | `root:root` 644 | Nginx site (from `deploy/nginx/cfm.conf`) |
| `/etc/nginx/snippets/cfm-proxy.conf` | `root:root` 644 | Proxy settings for `/api/` (from `deploy/nginx/cfm-proxy.conf`) |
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
   GRANT SELECT, SHOW VIEW, TRIGGER, LOCK TABLES, EVENT, SHOW CREATE ROUTINE ON cfm.* TO 'cfm_backup'@'localhost';
   GRANT RELOAD, BINLOG MONITOR ON *.* TO 'cfm_backup'@'localhost';
   ```
   Migrations grant to `'<DB_USER>'@'<DB_APP_HOST>'`, so the host here must match `DB_APP_HOST` in `cfm.env` (`localhost`, the default). The app connects over TCP to 127.0.0.1, which MariaDB matches to `localhost`; do not turn on `skip-name-resolve`, or that match stops working.

### 3.4 Settings file
Create `/etc/cfm/cfm.env` from `.env.example` (`chown root:cfm`, `chmod 640`) and set at least:

| Setting | Production value |
|---|---|
| `APP_ENV` | `production` |
| `APP_BASE_URL` | `https://<domain>` |
| `DB_HOST` / `DB_PORT` | `127.0.0.1` / `3306` |
| `DB_APP_HOST` | `localhost` (must match the account host in §3.3) |
| `DB_PASSWORD`, `DB_MIGRATE_PASSWORD`, `DB_BACKUP_PASSWORD` | the passwords from §3.3 |
| `JWT_SECRET` | `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `ENCRYPTION_KEY` | `python3 -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"` |
| `UPLOAD_DIR` | `/var/lib/cfm/uploads` |
| `CFM_REPO_URL` | the repository `deploy.sh` clones releases from |
| `BACKUP_DIR` / `BACKUP_AGE_RECIPIENTS_FILE` | `/var/backups/cfm` / `/etc/cfm/backup-recipients.txt` (§6) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | the church's mail account, for the daily asset alerts (port 587 with STARTTLS, or 465). Leave `SMTP_HOST` empty to send no email: alerts then appear only in the app (*Arifa*). `SMTP_FROM` is a bare address |

The file format is plain `KEY=value`: comments only on their own lines (systemd does not allow a comment after a value), no quotes or spaces in values. Passwords made with `secrets.token_urlsafe` are safe.

Keep a sealed paper or password-manager copy of `ENCRYPTION_KEY`: without it, MFA secrets cannot be read after a restore.

**Backup keys.** Backups are encrypted with [age](https://age-encryption.org) to public keys; the private keys never stay on the server, so a stolen backup cannot be read. The **Treasurer** holds the backup key (decision D9, 2026-12-19). On a computer the Treasurer controls (not the server), the Treasurer runs `age-keygen -o cfm-backup-key.txt` and stores that file safely: in a password manager **and** as a printed copy kept somewhere else (for example sealed in the church safe), because without it no backup can be restored. Put the public key (`age1…`, printed by `age-keygen`) in `/etc/cfm/backup-recipients.txt` (`chmod 644`). A second keyholder can be added later as one more line: any one private key can restore.

### 3.5 First release
Run `deploy.sh` from a checkout of the tag (there is no `/opt/cfm/current` yet). It builds the release, runs the migrations and creates the `current` link; it skips the backup and the restart because no services are installed yet.
```bash
git clone --depth 1 --branch v1.0.0 <repository> /tmp/cfm-install
/tmp/cfm-install/deploy/scripts/deploy.sh v1.0.0 && rm -rf /tmp/cfm-install

# Services
cp /opt/cfm/current/deploy/systemd/cfm-*.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now cfm-api cfm-scheduler cfm-backup.timer
curl -fsS http://127.0.0.1:8000/api/v1/health

# First backup now, to check the backup settings and keys
systemctl start cfm-backup.service && ls -l /var/backups/cfm/daily

# First administrator (prints a temporary password once)
cd /opt/cfm/current/backend
sudo -u cfm sh -c 'set -a; . /etc/cfm/cfm.env; set +a; exec .venv/bin/python -m app.cli create-admin --username admin --full-name "<name>"'
```

### 3.6 Nginx and TLS
The certificate is requested first, while Ubuntu's default site still answers on port 80, because the CFM site refers to the certificate files and Nginx will not load it without them.
1. Certificate: `certbot certonly --webroot -w /var/www/html -d <domain> --deploy-hook "systemctl reload nginx"`. Renewal runs from certbot's own systemd timer, with the same webroot, which the CFM site also serves for `/.well-known/acme-challenge/`.
2. Site:
   ```bash
   cp /opt/cfm/current/deploy/nginx/cfm-proxy.conf /etc/nginx/snippets/
   cp /opt/cfm/current/deploy/nginx/cfm.conf /etc/nginx/sites-available/
   sed -i 's/cfm\.example\.org/<domain>/g' /etc/nginx/sites-available/cfm.conf
   ln -s /etc/nginx/sites-available/cfm.conf /etc/nginx/sites-enabled/
   rm /etc/nginx/sites-enabled/default
   nginx -t && systemctl reload nginx
   ```
3. Check: `curl -fsS https://<domain>/api/v1/health`, then `certbot renew --dry-run`.

The site serves `/opt/cfm/current/frontend/dist`, proxies `/api/` to `127.0.0.1:8000`, and adds the security headers and rate limits from Security §6.1. It is written for nginx 1.24 (Ubuntu 24.04).

### 3.7 The server is a PC at the church (decision D7)
The church decided (2026-12-19) to run CFM on its own PC rather than a cloud server. That adds these duties to the installation:

| Topic | What to do |
|---|---|
| Power | A UPS that holds the PC for at least 10 minutes, with its USB cable connected and `nut` (or `apcupsd`) set to shut Ubuntu down cleanly on low battery. In the BIOS, set "restore on AC power loss" to *Power On* so the server comes back by itself. |
| Theft and fire | Encrypt the disk (LUKS) when installing Ubuntu: a carried-off PC must not give away giver data. After each power cut someone then types the disk passphrase at the PC, unless it is bound to the PC's TPM (`systemd-cryptenroll --tpm2-device=auto`). Keep the PC in a locked room or cabinet, set a BIOS password and turn off booting from USB. |
| Off-site copies | They matter more here: a fire or theft takes the server and its daily backups together. Keep both off-site copies of §6.1 (D9). |
| Reaching it from outside | The pastor, elders and members on their phones reach it over the internet only if the church's internet line lets them in. Choose one (decision D11): **(a)** a fixed public IP, or a router that forwards ports 80 and 443, with a domain pointing at it; §3.6 then works as written (check that the provider does not use carrier-grade NAT, common on mobile and home lines); **(b)** an outbound tunnel (for example Cloudflare Tunnel), which needs no open port and no fixed IP, and the tunnel provider then supplies the certificate instead of certbot; **(c)** church network only, with no access from outside: a Let's Encrypt certificate then needs certbot's DNS challenge, and members cannot use *Michango yangu* from home. |
| Internet outages | With (a) or (b), users inside the church can still work when the line is down if the router's DNS points the domain at the PC's local address. |

---

## 4. Releasing a new version

Releases are git tags on commits that passed CI (for example `v1.2.0`). Downtime is a few seconds (service restart).

```bash
sudo /opt/cfm/current/deploy/scripts/deploy.sh v1.2.0
```

`deploy.sh` runs the steps below in order and stops at the first failure. A failure before step 5 removes the half-built release and leaves the live version untouched. It also builds with the system Python only and copies packages out of uv's cache, so the `cfm` user can run the virtual environment, and it prints a note when a unit file or the proxy snippet in the release differs from the installed copy (copy those by hand, then `systemctl daemon-reload`). What it does, for reference:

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


### 4.1 Rolling back
- **No migration in the release:** point `/opt/cfm/current` back to the previous release folder and restart `cfm-api` and `cfm-scheduler`.
- **The release migrated the database:** stop `cfm-api` and `cfm-scheduler`, restore the backup taken in step 4 (§6.2), point `current` back, start the services. Entries made after the backup must be re-entered.

`deploy.sh` keeps the last three release folders and deletes older ones (never the live or the previous one).

---

## 5. Services (systemd)

| Unit | What it runs | Notes |
|---|---|---|
| `cfm-api.service` | `.venv/bin/gunicorn app.main:app -k uvicorn_worker.UvicornWorker -w 2 -b 127.0.0.1:8000 --forwarded-allow-ips 127.0.0.1` | `Restart=on-failure`; 2–4 workers |
| `cfm-scheduler.service` | `.venv/bin/python -m app.jobs` | Daily jobs at church time: refresh token clean-up 03:30, asset expiry alerts 06:00. Each job claims its day in `job_runs`, so it runs once a day, catches up after downtime, and a second instance does nothing. `python -m app.jobs list` shows the jobs; `python -m app.jobs run asset-expiry` runs one now (e.g. to try the email settings). A server installed before step 24: `systemctl enable --now cfm-scheduler` once |
| `cfm-backup.service` + `cfm-backup.timer` | `deploy/scripts/backup.sh` daily at 02:00 church time (`Africa/Dar_es_Salaam`) | Runs as root; also started by `deploy.sh` before each migration |

Both app services use `User=cfm`, `EnvironmentFile=/etc/cfm/cfm.env`, `WorkingDirectory=/opt/cfm/current/backend`, and systemd sandboxing: `NoNewPrivileges=yes`, `ProtectSystem=strict`, `ReadWritePaths=/var/lib/cfm`, `ProtectHome=yes`, `PrivateTmp=yes`, `PrivateDevices=yes`, the kernel protections, no capabilities, and `UMask=0027`. `systemd-analyze security cfm-api` shows the result.

Useful commands: `systemctl status cfm-api`, `journalctl -u cfm-api -f`, `systemctl list-timers cfm-backup.timer`.

---

## 6. Backups and restore

### 6.1 Daily backup (`deploy/scripts/backup.sh`)
Each run writes three files to `/var/backups/cfm/daily/`, all named `cfm-<UTC time>.…` and encrypted with **age** to the public keys in `/etc/cfm/backup-recipients.txt` (§3.4):

| File | Contents |
|---|---|
| `….db.sql.gz.age` | `mariadb-dump --single-transaction --routines --triggers --events --master-data=2 cfm` as `cfm_backup` (password passed in a temporary options file, never on the command line) |
| `….grants.sql.age` | The `cfm_app` grants (`SHOW GRANTS`, read over root's socket login): `mariadb-dump` does not include grants |
| `….uploads.tar.gz.age` | `/var/lib/cfm/uploads` |

1. Files are written under a `.part` name and renamed when complete, so a file without `.part` is a whole backup. `/var/backups/cfm/last-success` is touched at the end of a good run.
2. Retention (Database Design §8): the first backup of each month is hard-linked into `monthly/`, the first of each year into `yearly/`. `daily/` keeps 30 days, `monthly/` about a year, `yearly/` 10 years.
3. Monthly off-site copies, **both** (D9): to cloud storage, and to an external drive the Treasurer keeps away from the church. Copy `monthly/` as it is; the files are already encrypted, so neither the cloud provider nor whoever finds the drive can read them. The copy is still done by hand (status gap G40).
4. A failure ends the unit with an error in journald (`systemctl status cfm-backup`). An alert to the admin comes with notifications (status gap G4).

Binary logs (7 days) allow recovery to a point in time between daily dumps; the dump records its binary-log position in a comment (`--master-data=2`).

### 6.2 Restore (`deploy/scripts/restore.sh`)
Bring one keyholder's private key (§3.4) to the server for the restore only, then:
```bash
sudo /opt/cfm/current/deploy/scripts/restore.sh --identity /root/cfm-backup-key.txt \
     /var/backups/cfm/daily/cfm-2026-12-07T230000Z          # add --grants on a new server
shred -u /root/cfm-backup-key.txt
```
1. Decrypts all three files and checks the dump is complete **before** changing anything, then asks you to type the database name.
2. Stops `cfm-api` and `cfm-scheduler`, and takes a backup of the current state (best effort).
3. Drops and recreates the `cfm` database and loads the dump.
4. Grants: on the **same server** the `cfm_app` table grants survive, because MariaDB keeps them in its own grant tables. On a **new server**, create the accounts as in §3.3 first and pass `--grants`: the saved grants are applied, except the line that would reset the account's password.
5. Moves the current uploads folder aside (`uploads.before-restore-<time>`) and unpacks the saved one.
6. Starts the services again. Then compare report totals with the last printed Taarifa ya Mwezi.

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
| Backups | `cfm-backup.timer` last run succeeded; `/var/backups/cfm/last-success` < 26 h old |
| Certificate | certbot renewal timer active; expiry > 14 days |
| Updates | `unattended-upgrades` log; monthly window for MariaDB, Nginx and app dependency updates |

---

## 9. Development machines

Developers install the same software natively (no Docker): MariaDB 11.8 (Windows MSI installer, Homebrew or apt), Python via uv, Node.js 22. Create the `cfm` database and accounts with the SQL in §3.3 (using the passwords in the local `.env`; `cfm_backup` is not needed), then follow the root `README.md`. If the local accounts were created with host `'%'` instead, set `DB_APP_HOST=%` in `.env`.

Shortcut for a development PC only: the app and migrations may both use `root` (`DB_USER=root`, `DB_MIGRATE_USER=root`, both passwords the root password). Migrations then skip the table grants, and the integration tests that prove the limited account's refusals (append-only audit log, no deletes, no schema changes) are skipped, so those safeguards are not exercised locally; CI still checks them. The app refuses to start with `root` (or the migration account) as `DB_USER` when `APP_ENV` is `staging` or `production`.

PDF reports need WeasyPrint's system libraries (Pango). On Ubuntu they come from apt (§3.2). On Windows they are not installed by default: the API then answers a PDF request with 503 `PDF_UNAVAILABLE` and the PDF tests skip, while everything else works. To print PDFs on a Windows PC, install Pango through MSYS2 as the WeasyPrint documentation describes. CI installs the libraries and sets `REQUIRE_PDF=1`, so there the PDF tests must pass.

CI on GitHub runs the same tests against a MariaDB 11.8 service provided by GitHub Actions; that is part of CI only, not of deployment.
