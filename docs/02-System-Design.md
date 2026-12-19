# CFM App — System Design Document

| Item | Value |
|---|---|
| Version | 1.0 (Draft) |
| Related | [01-BRS.md](01-BRS.md) · [03-Security.md](03-Security.md) · [04-Database-Design.md](04-Database-Design.md) · [05-Technology-Stack.md](05-Technology-Stack.md) |

---

## 1. Architecture Overview

CFM is a three-tier web application: a **React + Tailwind CSS** single-page app, a **FastAPI** REST API, and a **MariaDB** database. Nginx sits in front as reverse proxy and TLS terminator.

```mermaid
flowchart LR
    subgraph Client["Browser (laptop / tablet / phone)"]
        SPA["React SPA<br/>Tailwind CSS<br/>TanStack Query<br/>IndexedDB draft cache"]
    end
    subgraph Server["Application server (Ubuntu, systemd services)"]
        NGINX["Nginx<br/>TLS, static files,<br/>rate limit, security headers"]
        API["FastAPI (Uvicorn/Gunicorn)<br/>Routers → Services → Repositories"]
        WORKER["Scheduler<br/>(python -m app.jobs)<br/>expiry alerts, clean-up"]
        FILES[("File storage<br/>attachments, photos")]
    end
    DB[("MariaDB 11.8 LTS")]
    BACKUP[("Encrypted backups<br/>off-site")]
    SMTP["Email / SMS gateway<br/>(optional)"]

    SPA -- HTTPS JSON --> NGINX
    NGINX -- /api --> API
    NGINX -- / --> SPA
    API --> DB
    API --> FILES
    WORKER --> DB
    WORKER --> SMTP
    WORKER --> BACKUP
```

### 1.1 Architectural decisions

| # | Decision | Reason |
|---|---|---|
| AD-1 | Modular monolith: one FastAPI service split into domain modules | Small team and a single church; easy to deploy; modules can be separated later if needed |
| AD-2 | Layered backend: **Router → Service → Repository → Model** | Business rules (splits, maker-checker, workflows) live in services and can be unit tested |
| AD-3 | Configuration-driven finance (categories, allocation rules, fund accounts) | Replaces the fixed Excel columns; the 58/42 split and new offering types are data, not code |
| AD-4 | Allocations stored when a receipt is saved | History never changes when rules change; reports are simple sums |
| AD-5 | State machines for batches, requests, vouchers, transfers and disposals | Clear and auditable approvals that match the paper process |
| AD-6 | SPA served by Nginx on the same origin as the API | No CORS complexity; cookies can be `SameSite=Strict` |
| AD-7 | Server-side PDF and Excel generation | Consistent printable reports (Taarifa ya Mwezi) that match the Conference layout |
| AD-8 | Offline-tolerant receipt entry (IndexedDB draft queue) | Church internet is unreliable (NFR-04) |

---

## 2. Backend Design (FastAPI)

### 2.1 Project structure

```
backend/
├── app/
│   ├── main.py                    # app factory, middleware, router registration
│   ├── core/
│   │   ├── config.py              # pydantic-settings, reads .env
│   │   ├── database.py            # async engine, session dependency
│   │   ├── security.py            # hashing, JWT, permission dependency
│   │   ├── audit.py               # audit log writer
│   │   ├── errors.py              # exception types → problem+json
│   │   └── i18n.py                # message catalog sw/en
│   ├── modules/
│   │   ├── auth/                  # login, refresh, logout, MFA, password
│   │   ├── users/                 # users, roles, permissions
│   │   ├── church/                # church profile, other churches, settings
│   │   ├── members/               # members, households, status history
│   │   ├── transfers/
│   │   ├── baptisms/
│   │   ├── departments/           # departments, positions, terms, appointments
│   │   ├── assets/                # assets, categories, events, disposals
│   │   ├── finance_config/        # income categories, fund accounts, allocation rules, bank accounts
│   │   ├── receipts/              # batches, receipts, allocation engine
│   │   ├── banking/               # deposits, remittances, balance snapshots
│   │   ├── expenditure/           # fund requests, payment vouchers
│   │   ├── budgets/
│   │   ├── periods/               # month close / reopen
│   │   ├── reports/               # report queries + PDF/XLSX renderers
│   │   ├── imports/               # Excel workbook importer
│   │   ├── notifications/
│   │   └── attachments/
│   │       # each module: router.py, schemas.py, service.py, repository.py, models.py
│   ├── jobs/                      # scheduled jobs (expiry alerts, backups)
│   └── templates/                 # Jinja2 HTML templates for PDF reports/letters
├── alembic/                       # migrations
├── tests/                         # pytest: unit (services) + API (httpx)
└── pyproject.toml
```

