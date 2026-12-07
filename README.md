# CFM — Church Financial, Asset & Membership Management System

For the Seventh-day Adventist Church, Mikongeni. React + Tailwind frontend, FastAPI backend, MariaDB.
Design documents are in [docs/](docs/README.md). Progress, open decisions and known gaps: [docs/PROJECT-STATUS.md](docs/PROJECT-STATUS.md).

```
backend/    FastAPI app (uv, SQLAlchemy 2 async, Alembic)
frontend/   React 19 + TypeScript + Tailwind CSS v4 (Vite)
deploy/     Docker Compose (dev + production), Nginx, MariaDB config
docs/       Requirements, design, security, database, stack
```

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 itself)
- Node.js 22 LTS or newer
- Docker Desktop (for MariaDB)

## First-time setup

```bash
cp .env.example .env          # then replace every change-me / placeholder value
cd backend  && uv sync        # Python deps into backend/.venv
cd ../frontend && npm install
```

## Run in development

```bash
# 1. Database (MariaDB 11.8 on 127.0.0.1:3306; creates cfm_app and cfm_migrate on first start)
docker compose -f deploy/docker-compose.dev.yml --env-file .env up -d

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

`tests/integration` runs against the migrated database as the `cfm_app` account and proves the
database itself enforces the rules (append-only audit log, no deletes of business records,
maker-checker, receipt totals). Those tests skip when no database is reachable.

## Production

See the header of [deploy/docker-compose.yml](deploy/docker-compose.yml): build, run the `migrate`
release step, then `up -d`. TLS certificates are expected at `/etc/letsencrypt/live/$CFM_DOMAIN/`.
