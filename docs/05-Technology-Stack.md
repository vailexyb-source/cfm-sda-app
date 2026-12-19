# CFM App — Technology Stack

| Item | Value |
|---|---|
| Version | 1.0 (Draft) |
| Mandated by client | **React.js + Tailwind CSS** (frontend) · **FastAPI** (API) · **MariaDB** (database) |

> Versions are the **minimum** supported versions. At project start, pin the latest stable release of each in the lock files (`uv.lock`, `package-lock.json`) and upgrade them deliberately.

---

## 1. Stack Summary

| Layer | Technology | Purpose |
|---|---|---|
| Frontend framework | **React 19** + **TypeScript 7** | SPA user interface |
| Build tool | **Vite** | Fast dev server and production build |
| Styling | **Tailwind CSS v4** | Utility-first styling, theme tokens, responsive layout |
| UI primitives | **Headless UI** or **Radix UI** + custom Tailwind components | Accessible dialogs, menus, comboboxes, tabs |
| Icons | **Lucide React** | Consistent icon set |
| Routing | **React Router 7** | Pages, nested layouts, protected routes |
| Server state | **TanStack Query 5** | Fetching, caching, mutations, background refresh |
| Tables / grid | **TanStack Table 8** + **TanStack Virtual** | Receipt entry grid, sortable and filterable lists |
| Forms & validation | **React Hook Form** + **Zod** | Forms with schema validation |
| Money / dates | **decimal.js** · **date-fns** | Exact decimal maths; DD/MM/YYYY formatting |
| Charts | **Recharts** | Dashboard trends, Conference vs local charts |
| i18n | **react-i18next** | Kiswahili (default) and English |
| Offline drafts | **IndexedDB** via **Dexie.js** | Offline receipt entry queue |
| API client | **openapi-typescript** + **openapi-fetch** | Typed client generated from the FastAPI OpenAPI schema (`python -m app.cli openapi` → `frontend/openapi.json` → `npm run api:types`). The generator runs from `frontend/tools/openapi/` with its own TypeScript 5, which it needs; the app uses TypeScript 7 |
| **Backend framework** | **FastAPI** on **Python 3.12+** | REST API, validation, OpenAPI docs |
| ASGI server | **Uvicorn** workers (`uvicorn-worker`) under **Gunicorn** | Production serving |
| Validation / settings | **Pydantic v2** · **pydantic-settings** | Request/response schemas; `.env` configuration |
| ORM | **SQLAlchemy 2.0** (async) | Models, queries, transactions |
| DB driver | **asyncmy** (alternative: aiomysql) | Async MariaDB/MySQL protocol driver |
| Migrations | **Alembic** | Versioned schema changes |
| Auth | **PyJWT** · **pwdlib[argon2]** · **pyotp** | JWT tokens, Argon2id hashing, TOTP MFA |
| Encryption | **cryptography** (AES-GCM) | Encrypting MFA secrets and sensitive fields |
| Rate limiting | **slowapi** (+ Nginx `limit_req`) | Brute-force and abuse protection |
| PDF output | **WeasyPrint** + **Jinja2** | Taarifa ya Mwezi, letters, certificates, forms |
| Excel I/O | **openpyxl** | Report export; importing the Hazina workbooks |
| Fuzzy matching | **RapidFuzz** | Matching workbook giver names to members during import |
| Scheduling | **APScheduler** | Expiry alerts, reminders, backups |
| Logging | **structlog** | Structured JSON logs with request IDs |
| **Database** | **MariaDB 11.8 LTS** (min 11.4 LTS), InnoDB, utf8mb4 | Relational data store |
| Reverse proxy | **Nginx** (stable) | TLS, static SPA, `/api` proxy, headers, rate limits |
| TLS | **Let's Encrypt** (certbot) | Free automated certificates |
| Installation | **Native** packages (apt) + **systemd** services, no containers | Simple for local administrators to run and inspect; see [06-Deployment.md](06-Deployment.md) |
| CI/CD | **GitHub Actions** | Lint, test, audit, build check; releases are git tags deployed by script |
| Package managers | **uv** (Python) · **npm** (Node 22 LTS+) | Reproducible dependency locks |

---

## 2. Why These Choices

### 2.1 React + Tailwind CSS (client requirement)
- React's component model fits the many similar screens (lists, forms, detail tabs). TypeScript catches money and date type errors at build time.
- Tailwind keeps styling consistent through theme tokens and makes responsive layouts for tablets and phones straightforward.
- **TanStack Table + Virtual** gives a spreadsheet-like receipt grid that stays fast with hundreds of rows, which matters because the treasurer is used to Excel.
- **decimal.js** is required because JavaScript floating-point maths is unsafe for money (for example `0.58 * 12800` cannot be trusted to round correctly).

### 2.2 FastAPI (client requirement)
- High performance and async-native. Pydantic validation produces clear 4xx errors automatically.
- **Automatic OpenAPI** schema, from which the typed TypeScript client is generated, so the frontend and backend contracts stay in sync.
- Python has excellent libraries for this domain: openpyxl (the Excel workbook import is a key migration step), WeasyPrint (print-quality A4 reports) and RapidFuzz (name matching).
- Dependency injection makes the permission checks (`Depends(require("…"))`) explicit and testable.

### 2.3 MariaDB (client requirement)
- Open source, widely available on low-cost hosting, and familiar to local administrators.
- Provides everything the design needs: InnoDB transactions, `DECIMAL` money type, enforced `CHECK` constraints, generated columns (used for "only one current term" rules), `JSON` columns (audit before/after), `FULLTEXT` search for member names, and binary logs for point-in-time recovery.
- An LTS release gives about 5 years of security fixes.

### 2.4 Supporting choices