### 2.2 Request pipeline

1. **Nginx** terminates TLS, applies rate limits and adds security headers.
2. **Middleware** assigns a request ID, logs the request, and sets the locale from the `Accept-Language` header or the user's preference.
3. The **auth dependency** validates the JWT access token, loads the user, roles and permissions (cached for 60 s), and checks department scope.
4. The **router** validates input with a Pydantic schema.
5. The **service** runs in one DB transaction. It enforces business rules, runs state-machine transitions, writes the audit log and creates notifications.
6. The **response** is Pydantic-serialized. Errors use RFC 9457 `application/problem+json`.

### 2.3 API conventions

| Topic | Convention |
|---|---|
| Base path | `/api/v1` |
| Format | JSON; money is sent as a **string** decimal (`"12500.00"`) to avoid float errors; dates are `YYYY-MM-DD` |
| Naming | Plural nouns; actions on state machines as sub-resources: `POST /batches/{id}/submit` |
| Pagination | `?page=1&page_size=50` → `{items, total, page, page_size}` |
| Filtering / sorting | `?status=ACTIVE&q=juma&sort=-created_at` |
| Concurrency | `version` field (`updated_at`) required on `PATCH`; returns `409` if stale |
| Idempotency | `Idempotency-Key` header on `POST` receipt and deposit endpoints (offline sync safety) |
| Errors | `400` validation, `401` unauthenticated, `403` forbidden, `404`, `409` conflict / state error, `422` business-rule violation, `429` rate-limited |
| Docs | OpenAPI at `/api/docs`, available only in non-production environments or to admins |

### 2.4 Endpoint catalog

**Auth & Users**
| Method | Path | Permission |
|---|---|---|
| POST | `/auth/login` | public (rate-limited) |
| POST | `/auth/refresh` · `/auth/logout` | cookie |
| POST | `/auth/mfa/setup` · `/auth/mfa/verify` | self |
| POST | `/auth/password/change` | self |
| GET | `/me` | self |
| PATCH | `/me` (own language and phone) | self (full session) |
| GET/POST/PATCH | `/users`, `/users/{id}` | `users.manage` |
| POST | `/users/{id}/roles` · `/users/{id}/reset-password` · `/users/{id}/unlock` | `users.manage` |
| GET | `/roles`, `/permissions` | `users.manage` |
| GET | `/audit-logs` | `audit.read` |

**Church & Membership**
| Method | Path | Permission |
|---|---|---|
| GET/PUT | `/church-profile` | read: any; write `settings.manage` |
| GET/POST/PATCH | `/churches` (other churches) | `members.write` |
| GET/POST/PATCH | `/households`, `/households/{id}` | `members.read` / `members.write` |
| GET/POST | `/members` (search, filters, export `?format=xlsx`) | `members.read` / `members.write` |
| GET/PATCH | `/members/{id}` | `members.read` / `members.write` |
| POST | `/members/{id}/status` (status change + reason) | `members.status` |
| GET | `/members/{id}/history` · `/members/{id}/giving` | `members.read` · `giving.read` |
| GET | `/members/duplicates?first_name=&last_name=&date_of_birth=&phone=&exclude_id=` | `members.write` |
| GET | `/members/export?format=xlsx` (same filters as the list; audited) · `/members/stats` | `members.read` (whole church) |
| GET | `/transfers` (`?direction=&status=&open_only=&member_id=`) · `/transfers/{id}` | `transfers.manage`, or `members.read` for the whole church |
| POST | `/transfers/out` · `/transfers/in` (an existing record, or a new person registered on the way) | `transfers.manage` |
| POST | `/transfers/{id}/approve` · `/send-letter` · `/complete` · `/reject` · `/cancel` | `transfers.manage` |
| GET | `/transfers/{id}/letter.pdf` | `transfers.manage` |
| GET | `/baptism-events` (`?date_from=&date_to=`, with how many were baptized at each) · `/baptism-events/{id}` (with the people) · `/baptism-records?member_id=` | `baptisms.manage`, or `members.read` for the whole church |
| POST · PATCH | `/baptism-events` · `/baptism-events/{id}` (once people are recorded, only the notes change) | `baptisms.manage` |
| POST | `/baptism-events/{id}/candidates` (create new members or link existing) | `baptisms.manage` |
| GET | `/baptism-records/{id}/certificate.pdf` | `baptisms.manage` |

