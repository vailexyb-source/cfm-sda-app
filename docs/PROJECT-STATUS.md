# CFM App — Project Status and Tracking

| Item | Value |
|---|---|
| Last updated | 2026-12-07 |
| Current phase | Phase 1 (foundation), in progress |
| Working branch | `phase-1/foundation` (ahead of `main`), **not pushed** |
| CI | Workflow written, **never run** (runs on first push) |

Update this file whenever a step finishes, a decision is made or a gap is found.

Status key: ✅ done · 🟡 in progress / partly done · ⬜ not started · ⛔ blocked

---

## 1. Phase 1 progress

Phase 1 scope (System Design §10): auth, users/roles, church profile, departments, members, households, finance configuration, weekly receipting, deposits, Taarifa ya Mwezi.

| Step | Work | Status | Commit | Notes |
|---|---|---|---|---|
| 0 | Requirements, design, security, database and stack documents | ✅ | `fdaf8f7` | Church sign-off still pending (§3) |
| 1 | Repo setup: FastAPI backend, React + Tailwind frontend, Docker deploy files, CI | ✅ | `77ed04e` | Docker files not yet run (§4) |
| 2 | Phase 1 database: 25 tables, reporting views, per-table privileges, reference data | ✅ | `d979d30`, `c26e2b4` | Verified on MariaDB 11.8: up/down/up, no model drift |
| 3 | Login, sessions, MFA, roles and permissions, user admin, audit log API | ✅ | `6ef71d5` | Backend only; gaps in §5 |
| 4a | Frontend login, password change, MFA enrolment screens | ⬜ | | Next |
| 4b | Receipt allocation engine (58/42 split, rounding remainder, effective dates), tests first | ⬜ | | Check against workbook figures (P1–P5) |
| 5 | Church profile, departments, members and households API + screens | ⬜ | | |
| 6 | Finance configuration API + screens (categories, fund accounts, split rules, bank accounts) | ⬜ | | Split change needs treasurer + pastor |
| 7 | Weekly receipt grid: batches, draft → submit → verify → post, void | ⬜ | | Maker-checker in DB already |
| 8 | Bank deposits and collected-vs-banked | ⬜ | | |
| 9 | Taarifa ya Mwezi report (screen, PDF, Excel) | ⬜ | | Needs WeasyPrint (+ Pango) |
| 10 | Phase 1 end-to-end tests and user acceptance with the treasurer | ⬜ | | One month in parallel with Excel |

### Later phases (System Design §10)

| Phase | Scope | Status |
|---|---|---|
| 2 | Fund requests, payment vouchers, budgets, YTD statement, month close, remittances, dashboard | ⬜ |
| 3 | Transfers, baptisms, leadership terms, assets and disposals, expiry alerts | ⬜ |
| 4 | Excel historical import, giving statements, PDF letters/certificates, offline receipt entry, SMS/email | ⬜ |

---

## 2. Test and verification status

| Check | Result | Where it runs |
|---|---|---|
| Backend unit tests (schema conventions, reference data, security helpers) | 185 pass | Anywhere |
| Backend integration tests (DB rules as `cfm_app`, 19 auth/user API tests) | 35 pass | Needs a migrated MariaDB; skip otherwise |
| `alembic check` (models vs migrations) | No drift | Needs MariaDB |
| Migration round trip (upgrade → downgrade → upgrade) | Clean | Needs MariaDB |
| Frontend lint, types, tests (2), build | Pass | Anywhere |
| ruff, mypy (strict), bandit, pip-audit, npm audit | Clean | Anywhere |
| CI on GitHub | **Not run yet** | First push |
| Docker Compose (dev + production), Nginx, DB init script | **Not run yet** | Needs Docker |

Local database testing so far used a portable MariaDB 11.8.10 in a temporary folder (port 3316), because Docker is not installed on the development PC.

---

## 3. Decisions needed

### From the project owner