| Choice | Alternatives considered | Reason |
|---|---|---|
| SQLAlchemy 2.0 + Alembic | SQLModel, Tortoise ORM | Most mature, with first-class MariaDB support and migrations |
| asyncmy | aiomysql, sync PyMySQL | Fast async driver; aiomysql is a drop-in fallback |
| WeasyPrint | ReportLab, headless Chrome | HTML/CSS templates are easy to maintain; precise A4 printing; lighter than Chrome. Needs the Pango libraries, installed from apt on the server |
| APScheduler (in its own systemd service) | Celery + Redis | Jobs are few and light; avoids running an extra broker |
| Native install with systemd | Docker Compose, Kubernetes | Client's decision (2026-12-07). One server; local administrators manage it with standard Ubuntu tools (`apt`, `systemctl`, `journalctl`) |
| JWT + rotating refresh cookie | Server sessions in DB/Redis | Stateless API, with revocation still possible through token families and versions |

---

## 3. Development Environment

| Tool | Version / note |
|---|---|
| OS | Windows 11, macOS or Linux |
| Python | 3.12+ managed by **uv** |
| Node.js | 22 LTS or newer |
| MariaDB | 11.8 LTS installed natively (Windows MSI installer, Homebrew or apt) |
| Editor | VS Code with extensions: Python, Pylance, Ruff, oxc (oxlint), Tailwind CSS IntelliSense, Prettier |
| DB client | DBeaver or HeidiSQL (Windows) |
| Code quality | **Ruff** (lint and format), **mypy** (types), **Bandit** (security) · **oxlint** + **Prettier** + **tsc** |
| Testing | **pytest**, **pytest-asyncio**, **httpx** against a local MariaDB (CI: MariaDB service) · **Vitest**, **Testing Library**, **Playwright** |
| Security scanning | **pip-audit**, **npm audit**, GitHub Dependabot |

### 3.1 Repository layout

```
cfm-app/
├── backend/            # FastAPI app (see Design doc §2.1)
├── frontend/           # React + Tailwind app (see Design doc §4.1)
├── deploy/             # native installation (see 06-Deployment.md)
│   ├── nginx/          # cfm.conf (site), cfm-proxy.conf (snippet)
│   ├── mariadb/cfm.cnf
│   ├── systemd/        # cfm-api.service, cfm-scheduler.service, cfm-backup.service/.timer
│   └── scripts/        # deploy.sh, backup.sh, restore.sh, lib.sh (shared helpers)
├── docs/               # this documentation + source workbooks
├── .env.example        # placeholders only
└── .gitignore          # includes .env, uploads/, backups/
```

### 3.2 Environment variables (`.env.example`)

The repository's [`.env.example`](../.env.example) is the only list of settings, with a comment on each; it is not copied here so the two cannot drift apart. On the server the file is `/etc/cfm/cfm.env` (Deployment Guide §3.4). Groups:

| Group | Settings |
|---|---|
| Application | `APP_ENV`, `APP_BASE_URL`, `TZ` |
| Database | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_APP_HOST` (host of the `cfm_app` account that migrations grant to), `DB_MIGRATE_USER`, `DB_MIGRATE_PASSWORD` |
| Security | `JWT_SECRET`, `ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_HOURS`, `ENCRYPTION_KEY` |
| Files | `UPLOAD_DIR`, `MAX_UPLOAD_MB` |
| Notifications (optional) | `SMTP_*`, `SMS_PROVIDER`, `SMS_API_KEY` |
| Server only (deploy scripts) | `CFM_REPO_URL`, `DB_BACKUP_USER`, `DB_BACKUP_PASSWORD`, `BACKUP_DIR`, `BACKUP_AGE_RECIPIENTS_FILE` |

Comments go on their own lines only: systemd reads the server copy and does not allow a comment after a value.

---

## 4. Production Environment

| Component | Minimum sizing (one church, about 500 members) |
|---|---|
| Server | 2 vCPU, 4 GB RAM, 40 GB SSD (VPS or on-premise mini-PC with UPS) |
| OS | Ubuntu Server 24.04 LTS (or newer LTS) |
| Installed software | Nginx, MariaDB 11.8 LTS (MariaDB apt repository), Python 3.12 + uv, Node.js 22 (to build the frontend), certbot, Pango libraries, age |
| Services | `cfm-api` (Gunicorn, 2–4 workers, 127.0.0.1:8000), `cfm-scheduler`, `cfm-backup.timer`, `mariadb` (127.0.0.1 only), `nginx` |
| Installation | Native, managed by systemd. Step by step in [06-Deployment.md](06-Deployment.md) |
| Domain & TLS | e.g. `cfm.<church-domain>` with a Let's Encrypt certificate |
| Backups | Local encrypted dumps plus monthly off-site copies to cloud storage and to an external drive (D9) |
| Monitoring | Uptime check (e.g. Uptime Kuma), disk-space alert, backup-success alert |

**Hosting options:**
1. **Cloud VPS** (recommended): reachable from anywhere (pastor, elders on phones), with reliable power. Low monthly cost.
2. **On-premise** at the church: no monthly fee, but it needs a UPS, a reliable internet uplink for remote users, and stricter physical security and backups.

**Chosen (decision D7, 2026-12-19): a PC at the church**, on Ubuntu 24.04. What that requires is in Deployment Guide §3.7.

---

## 5. Browser and Device Support
- Latest two versions of Chrome, Edge, Firefox and Safari; Android Chrome.
- Treasury data entry is designed for screens 1280 px wide or more. Approvals, member lookup and the dashboard work from 360 px wide (phones).
- Printing: A4 portrait for forms and letters; A4 landscape for the weekly collection sheet and the expenditure register.