**Departments & Leadership**
| Method | Path | Permission |
|---|---|---|
| GET/POST/PATCH | `/departments` (a new department gets Leader, Assistant and Secretary positions) | read: any; write `settings.manage` |
| GET | `/departments/{id}/leaders` (current term; phone numbers only for whole-church `members.read`) | any authenticated |
| GET/POST/PATCH | `/positions` (`?church_offices=true`, `?department_id=`) | read: any; write `leadership.manage` |
| GET/POST/PATCH | `/leadership-terms`, `/leadership-terms/current`, `/leadership-terms/{id}`; POST `/leadership-terms/{id}/activate` · `/close` · `/copy-from/{prevId}` | read: any; write `leadership.manage` |
| GET/POST | `/leadership-terms/{id}/appointments` | read: any; write `leadership.manage` |
| POST | `/appointments/{id}/end` (resign / replace with a successor) | `leadership.manage` |
| DELETE | `/appointments/{id}` (draft term only) | `leadership.manage` |
| GET | `/leadership-history?member_id=` · `?department_id=` · `?church_offices=true` (BR-DEP-07) | any authenticated |

**Assets**
| Method | Path | Permission |
|---|---|---|
| GET | `/asset-categories` | `assets.read` |
| POST/PATCH | `/asset-categories` · `/asset-categories/{id}` (name, in use; the code stays) | `assets.manage` |
| GET | `/assets` (`?q=&category_id=&department_id=&status=&expiring_within_days=` or `expiring=true` for the church's alert days; with the listed assets' total cost) | `assets.read`, in the reader's scope: whole register, own department, or the assets in one's care (custodian) |
| POST | `/assets` (tag `<prefix>-<category code>-NNNN`) | `assets.manage` |
| GET/PATCH | `/assets/{id}` (with its history events and disposals; PATCH may carry a `note` for the history) | `assets.read` / `assets.manage`, custodian (condition, location, note only) |
| POST | `/assets/{id}/disposals` | `assets.manage` |
| GET | `/asset-disposals` (`?status=&date_from=&date_to=` by disposal date) | `assets.read`, in the reader's scope |
| POST | `/asset-disposals/{id}/approve` (board minute) · `/reject` (comment) | `assets.dispose_approve`, not the requester |
| POST | `/asset-disposals/{id}/complete` (date, proceeds, buyer or recipient) · `/cancel` (reason) | `assets.manage` |

