# CFM — Church Financial, Asset & Membership Management System

For the Seventh-day Adventist Church, Mikongeni. React + Tailwind frontend, FastAPI backend, MariaDB.
Design documents are in [docs/](docs/README.md). Progress, open decisions and known gaps: [docs/PROJECT-STATUS.md](docs/PROJECT-STATUS.md).

```
backend/    FastAPI app (uv, SQLAlchemy 2 async, Alembic)
frontend/   React 19 + TypeScript + Tailwind CSS v4 (Vite)
deploy/     Native server installation: Nginx, MariaDB config, systemd units, scripts
docs/       Requirements, design, security, database, stack, deployment
```

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 itself)
- Node.js 22 LTS or newer
- MariaDB 11.8 LTS installed locally (Windows MSI installer, Homebrew or apt). No Docker.

## First-time setup

```bash
cp .env.example .env          # then replace every change-me / placeholder value
cd backend  && uv sync        # Python deps into backend/.venv
cd ../frontend && npm install
```

## Run in development

```bash
# 1. Database (once): as the MariaDB root user, run the SQL in docs/06-Deployment.md §3.3
#    with the passwords from your .env (creates the cfm database, cfm_app and cfm_migrate).
#    The accounts' host must match DB_APP_HOST in .env (default localhost).

# 2. Migrations (uses the cfm_migrate account)
cd backend && uv run alembic upgrade head

# 3. First administrator (once). Prints a temporary password; at first login the admin
#    must change it and set up two-step verification. The admin creates all other users.
uv run python -m app.cli create-admin --username admin --full-name "Your Name"

# 4. API on http://localhost:8000  (OpenAPI docs at /api/docs)
uv run uvicorn app.main:app --reload

# 5. SPA on http://localhost:5173  (proxies /api to the API)
cd frontend && npm run dev
```

## Checks (same as CI)

```bash
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest
uv run alembic check          # models and migrations agree (needs the database)

cd frontend
npm run lint && npm run format:check && npm run typecheck && npm test && npm run build
```

### End-to-end (browser) tests

`npm run e2e` (in `frontend/`) drops and recreates a database named `cfm_e2e` on the MariaDB
in `.env`, starts the API on port 8001 and the screens on port 5174, and walks through the
app in a browser with Playwright: sign-in and two-step setup, registering a member, a Sabbath
batch from entry to posting, bank deposits, Taarifa ya Mwezi, and a split change. The
database account in `.env` needs rights to create and drop `cfm_e2e`. On Windows the
installed Microsoft Edge is used; elsewhere run `npx playwright install chromium` once.
It can run while `npm run dev` is running. Failures leave a trace in `test-results/`
(`npx playwright show-trace <file>`).

### After changing the API

The frontend's typed client is generated from the API schema; CI fails if either file is stale.

```bash
cd backend  && uv run python -m app.cli openapi > ../frontend/openapi.json
cd ../frontend && npm run api:types     # writes src/api/schema.d.ts
```

`api:types` uses its own small package in `frontend/tools/openapi/` because the generator needs
TypeScript 5 and the app uses TypeScript 7.

`tests/integration` runs against the migrated database as the `cfm_app` account and proves the
database itself enforces the rules (append-only audit log, no deletes of business records,
maker-checker, receipt totals). Those tests skip when no database is reachable.

## Production

Native installation on Ubuntu Server 24.04 LTS with systemd services (no Docker). First install,
releases, rollback and backups: [docs/06-Deployment.md](docs/06-Deployment.md).