| # | Decision | Why it matters | Status |
|---|---|---|---|
| D1 | Remove `HAZINA - ORIGINAL*.xlsx` from the GitHub repo and its history | They contain real giver names and amounts (PDPA 2022); the repo is pushed to GitHub | ⬜ Open: urgent if the repo is public |
| D2 | Push `phase-1/foundation` and open a pull request | Runs CI for the first time | ⬜ Open |
| D3 | Install Docker Desktop on the development PC | Needed to run the Compose setup the README describes | ⬜ Open |
| D4 | Split rules start date (currently 1 Jan 2000) | If past rates differed, older rules must be added before importing old workbooks | ⬜ Open (depends on Q1) |
| D5 | Conference name spelling: workbook "Southern-East" vs BRS "South-East" | Appears on the Conference report; editable later in settings | ⬜ Open |
| D6 | App may delete receipt lines/splits in DRAFT batches only; no delete anywhere else in finance | Lets draft receipts be edited | ⬜ Open (implemented this way) |

### From the church board (BRS §8.3)

| # | Question | Blocks |
|---|---|---|
| Q1 | Is the 58/42 split fixed by the Conference? Have past rates differed? | Excel import, D4 |
| Q2 | Are "AMO/Dorkas" and "Mnacho" one fund or two? | Income categories (seeded as one) |
| Q3 | Should members see their own giving statements later? | Phase 4 scope |
| Q4 | Which mobile-money channels are used? | Receipt payment methods |
| Q5 | Does the Conference need any format other than the printed report? | Step 9 |
| Q6 | Who besides the Pastor approves disposals and fund requests? Any amount limit for the board? | Phase 2–3 approvals |
| — | BRS sign-off by Pastor, Head Elder, Treasurer, Clerk | Formal scope agreement |

---

## 4. Known gaps and technical debt

| # | Gap | Source | Plan |
|---|---|---|---|
| G1 | Common-password list is a short built-in list | Security §3 | Load a full list before go-live |
| G2 | No application-level login rate limit (Nginx per-IP limit and account lockout only) | Security §3 | Add a shared limiter (needs Redis or DB) or accept |
| G3 | A TOTP code can be reused within its ~90 s window | Security §3 | Store last used time step per user |
| G4 | Security alerts not built (failed-login bursts, new device, role granted, …) | Security §7.3 | With notifications (Phase 2) |
| G5 | Audit hash chain not built | Security §7.2 (optional) | Decide whether needed |
| G6 | Permissions are loaded on every request (no 60 s cache) | System Design §2.2 | Fine at current scale; add if needed |
| G7 | Backup and restore scripts (`deploy/scripts/`) not written | DB Design §8 | Before go-live |
| G8 | Scheduler container (APScheduler jobs) not set up | System Design §3.4 | When the first job is needed |
| G9 | Frontend uses a hand-written fetch wrapper, not the generated OpenAPI client | Tech Stack §1 | Switch in step 4a |
| G10 | `opening_balances` table for go-live balances not created | DB Design §4 | Before go-live / with import |

---

## 5. Changes made to the design during build

| Change | Docs updated |
|---|---|
| oxlint instead of ESLint (Vite template default; has `react/no-danger`) | Tech Stack, System Design, Security |
| `uvicorn-worker` package (uvicorn's built-in workers are deprecated) | Tech Stack |
| `users.token_version` column (needed for force logout) | DB Design |
| `mfa_recovery_codes` table (needed for MFA recovery codes) | DB Design |
| `cfm_app` gets per-table grants from migrations, not database-wide rights | Security §8 intent; init script comments |
| Permission matrix expanded to 33 codes, incl. `finance.config_approve` and `assets.update_custody` | DB Design §5.4 |
| Primary keys left unnamed (MariaDB ignores the names) | — |

---

## 6. Change log

| Date | Change |
|---|---|
| 2026-12-06 | Docs committed (`fdaf8f7`). Steps 1–3 built on `phase-1/foundation`. |
| 2026-12-07 | This tracking file added. |