**Finance configuration**
| Method | Path | Permission |
|---|---|---|
| GET | `/income-categories`, `/fund-accounts` (with each category's split in effect today) | any signed-in user |
| POST/PATCH | `/income-categories`, `/fund-accounts` (code and type fixed once created) | `finance.config` |
| GET | `/income-categories/{id}/allocation-rules` (split history and proposals) | any signed-in user |
| POST | `/income-categories/{id}/allocation-rule-proposals` (new split from a date) | `finance.config` |
| GET | `/allocation-rule-proposals` (pending by default), `/allocation-rule-proposals/{id}` | `finance.config` or `finance.config_approve` |
| POST | `/allocation-rule-proposals/{id}/approve`, `/reject` (note required); proposer cannot decide | `finance.config_approve` |
| POST | `/allocation-rule-proposals/{id}/cancel` | `finance.config` |
| GET | `/bank-accounts` | `finance.config` or `banking.manage` |
| POST/PATCH | `/bank-accounts` (last 4 digits only) | `finance.config` |
| GET | `/opening-balances` (the day, every fund with its amount, totals, whether it can still change) | `finance.config`, or `reports.financial` for the whole church |
| PUT | `/opening-balances` (`as_of_date` and the amounts given; refused for a future day or once the month after the old or new day is closed) | `finance.config` |

**Receipting**
| Method | Path | Permission |
|---|---|---|
| GET | `/batches?status=&from_date=&to_date=` (paged, with totals) · `/batches/{id}` (receipts, grid columns, totals) | any `receipts.*` or `giving.read` |
| POST/PATCH | `/batches` (Sabbath batches: a Saturday, one per date; never in the future) · `/batches/{id}` (DRAFT/REJECTED; date only while empty) | `receipts.write` |
| PUT | `/batches/{id}/receipts` (the whole grid, DRAFT/REJECTED only: rows left out are removed; splits computed on save; a refused row is named in the problem's `row` member) | `receipts.write` |
| PUT | `/batches/{id}/cash-count` (by denomination or a total; until verified) | `receipts.write` or `receipts.verify` |
| POST | `/batches/{id}/submit` · `/verify` (not the preparer; a cash difference needs a note) · `/reject` (reason) · `/post` | write / `receipts.verify` / `receipts.post` |
| POST | `/receipts/{id}/void` (posted, reason required) | `receipts.void` |
| GET | `/receipts/givers?q=` (members who may give and active households, for the grid) | `receipts.write` |
| GET | `/receipts/check-number?no=` · `/receipts/number-gaps?from_no=&to_no=` (at most 10,000) | any `receipts.*` or `giving.read` |
| GET | `/receipts/{id}/pdf` (later step) | `receipts.read` |

**Banking & Remittance**
| Method | Path | Permission |
|---|---|---|
| GET | `/deposits?from_date=&to_date=&fund_type=&bank_account_id=&status=` (paged) · `/deposits/{id}` | `banking.manage` or `giving.read` |
| POST | `/deposits` (the account's fund type is the deposit's; batches VERIFIED or POSTED, dated on or before the deposit; batch amounts add up to the slip amount; no batch banked beyond what it collected for that fund type; a slip number once per account) · `/deposits/{id}/void` (reason) | `banking.manage` |
| GET | `/deposits/unbanked?fund_type=` (checked batches with money still to bank) | `banking.manage` |
| GET | `/banking/collected-vs-banked?from_date=&to_date=` (at most a year: by batch, by week ending Saturday, and in total; trust and local apart) | `banking.manage` or `giving.read` |
| GET/POST | `/remittances`; GET `/remittances/outstanding?year=&month=` | `banking.manage` |
| GET/POST | `/bank-balances` | `banking.manage` |

**Fund Requests & Expenditure**
| Method | Path | Permission |
|---|---|---|
| GET/POST | `/fund-requests` (dept leaders see own departments only) | `requests.create` / scope |
| GET | `/fund-requests/{id}` (with actions timeline and budget context) | scope |
| POST | `/fund-requests/{id}/dept-approve` · `/dept-reject` | `requests.approve_dept` (elder for that dept) |
| POST | `/fund-requests/{id}/funds-check` `{available: bool, comment}` | `requests.funds_check` |
| POST | `/fund-requests/{id}/final-approve` `{amount_approved}` · `/final-reject` | `requests.approve_final` |
| POST | `/fund-requests/{id}/disburse` (creates PV) | `vouchers.write` |
| POST | `/fund-requests/{id}/acknowledge` `{amount_received, recipient_name}` | requester / `vouchers.write` |
| POST | `/fund-requests/{id}/retire` | requester |
| POST | `/fund-requests/{id}/cancel` | requester (before approval) |
| GET | `/fund-requests/{id}/form.pdf` (filled form) | scope |
| GET/POST | `/vouchers`; POST `/vouchers/{id}/approve` · `/post` · `/void` | `vouchers.*` |

**Budget & Periods**
| Method | Path | Permission |
|---|---|---|
| GET/POST | `/budgets`; GET/PUT `/budgets/{id}/lines` | `budgets.manage` |
| POST | `/budgets/{id}/approve` · `/revise` · `/copy-from/{year}?source=budget\|actuals` | `budgets.approve` / `budgets.manage` |
| GET | `/periods?year=`; POST `/periods/{y}/{m}/close` · `/reopen` | `periods.close` / `periods.reopen` |

**Reports** (all support `?format=json|pdf|xlsx`)
| Path | Report (BRS ref) |
|---|---|
| `/reports/weekly-collection?batch_id=` | Weekly Collection Sheet (RPT-01) |
| `/reports/monthly-conference?year=&month=` | Taarifa ya Mwezi (RPT-02) |
| `/reports/expenditure?from=&to=` | Matumizi register (RPT-03) |
| `/reports/income-expenditure-budget?year=&month=` | YTD vs budget (RPT-04) |
| `/reports/department-statement?department_id=&year=` | RPT-05 |
| `/reports/giving-statement?member_id=\|household_id=&from=&to=` | RPT-06 (`giving.read`) |
| `/reports/remittance?year=` | RPT-07 |
| `/reports/receipt-audit?from=&to=` | RPT-08 |
| `/reports/membership?type=register\|stats\|transfers\|baptisms\|deaths&date_from=&date_to=&status=` | RPT-09 (whole-church `members.read`; period defaults to this year; `status` for the register, Active by default) |
| `/reports/leadership?term_id=` | RPT-10 (anyone signed in; the current term by default) |
| `/reports/assets?type=register\|expiring\|disposed&category_id=&department_id=&status=&date_from=&date_to=` | RPT-11 (`assets.read`, in the reader's scope) |
| `/dashboard` | RPT-12; each part only for those allowed: money, waiting-for-you counts (including disposals to decide and to complete), membership, and `asset_alerts` for asset readers within their scope (alert days, expired and expiring counts, the 10 soonest) |

**Notifications** (the signed-in user's own)
| Method | Path | Permission |
|---|---|---|
| GET | `/notifications?unread_only=&limit=` (newest first, with the unread count) | signed in |
| POST | `/notifications/{id}/read`, `/notifications/read-all` | signed in (own only; another's is 404) |

**Imports**
| Method | Path | Permission |
|---|---|---|
| GET | `/imports` (the last 50 imports) | `imports.run` + `giving.read` |
| POST | `/imports/hazina?file_name=` (the .xlsx as the request body, ≤ 20 MB → staged preview) | `imports.run` + `giving.read` |
| GET/PATCH | `/imports/{id}` (week dates, weeks left out, who each name is; problems worked out on every read) | `imports.run` + `giving.read` |
| POST | `/imports/{id}/commit` (each week → an `IMPORT` batch in DRAFT, then the usual submit → verify → post) | `imports.run` + `giving.read` |
| POST | `/imports/{id}/discard` | `imports.run` + `giving.read` |

---

## 3. Core Business Logic

### 3.1 Allocation engine (receipts)

```python
def allocate(line: ReceiptLine, on_date: date) -> list[Allocation]:
    rules = repo.active_rules(line.income_category_id, on_date)   # sum == 100, one remainder rule
    allocs, allocated = [], Decimal("0.00")
    for rule in sorted(rules, key=lambda r: r.receives_remainder):  # remainder rule last
        if rule.receives_remainder:
            amount = line.amount - allocated
        else:
            amount = (line.amount * rule.percentage / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
            allocated += amount
        allocs.append(Allocation(fund_account_id=rule.fund_account_id, rule_id=rule.id, amount=amount))
    return allocs
```

- Runs on every receipt create or update (DRAFT) inside the same transaction. It also refreshes the cached `total_amount`, `conference_total` and `local_total`.
- Example: Sadaka ya Pamoja 3,500.00 → Conference 58% = 2,030.00, Local 42% = 1,470.00. This matches the workbook row for CALEB KOLONERY.
- `on_date` is the batch's `week_ending_date`. A rule is in effect from `effective_from` to `effective_to` **inclusive**. Because the split is stored with each line (AD-4), a rule change never alters receipts already saved.
- Implemented in `app/modules/receipts/allocation.py` as pure functions (no database), with `receipts/repository.py` loading the rules in effect for a date. The engine refuses, with a stable error code for the UI:
  - amounts of 0 or less, or with fractions of a cent (`AMOUNT_NOT_POSITIVE`, `AMOUNT_PRECISION`; BRL-14);
  - rule sets that do not add up to exactly 100.00 (`RULES_NOT_100`), do not have exactly one remainder rule (`REMAINDER_RULE_COUNT`), name a fund twice (`DUPLICATE_FUND`), or are empty on that date (`NO_RULES`).
- `schedule_problems()` checks a category's whole rule history (overlaps and gaps between periods). Step 6 uses it before a split change is saved.
- Checked against the workbook: it reproduces all 46 Sadaka ya Pamoja rows of `HAZINA - ORIGINAL COPY.xlsx` to the cent. The workbook multiplies by 0.58 and 0.42 without rounding; with whole-shilling amounts both shares are exact to the cent, so the rounding rule only matters for amounts with cents.

### 3.2 State machines

**Collection batch**
```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> SUBMITTED: submit (preparer)
    SUBMITTED --> DRAFT: reject (verifier, reason)
    SUBMITTED --> VERIFIED: verify (different user, cash count matches or difference explained)
    VERIFIED --> POSTED: post (treasurer; period must be OPEN)
    POSTED --> [*]
    note right of POSTED: Read-only. Corrections only by voiding a receipt\nand issuing a new receipt in a new batch.
```

**Fund request** (follows *Fomu ya Maombi ya Fedha*)
```mermaid
stateDiagram-v2
    [*] --> SUBMITTED: 1. Applicant
    SUBMITTED --> DEPT_APPROVED: 2. Department Elder approves
    SUBMITTED --> REJECTED: Elder rejects
    DEPT_APPROVED --> FUNDS_CONFIRMED: 3. Treasurer "Fedha ipo"
    DEPT_APPROVED --> FUNDS_UNAVAILABLE: 3. Treasurer "Fedha haipo"
    FUNDS_UNAVAILABLE --> FUNDS_CONFIRMED: re-check later
    FUNDS_CONFIRMED --> APPROVED: 4. Pastor approves (amount)
    FUNDS_CONFIRMED --> REJECTED: 4. "Sijaidhinisha"
    FUNDS_UNAVAILABLE --> REJECTED
    APPROVED --> DISBURSED: 5. Treasurer pays → creates Payment Voucher
    DISBURSED --> RECEIVED: 6. Recipient acknowledges amount
    RECEIVED --> RETIRED: optional retirement (spent / returned)
    SUBMITTED --> CANCELLED: applicant cancels
    REJECTED --> [*]
    RETIRED --> [*]
    RECEIVED --> [*]
```
Rules: the same user cannot act at two consecutive steps or approve their own request. Amount disbursed must not exceed amount approved. Disbursal requires a local fund balance at least equal to the amount.

**Membership transfer (OUT)**: `REQUESTED → BOARD_APPROVED → LETTER_SENT → COMPLETED` (member status → `TRANSFERRED_OUT`), or `REJECTED` / `CANCELLED`. **Transfer IN**: `REQUESTED → COMPLETED` (member created or reactivated with `TRANSFER_IN`).

**Asset disposal**: `REQUESTED` (asset → `PENDING_DISPOSAL`) → `APPROVED` / `REJECTED` (asset back to `ACTIVE`) → `COMPLETED` (asset → `DISPOSED`; optional proceeds receipt).

**Payment voucher**: `DRAFT → APPROVED → POSTED`, or `→ VOID`. A voucher created from a fund request starts as `APPROVED`, because the approval already happened in the request.

**Budget**: `DRAFT → APPROVED`. A revision creates a new revision number in `DRAFT`. Approving it marks the previous revision as `SUPERSEDED`.

### 3.3 Report calculations

**Taarifa ya Mwezi (monthly Conference report)**
- Columns: every Saturday of the month (4 or 5, like the workbook's week blocks, so an empty week shows as zeros), plus **JUMLA**. A batch belongs to the week ending on the Saturday on or after its date (as in collected-vs-banked), so a midweek batch in the last days of a month can fall in the next month's report.
- Only `POSTED` batches count. Batches of the month that are not posted are listed under the table (screen, PDF and Excel), so an incomplete report is not taken as final.
- *Fedha za Amana* rows: every active `CONFERENCE` fund account (an inactive one only if money landed in it), in display order → the stored allocations of the week's posted batches.
- *Zilizopelekwa Benki*: what active CONFERENCE deposits took from that week's posted batches. *Tofauti* = total − banked.
- *Fedha za Kanisa Mahalia*: the same for every `LOCAL` fund account.
- *Jumla ya Mapato* = Amana + Mahalia.
- The footer has signature lines for Mhazini, Mzee wa Kanisa and Mchungaji. Until leadership terms exist (Phase 3) the lines are blank, to be filled by hand.
- Needs `reports.financial` for the whole church (a department-limited grant is refused). `?format=pdf|xlsx` downloads are audited as `EXPORT` on entity `report`. Without WeasyPrint's system libraries the PDF request answers 503 `PDF_UNAVAILABLE`; JSON and Excel still work.

**Income & Expenditure vs Budget (YTD)**
- Report month *m*. Actual = Σ from January to *m*. Budget YTD = annual × *m* / 12 (BRL-13).
- Income variance = actual − budget. Expense variance = budget − actual. This keeps the workbook's sign convention.
- *Salio* = local income YTD − expenditure YTD (+ opening balance). *Salio Halisi Benki* = latest `bank_balance_snapshots` for the LOCAL accounts. Any reconciliation difference is highlighted.

**Department statement**: budget (expense line), requests (by status), posted vouchers, earmarked income (fund accounts linked to the department), and fund balance.

### 3.4 Scheduled jobs

| Job | Schedule | Action |
|---|---|---|
| Asset expiry alerts | Daily 06:00 | Assets not disposed whose `expiry_date` is within `expiry_alert_days` are announced once as expiring and once more when the date has passed (`asset_expiry_notices`; a new expiry date starts over). Each announcement is an in-app notification, in the user's language, for asset managers, the readers of the asset's department and the custodian's linked user; with SMTP set up, each recipient with an email address gets one message a day listing them |
| Pending approval reminders | Daily 08:00 | Remind approvers about requests waiting more than 2 days (**not built yet**; the dashboard's *Waiting for you* lists them) |
| Database backup | Daily 02:00 | Run the dump, encrypt it, rotate old copies (DB doc §8); a systemd timer, not the scheduler |
| Refresh token cleanup | Daily 03:30 | Delete refresh tokens expired more than a day ago |

The scheduler (`python -m app.jobs`, `cfm-scheduler.service`) checks every minute. A job is due once its church time has passed and it has not run that day; it claims the day with a `job_runs` row (unique per job and day), so it runs once even after a restart or with a second scheduler, catches up after downtime, and its outcome (OK or FAILED with the error) is kept. Mail uses the church's SMTP account through the standard library; without `SMTP_HOST` the notifications stay in the app.

---

## 4. Frontend Design (React + Tailwind CSS)

### 4.1 Structure

```
frontend/
├── src/
│   ├── main.tsx, App.tsx, router.tsx
│   ├── api/                 # typed client (generated from OpenAPI), query keys
│   ├── auth/                # AuthProvider, ProtectedRoute, <Can permission="...">
│   ├── components/ui/       # Button, Input, MoneyInput, DateInput, Select, Combobox, Table,
│   │                        # Modal, Badge, StatusPill, Tabs, Toast, EmptyState, ConfirmDialog
│   ├── components/layout/   # AppShell (sidebar + topbar), PageHeader, Breadcrumbs
│   ├── features/
│   │   ├── dashboard/  members/  transfers/  baptisms/  departments/  leadership/
│   │   ├── assets/  receipts/  banking/  requests/  vouchers/  budgets/
│   │   ├── reports/  settings/  users/  audit/  imports/
│   ├── hooks/               # useDebounce, usePermission, useOfflineQueue
│   ├── i18n/                # sw.json, en.json
│   ├── lib/                 # money (decimal.js), date (date-fns), formatters
│   └── styles/index.css     # Tailwind entry + theme tokens
└── vite.config.ts
```

### 4.2 Navigation and screens

| Sidebar section | Screens |
|---|---|
| **Dashboard** | KPI tiles (this week, month, YTD; Conference vs local), 12-month trend chart, pending approvals, expiring assets (expired and expiring counts, the soonest, link to the filtered register), membership counts |
| **Waumini / Members** | Member list (search, filters, export) · Member profile (tabs: Details, Household, Giving, Leadership, Transfers, History) · Register member (with duplicate warning) · Households |
| | Transfers list and wizard (In/Out) · Baptism events → add candidates |
| **Idara / Departments** | Department list with current leader · Department detail (leaders, budget vs spend, assets, requests) |
| **Uongozi / Leadership** | Terms · Term editor (positions grid → pick member) · Leadership history |
| **Mali / Assets** | Asset register (filters; red/amber expiry badges) · Asset detail (history, attachments) · Disposal requests |
| **Hazina / Finance** | **Weekly Collections** (batch list → receipt grid) · Deposits · Remittances · Bank balances |
| | **Fund Requests** (My requests, Awaiting my action, All) · Payment Vouchers |
| | Budgets · Month close |
| **Ripoti / Reports** | Report catalog → parameters → preview → PDF/Excel |
| **Mipangilio / Settings** | Church profile · Income categories and splits · Fund accounts · Bank accounts · Asset categories · Positions · Users and roles · Audit log · Import |

Menu items and actions are shown or hidden by permission. The server enforces permissions on every request regardless.

### 4.3 Key screen: Weekly receipt grid

Built to be as fast as the Excel sheet:

```
┌ Wiki inayoishia: 06/12/2026  Batch #48  [DRAFT]           Cash counted: 1,245,500  Δ 0.00 ┐
│ #  Giver (type-ahead)     Rec.No   │ Zaka   Pamoja  Makambi  S.Zing │ Majengo Kwaya … SS  │ Konf.   Kanisa  Jumla │
│ 1  SHEMASI MKUU (anon)    1341121  │   –    12,800     –        –    │   –      –        │ 7,424  5,376  12,800  │
│ 2  Yusuph Singano  [M]    1341122  │ 2,500     –       –        –    │ 2,500    –        │ 2,500  2,500   5,000  │
│ …                                                                                                   │
│ TOTALS                             │ …      …       …        …      │ …       …         │ …       …      …     │
└ [Save draft]  [Submit for verification]                                                          ┘
```

- Columns are generated from `income_categories` (grid group CONFERENCE first, then LOCAL), in display order.
- Calculated columns (58%, 42%, Conference, Local, Total) are read-only. They update live in the client using the same allocation logic, and the server's result always wins.
- Keyboard: Tab/Enter moves to the next cell, Ctrl+Enter adds a row, `/` focuses the giver search. Pasting from Excel is supported.
- The receipt number is checked for uniqueness as you type, and a suggestion is offered (last number + 1).
- Autosave every 10 s to the server. If offline, rows are queued in IndexedDB, sent with an `Idempotency-Key`, and a banner shows the sync status.
- On a large screen the grid uses a virtualized table (TanStack Table + virtual rows).

### 4.4 UI/UX guidelines
- Tailwind theme tokens: primary colour (church blue), semantic success/warning/danger, neutral greys. Dark mode is optional.
- Money is right-aligned with tabular numbers and formatted `1,234,500.00`. Dates are `DD/MM/YYYY`.
- Status pills use consistent colours: Draft (grey), Submitted (blue), Verified/Approved (indigo), Posted/Completed (green), Rejected/Void (red), Pending disposal / Expiring (amber).
- Accessibility: WCAG 2.1 AA contrast, labels on every input, focus rings, and full keyboard support.
- Responsive layout: the sidebar collapses on tablets; approvals and member lookup work on phones.
- Language switch (Kiswahili / English) in the top bar, saved per user.

### 4.5 State and data
- **Server state**: TanStack Query, with cache invalidation after mutations.
- **Forms**: React Hook Form + Zod schemas that mirror the API validation.
- **Auth state**: access token in memory; refresh token in an httpOnly cookie; silent refresh before expiry.
- **Money**: `decimal.js` for client-side calculations. JavaScript `number` is never used for money.

---

## 5. Reports and Documents Output

| Output | Technique |
|---|---|
| PDF (reports, transfer letter, baptism certificate, fund request form, receipt) | Jinja2 HTML templates + **WeasyPrint** (A4, church letterhead from the profile logo) |
| Excel | **openpyxl**. The Weekly Collection and Taarifa ya Mwezi exports keep the workbook's familiar layout, with values only and no fragile formulas |
| On-screen | The same JSON data rendered as React tables and charts (Recharts) |

---

## 6. Internationalization
- UI strings: `i18n/sw.json`, `i18n/en.json` (react-i18next). The default is **Kiswahili**.
- Reference data has both `name_sw` and `name_en` columns; the UI picks the one for the user's language.
- Official reports for the Conference are produced in Kiswahili, using the workbook's headings.

---

## 7. Error Handling and Logging
- The API returns problem+json `{type, title, status, detail, code, errors[]}`. Error codes such as `BATCH_NOT_DRAFT`, `PERIOD_CLOSED`, `SELF_APPROVAL_FORBIDDEN` and `INSUFFICIENT_FUNDS` are translated in the UI.
- Structured JSON logs (structlog) with `request_id`, user ID and latency. Personal data and amounts are never written to application logs; the audit log is the record of business changes.
- The frontend has an error boundary with a friendly message and the request ID for support.

---

## 8. Deployment

```mermaid
flowchart TB
    subgraph Host["VPS or on-premise server: Ubuntu 24.04, native install"]
        N["Nginx<br/>:443"] --> F["frontend static build<br/>/opt/cfm/current/frontend/dist"]
        N --> B["cfm-api.service<br/>Gunicorn + Uvicorn workers, 127.0.0.1:8000"]
        B --> M[("MariaDB 11.8<br/>127.0.0.1:3306")]
        J["cfm-scheduler.service<br/>(same release as the API)"] --> M
        B --> V[("/var/lib/cfm/uploads")]
    end
    Internet((Users)) --> N
    J --> OFF[("Off-site encrypted backups")]
```

- **Native installation, no Docker** (client decision, 2026-12-07): software from apt, the API and scheduler run as systemd services under an unprivileged `cfm` user. Full steps in the [Deployment Guide](06-Deployment.md).
- Environments: **dev** (MariaDB installed locally, API and SPA with hot reload), **staging** (a second installation restored from a production backup, for UAT), **production**.
- CI (GitHub Actions): lint (ruff, oxlint, prettier), type-check (mypy, tsc), tests (pytest, vitest), build check, dependency scanning. A release is a git tag on a commit that passed CI; it is installed on the server by `deploy/scripts/deploy.sh` (Deployment Guide §4), a manual step.
- Configuration comes from environment variables (`.env`, never committed). See the Security Document §8.
- Configuration on the server lives in `/etc/cfm/cfm.env`.
- Database migrations (`alembic upgrade head`) run as a release step, after a backup and before the new release is switched live.

---

## 9. Testing Strategy

| Level | Tools | Focus |
|---|---|---|
| Unit | pytest | Allocation engine (rounding, remainder, effective dates), state machines, maker-checker, YTD budget maths |
| API / integration | pytest + httpx against a local MariaDB (CI: MariaDB service) | Permissions per endpoint, transactions, constraints, closed-period rejection |
| Frontend unit | Vitest + Testing Library | Receipt grid calculations, forms, permission rendering |
| End-to-end | Playwright | Enter batch → verify → post → deposit → monthly report; fund request full chain; transfer out; asset disposal |
| Reconciliation | Import test | Import a real month from `HAZINA - ORIGINAL COPY.xlsx` and compare weekly totals (known differences come from the P1–P4 formula errors) |
| UAT | Treasurer, Clerk, Pastor | Run one month in parallel with Excel before cut-over |

---

## 10. Delivery Phases

| Phase | Scope |
|---|---|
| 1 | Auth, users/roles, church profile, departments, members, households, finance configuration, weekly receipting, deposits, Taarifa ya Mwezi |
| 2 | Fund requests, payment vouchers, budgets, YTD statement, month close, remittances, dashboard |
| 3 | Transfers, baptisms, leadership terms, assets and disposals, expiry alerts |
| 4 | Excel historical import, giving statements, PDF letters and certificates, offline receipt entry, SMS/email notifications |
