# CFM App — Project Status and Tracking

| Item | Value |
|---|---|
| Last updated | 2026-12-16 |
| Deployment | **Native install** on Ubuntu 24.04 with systemd, **no Docker** (decided 2026-12-07); see [06-Deployment.md](06-Deployment.md) |
| Current phase | Phases 1 and 2 built and tested (acceptance with the treasurer pending); Phase 3 built (steps 18–22 done; email alerts wait for the scheduler, G8) |
| Working branch | `phase-1/foundation` (ahead of `main`), pushed to GitHub (history rewritten 2026-12-16, D1) |
| CI | Runs on every push to `main` and the `phase-*` branches, on pull requests, and by hand; first run 2026-12-16 (§2) |

Update this file whenever a step finishes, a decision is made or a gap is found.

Status key: ✅ done · 🟡 in progress / partly done · ⬜ not started · ⛔ blocked

---

## 1. Phase 1 progress

Phase 1 scope (System Design §10): auth, users/roles, church profile, departments, members, households, finance configuration, weekly receipting, deposits, Taarifa ya Mwezi.

| Step | Work | Status | Commit | Notes |
|---|---|---|---|---|
| 0 | Requirements, design, security, database and stack documents | ✅ | `fdaf8f7` | Church sign-off still pending (§3) |
| 1 | Repo setup: FastAPI backend, React + Tailwind frontend, deploy files, CI | ✅ | `77ed04e` | Docker deploy files replaced by native ones in step 3b |
| 2 | Phase 1 database: 25 tables, reporting views, per-table privileges, reference data | ✅ | `d979d30`, `c26e2b4` | Verified on MariaDB 11.8: up/down/up, no model drift |
| 3 | Login, sessions, MFA, roles and permissions, user admin, audit log API | ✅ | `6ef71d5` | Backend only; gaps in §4 |
| 3b | Native deployment files: systemd units, Nginx site, MariaDB config, `deploy.sh`, `backup.sh`, `restore.sh`; remove Docker files and the CI image job | ✅ | "Add native deployment files" | G11–G13 fixed. Scripts not yet run on Ubuntu (G14) |
| 4a | Frontend login, password change, MFA enrolment screens | ✅ | "Add sign-in, password change and two-step setup screens" | Generated API client (G9). Not yet tried in a browser against the live API (G17) |
| 4b | Receipt allocation engine (58/42 split, rounding remainder, effective dates), tests first | ✅ | "Add the receipt allocation engine" | Matches all 46 Sadaka ya Pamoja rows of the workbook to the cent. P1–P5 are total-formula errors: they matter for the import (Phase 4), not for the engine |
| 5 | Church profile, departments, members and households API + screens | ✅ | "Add church profile, departments, members and households API", "Add member, household and settings screens" | Screens: member list (search, filters, Excel export), register/edit with duplicate warning, profile with status change and change history, households, church profile, departments; navigation by permission. Tested with a mocked API only (G17) |
| 6 | Finance configuration API + screens (categories, fund accounts, split rules, bank accounts) | ✅ | "Add finance configuration: categories, funds, split approvals, bank accounts" | A split change is a proposal the pastor approves (new tables, migration 0006); it may not start before existing rules or receipts, so history never changes. Tested on MariaDB 11.8 at port 3306 |
| 7 | Weekly receipt grid: batches, draft → submit → verify → post, void | ✅ | "Add the weekly receipt grid and batch workflow" | Whole-grid save with splits computed on the server; rows refused by a rule are named by row number. Giver type-ahead (members who may give, households), automatic `A-000001` numbers when no book number is typed, cash count by note and coin, difference needs a note to verify, preparer cannot verify, void with reason. Migration 0007 (DELETE on `receipts` for draft rows, RECEIPT sequence). Tested on MariaDB 11.8; screens with a mocked API only (G17) |
| 8 | Bank deposits and collected-vs-banked | ✅ | "Add bank deposits and collected-vs-banked" | A deposit goes to one account, so it is trust or local money; it covers parts of one or more VERIFIED/POSTED batches, the batch amounts must equal the typed slip total, and no batch can be banked beyond what it collected for that fund type. Void with reason (migration 0008). Collected-vs-banked by batch, by week and by month. Tested on MariaDB 11.8; screens with a mocked API only (G17) |
| 9 | Taarifa ya Mwezi report (screen, PDF, Excel) | ✅ | "Add Taarifa ya Mwezi: screen, PDF and Excel" | `GET /reports/monthly-conference?year=&month=&format=json\|pdf\|xlsx` (`reports.financial`, whole church only). Columns are the month's Saturdays; posted batches only, with the month's unposted batches listed as a warning; trust and local by fund account, Jumla, Zilizopelekwa Benki, Tofauti, Jumla ya Mapato; blank signature lines. PDF from a Jinja2 template with WeasyPrint (loaded only when asked: 503 `PDF_UNAVAILABLE` without Pango), Excel with openpyxl (values only). Downloads audited. Shared `app/core/exports.py`; the member export now also keeps `=`-text as text. Tested on MariaDB 11.8; the PDF itself is **not yet produced on this PC** (no Pango, G31); screens with a mocked API only (G17) |
| 10a | Phase 1 end-to-end browser tests (Playwright) | ✅ | "Add Playwright end-to-end tests for Phase 1" | `npm run e2e`: recreates a `cfm_e2e` database, starts the real API and screens, and drives Edge (Chromium in CI) through 12 journeys: Kiswahili default, wrong password, first sign-in with password change + two-step setup + recovery codes, menus by role, clerk registers a member, treasurer adds bank accounts, enters a Sabbath grid (member by type-ahead, visitor, 58/42 split), counts cash and submits, head deacon verifies, treasurer posts and banks trust and local money, collected-vs-banked is zero, pastor reads Taarifa ya Mwezi totals and downloads Excel, treasurer proposes a split and pastor approves. New CI job `e2e` |
| 10b | User acceptance with the treasurer | ⬜ | | Needs the church: one month in parallel with Excel, on the trial server (D10) |

## 1b. Phase 2 progress

Phase 2 scope (System Design §10): fund requests, payment vouchers, budgets, YTD statement, month close, remittances, dashboard.

| Step | Work | Status | Commit | Notes |
|---|---|---|---|---|
| 11 | Month close and reopen (`fiscal_periods`), closed-month check on every batch, receipt and deposit write | ✅ | "Add month close and reopen" | Migration 0009. A batch counts in the month of its Sabbath (the Saturday on or after its date); a deposit in the month of its date, and voiding it also needs its batches' months open. Close: the month is over (church time), every batch of it is posted, and every posted shilling of it is banked (trust and local). Reopen: administrator only, reason of at least 10 characters (who asked and why). Screen *Kufunga mwezi* with what still stops each month. Readable with `reports.financial` too |
| 12 | Fund requests (Fomu ya Maombi ya Fedha): request → elder → funds check → pastor/head elder | ✅ | "Add fund requests and their approval chain" | Migration 0010 (`fund_requests`, `fund_request_actions`). Numbers `FR-2026-0001` from a yearly `number_sequences` row made on first use (`app/core/numbers.py`, for PV numbers too). Nobody approves their own request; whoever did a step cannot do the next (a funds re-check by the same treasurer is allowed); approved amount ≤ requested; rejection needs a reason; the applicant withdraws before final approval. Who sees what: treasurer, approvers and payers see all; leaders, elders and finance readers their departments; everyone their own. `allowed` in the detail drives the buttons; `?awaiting=true` is the to-do list. The funds check shows local fund balances (budget and spending to date come with steps 13 and 15). Screens: list with *Waiting for me / Mine / All*, new request, request page with steps and actions. Disburse, acknowledge and retire move to step 13 with vouchers |
| 13 | Payment vouchers (from requests and direct), disburse → receive → retire, expenditure register (Matumizi) | ✅ | "Add payment vouchers and the Matumizi register" | Migration 0011 (`payment_vouchers`). Numbers `PV-2026-0001`. A direct voucher: treasurer prepares (DRAFT) → pastor or head elder approves (never the preparer) → treasurer posts. Paying a request makes its voucher already APPROVED by the request's final approval; the request goes DISBURSED → RECEIVED (applicant confirms, at most the amount paid) → RETIRED (spent + returned = received; returned money goes back to the fund). Payments only from active local funds and local bank accounts (BRL-06), dated today or earlier, in an open month; posting (and paying a request) needs the fund's balance (fund row locked). Fund balance = posted income − posted vouchers + money returned. Void with a reason; voiding a request's voucher before receipt puts the request back to APPROVED; after receipt it cannot be voided. Month close also waits for draft/approved vouchers of the month. The funds check now also shows the department's spending this fiscal year. Register *Matumizi* (`/reports/expenditure`, JSON or Excel): posted vouchers of a date range with totals by department. Screens: voucher list, new voucher, voucher page with signatures, pay/confirm/account dialogs on the request page, Matumizi page |
| 14 | Conference remittances and bank balances (Salio Halisi Benki) | ✅ | "Add Conference remittances and bank balances" | Migration 0012 (`conference_remittances`, `remittance_lines`, `bank_balance_snapshots`). A month owes the Conference the trust share of its posted batches (a batch counts in the month of its Sabbath, as in Taarifa ya Mwezi). A remittance names its month, the amount of each trust fund (never more than that month still owes for it), the date sent (in the month or later, not in the future, open month), an optional reference and trust bank account; the fund amounts must add up to the total. Void with a reason; the month owes the money again. `GET /remittances/outstanding` also gives what earlier months still owe. Bank balances: the treasurer records each account's statement balance on a day (again for the same day replaces it, audited as UPDATE); `/bank-balances/reconciliation?as_of=` sets the latest balance of each active account against the books, trust (posted trust income − remittances) and local (local fund balances) apart. Statement *Taarifa ya fedha za Konferensi* (`/reports/remittance?year=`, JSON or Excel): owed, remitted and outstanding by month and by fund, arrears from earlier years, the year's remittances. Reading needs `banking.manage` or `reports.financial` for the whole church. Screens: *Fedha za Konferensi* (send a month's money, list and void), *Salio halisi benki*, the statement |
| 15 | Budgets: draft, approve, revise, copy | ✅ | "Add budgets" | Migration 0013 (`budgets`, `budget_lines`). A fiscal year (named by the calendar year it starts in, church profile start month) has draft → approved (board minute; not by the one who prepared it; at least one line) budgets; an approved budget changes only through a revision (a draft copy with the next revision number; approving it supersedes the old one; one approved budget a year, enforced by a generated column under a unique key). Lines: income per fund (trust or local) or a named line without a fund, expense per department; a formula `PCT:<fund code>:<n>` makes a line n% of another fund's line (Makambi = 4% of Zaka, BR-BUD-03). A draft can be filled from another year's budget or actuals (posted income by fund, posted spending less returns by department; BR-BUD-05). The funds check now shows the department's approved budget for the year and what is left (BR-EXP-04). Readers: `budgets.*`, or `reports.financial` (a department-limited reader sees only their departments' expense lines, no totals). Shared sums for steps 15–17 in `budgets/actuals.py` and `budgets/fiscal.py`. Screens: budget list, new draft, draft editor with live totals and formula preview, read-only view, approve with minute, revise, copy |
| 16 | Income & Expenditure vs Budget (YTD) report | ✅ | "Add the Income & Expenditure vs Budget report" | `GET /reports/income-expenditure-budget?year=&month=&format=json\|pdf\|xlsx` (`reports.financial`, whole church only; downloads audited). From the first day of the fiscal year to the end of the chosen month: trust income by fund, local income by fund and named budget line, spending by department (posted vouchers less returns); each with actual, annual budget, budget to date (annual × m ÷ 12 with m from the report month, BRL-13; the workbook always used 7, P5) and variance (income: actual − budget; spending: budget − actual). Salio = local income − spending to date (opening balances come with the go-live import, G10); Salio Halisi Benki = latest statement balance of each active local account on or before the month end, with the difference and accounts with no balance. No approved budget: budget columns are zero with a warning. PDF (Jinja2/WeasyPrint) and Excel. Screen *Mapato na Matumizi* |

| 17 | Dashboard | ✅ | "Add the dashboard" | `GET /dashboard` for the signed-in user (BR-RPT-12), each part only for those allowed: **money** (whole-church `reports.financial`): this week (the Sabbath week, Sunday to Saturday), this month and fiscal year to date, trust and local income posted and spending (posted vouchers less returns), and the last 12 months; **waiting for you** by permission, others' work only: fund requests the user can move on, vouchers to approve / to post, batches to verify / to post, split proposals, draft budgets to approve; **membership** (whole-church `members.read`): active members and non-members. Screen: three period cards, a 12-month line chart (three series on one axis, validated colour order, legend and end labels, crosshair tooltip, arrow keys, table view), to-do links and the membership card. Replaces the placeholder that showed the API status |

## 1c. Phase 3 progress

Phase 3 scope (System Design §10): transfers, baptisms, leadership terms, assets and disposals, expiry alerts.

| Step | Work | Status | Commit | Notes |
|---|---|---|---|---|
| 18 | Leadership: positions, yearly terms, appointments, mid-term changes, history | ✅ | "Add leadership terms, positions and appointments" | Migration 0014 (`leadership_terms`, `positions`, `leader_appointments`, view `v_current_department_leaders`), seeded with the 9 church offices and Leader / Assistant / Secretary for every department (DB Design §5.3); a department added later gets the same three. A term is DRAFT → CURRENT → CLOSED, one current at a time (BRL-12). The clerk (`leadership.manage`) prepares next year as a draft, can fill it from another term as it stood at its end (BR-DEP-06; members no longer active and unused positions are left out and listed), then activates it: the term current until then closes the day before (never after its own end) and its leaders' service ends. Only active members are appointed (BR-DEP-08); a position's holder limit is enforced (a department head has one). In the current term a leader is never deleted: the appointment ends as RESIGNED or REPLACED with the last day (not in the future), a reason and an optional minute; a successor starts the next day and points to whom they replaced (BR-DEP-05). A draft's appointments can be removed. A member whose status leaves Active leaves their posts in the current term on the effective date (BRL-09). Everyone signed in reads terms, positions, a department's current leaders (BR-DEP-04; phone numbers only for whole-church member readers) and history by member or department (BR-DEP-07). Screens: *Uongozi* (terms), term editor (church officers, then each department folded with its leader in the summary; appoint with a member search, step down / replace, remove from a draft, copy, activate, close), *Nafasi za uongozi* settings, and the member profile's leadership section. e2e spec `11-leadership` |
| 19 | Transfers in and out, other churches, transfer letter | ✅ | "Add membership transfers in and out" | Migration 0015 (`membership_transfers`; one open transfer per member through a generated `open_flag` with a unique key). **Out**: REQUESTED → BOARD_APPROVED (vote date and minute required; the letter number `BU-<year>-NNNN` is given here) → LETTER_SENT → COMPLETED when the other church confirms; only then does the member become Transferred out (BR-TRF-03), with a status-history row, and leaves any current leadership post. Only an active member transfers out. **In**: REQUESTED → COMPLETED for a known record (non-member, inactive or transferred out) or a new person, registered on the way as a non-member with the previous church; completion makes them Active with join method Transfer in, join date and previous church (BR-TRF-05). A request is rejected (from REQUESTED) or withdrawn (any open step) with a reason. Dates are never in the future nor before the step before. The receiving church is chosen from the other-churches list or added in the same dialog. Transfer letter (*Barua ya Uhamisho*, Kiswahili, A4 PDF) from BOARD_APPROVED on, signed by the current Clerk from leadership with a return slip (BR-TRF-04); download audited. `transfers.manage` changes; whole-church member readers (pastor, elders) read. Screens: *Uhamisho* list (direction, in progress only), new transfer dialog (out / in), transfer page with its steps and the letter, the member profile's transfer history (BR-TRF-07); the member search moved to a shared `MemberPicker`. e2e spec `12-transfers` |
| 20 | Baptism events and candidates, certificate | ✅ | "Add baptisms and baptism certificates" | Migration 0016 (`baptism_events`, `baptism_records`; one record per member, certificate numbers unique). A baptism is recorded once it took place (date not in the future), with place and officiating pastor (BR-BAP-01). Each person added becomes an Active member who joined by baptism, with the event's date as join and baptism date and its place and pastor on their record (BR-BAP-02): a new person is registered on the way; a known record (non-member such as a child or adherent, inactive or removed) is linked instead, with a status-history row "Baptized" (BR-BAP-03). Each gets a certificate number `UB-<year>-NNNN` from the event's year and a Kiswahili *Cheti cha Ubatizo* (A4 landscape PDF) naming the pastor and the current Clerk; download audited (BR-BAP-04). Once people are recorded only the event's notes can change. Baptisms by period with their total on screen (BR-BAP-05; the printed membership report stays with G35). `baptisms.manage` changes and prints; whole-church member readers read. Screens: *Ubatizo* list (period, total), record a baptism, the baptism page with its people and certificates, add a person (new or known), correct the details, and the member profile's baptism section. e2e spec `13-baptisms` |
| 21 | Assets: register, custody changes, disposals with approval | ✅ | "Add the asset register and disposals" | Migration 0017 (`asset_categories` seeded with 7 categories, `assets`, `asset_events`, `asset_disposals`). The treasurer or administrator (`assets.manage`) registers an asset; its tag comes from the category (`MKG-MUS-0001`, BR-AST-01). The expiry date is optional and, when given, says what expires (a database check, BR-AST-02, BRL-11). Changes of condition, location, keeper, status and expiry are kept as history entries with an optional note (BR-AST-04). Who sees what: readers of the whole register see everything, a department leader their department's assets, a custodian the assets in their care (their user account linked to the member keeping them), who may change only condition and location. The register filters by text, category, status and "expiring within the church's alert days or expired", shows red/amber expiry badges (BR-AST-03 on screen) and the listed assets' total value (BR-AST-07). Disposal (BR-AST-05): requested with method, reason and expected proceeds (asset Pending disposal) → approved by the Pastor or Head Elder with the board minute, or rejected with a comment (asset back to the status it had) → completed with date, proceeds (required for a sale) and buyer or recipient (asset Disposed, never changed again, BRL-10); the manager may withdraw it before completion. One disposal at a time per asset, and none after one completed (generated column under a unique key). Screens: *Mali* register, asset page (details, history, disposals with their steps), register/change dialog, custodian's condition-and-location dialog, request disposal, *Uondoaji wa mali* (in progress; completed in a period with total proceeds), *Makundi ya mali* settings. Dialogs taller than the window now scroll. e2e spec `14-assets` |
| 22 | Expiry alerts (dashboard; email later) | ✅ | "Add expiry alerts to the dashboard" | BR-AST-03 on the dashboard: `GET /dashboard` gains **asset_alerts** for asset readers, within what they may see (whole register, their department, or the assets in their care): the church's alert days, how many have expired and how many expire within them, and the 10 soonest (expired first). Disposed assets are left out. Card *Mali zinazohitaji kuangaliwa* with red/amber counts, the assets with their expiry badges and a link to the register filtered to them (`/assets?expiring=1`); "no asset expires in the next N days" when there are none. *Waiting for you* gains disposals to decide (approvers, others' requests only) and approved disposals to complete (`assets.manage`), linking to *Uondoaji wa mali*. Email alerts wait for the scheduler (G8). e2e spec `14-assets` checks the pastor's dashboard |

### Later phases (System Design §10)

| Phase | Scope | Status |
|---|---|---|
| 2 | Fund requests, payment vouchers, budgets, YTD statement, month close, remittances, dashboard | ✅ built (§1b); acceptance with the treasurer pending |
| 3 | Transfers, baptisms, leadership terms, assets and disposals, expiry alerts | ✅ built (§1c); email expiry alerts wait for the scheduler (G8) |
| 4 | Excel historical import, giving statements, PDF letters/certificates, offline receipt entry, SMS/email | ⬜ |

---

## 2. Test and verification status

| Check | Result | Where it runs |
|---|---|---|
| Backend unit tests (schema conventions, reference data, security helpers, settings, CLI, allocation engine, text/phone helpers, settings for root on development PCs, report weeks, Excel layouts and formula-safe cells, PDF template escaping, dashboard months, transfer letter and baptism certificate templates) | 397 pass, 1 skip (PDF printing: no Pango on this PC; CI requires it with `REQUIRE_PDF=1`) | Anywhere |
| Backend integration tests (DB rules as `cfm_app`, 19 auth/user API tests, 4 allocation tests, 20 church/department/member/household API tests, 6 finance configuration API tests, 7 receipt batch API tests, 2 deposit API tests, 3 monthly report API tests, 3 month-close API tests, 5 fund request API tests, 4 payment voucher API tests, 4 remittance and bank balance API tests, 5 budget API tests, 4 income & expenditure report API tests, 4 dashboard API tests, 3 leadership API tests, 3 transfer API tests, 2 baptism API tests, 4 asset API tests) | 110 pass and 8 skip on this PC (root account: the limited-account privilege tests skip). The step 6–22 tests and the grants of migrations 0006–0017 have **not yet run as `cfm_app`**; CI does that on first push. Budget and leadership tests take a free far-future year (2030–2100); a session fixture clears those years first with the migration account, since on a reused database they had run out and the budget tests were silently skipping | Needs a migrated MariaDB; skip otherwise |
| `alembic check` (models vs migrations) | No drift | Needs MariaDB |
| Allocation engine vs the workbook's own 58/42 cells | 46 of 46 rows equal (one-off check; the workbook is not in the tests, PDPA) | Dev PC with the workbook |
| Migration round trip (upgrade → downgrade → upgrade) | Clean | Needs MariaDB |
| Frontend lint, types, build, `npm audit` | Pass | Anywhere |
| Frontend tests: sign-in, two-step code, rate limit, forced password change, two-step enrolment, idle sign-out, token refresh and retry, dashboard; permission-gated navigation, member list search and filter, registration with validation and duplicate warning, server rule errors, profile and status change, language saved to the profile, church profile, departments, households; finance navigation, category list, split proposal with total check and server errors, pastor approval and rejection, no self-approval, bank account last 4 digits; member edit form shows saved choices; batch list and new Sabbath batch, grid entry with giver type-ahead and Enter-to-next-row, row errors from the server, amount check, cash count by denomination, verification by another user with a difference note, preparer not offered verification, posting and voiding; deposit list, new deposit with slip-total and left-to-bank checks, server refusal, void with reason, read-only for the pastor, collected vs banked by week and batch; Taarifa ya Mwezi table, unposted-batch warning, Excel download, PDF-unavailable message, hidden from a department leader; month close with what still stops a month, close confirmation, reopen by the administrator with a reason, hidden from the clerk; new fund request limited to the leader's department, funds check with fund balances, approval above the amount requested and server refusals; paying a request from local funds only with the approved-amount check, accounting for the money with the amount returned worked out; new voucher with required fields and local funds only, preparer not offered approval, refusal for lack of money, void with a reason, Matumizi register with department totals; remittance amounts filled with what each fund still owes and capped by it, the pastor reads without recording, void with a reason, the year statement by month and fund; bank balances against the books with missing accounts, a negative statement balance recorded; budget draft with a formula line and named income, approval with the board minute, budget list and new draft; income & expenditure against budget with negative variances marked, the budget link, bank comparison, no-budget warning, hidden from a department leader; dashboard periods, trend chart by keyboard and as a table, to-do links, membership, a department leader's limited view; appointing an active member found by search in a draft, a mid-term replacement with successor and reason (and the server's refusal), copying a term with the left-out list, leaders read-only without `leadership.manage`; transfers list, recording a transfer out with a new church, a transfer in of a new person, steps and letter on the transfer page; baptisms by period with the total, recording a baptism, adding a new person and a known record (with the server's refusal), notes-only correction, read-only for the pastor; asset register with expiry badges, total and the expiring filter, registering an asset (expiry needs what expires), requesting a disposal, approval needing the board minute (with the server's refusal), custodian limited to condition and location, a disposed asset's history without actions; the dashboard's asset alerts (expired and expiring counts, links, the filtered register) and disposal to-do links, and its message when none expire | 108 pass | Anywhere |
| `frontend/openapi.json` and `src/api/schema.d.ts` up to date | Checked in CI | CI |
| End-to-end browser tests (Playwright, real API and MariaDB) | 40 pass (Edge on this PC); files run in number order (`01-auth` … `14-assets`) | Needs MariaDB; CI job `e2e` with Chromium |
| ruff, mypy (strict), bandit, pip-audit, npm audit | Clean | Anywhere |
| CI on GitHub | **Not run yet** | First push |
| Deploy scripts: bash syntax (`bash -n`), settings-file loader | Pass | Anywhere with bash |
| Deploy scripts: shellcheck | **Not run yet** (CI job `deploy-scripts` added) | CI |
| Native installation on Ubuntu (Deployment Guide), backup and restore | **Not done yet** (G14) | Needs a test server or VM |

Local database testing so far used a portable MariaDB 11.8.10 in a temporary folder (port 3316). Developers should now install MariaDB 11.8 natively (Deployment Guide §9).

---

## 3. Decisions needed

### From the project owner

| # | Decision | Why it matters | Status |
|---|---|---|---|
| D1 | Remove `HAZINA - ORIGINAL*.xlsx` from the GitHub repo and its history | They contain real giver names and amounts (PDPA 2022); the repo is **public** on GitHub and they were in it from 2026-12-04 | 🟡 2026-12-16: removed from every commit of `main` and `phase-1/foundation` and force-pushed; `.gitignore` refuses workbooks; the files and a bundle of the old history are kept outside the repo (`cfm-private/`). **Still to do by the owner**: GitHub keeps the old commits reachable by their id for a while, so ask GitHub Support to purge cached views (or delete and recreate the repository: it has no forks), or make it private; and decide with the church whether the exposure must be reported under the PDPA |
| D2 | Push `phase-1/foundation` and open a pull request | Runs CI for the first time | 🟡 Pushed 2026-12-16; CI now runs on pushes to the branch too. The pull request is still to open (on GitHub, "Compare & pull request") |
| D3 | ~~Install Docker Desktop~~: replaced. Deployment is a native install, no Docker | — | ✅ Decided 2026-12-07 |
| D7 | Confirm the server OS is Ubuntu Server 24.04 LTS (the guide assumes it) and where it runs (cloud VPS or on-premise PC) | Windows Server would need a different app server and PDF setup | ⬜ Open |
| D8 | Install MariaDB 11.8 natively on the development PC | Needed for integration tests and running the app locally | ✅ Done 2026-12-08 (11.8.10 on port 3306) |
| D9 | Who holds the backup private keys (suggested: Treasurer and Pastor, one key each) and where the monthly off-site copy goes | Without a key no backup can be restored; with the key on the server a stolen backup could be read | ⬜ Open: needed before go-live |
| D10 | A test Ubuntu 24.04 VM or spare PC for a trial installation | Closes G14 before a real server is set up | ⬜ Open |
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
| Q5 | Does the Conference need any format other than the printed report? | Step 9 built the printed (PDF) and Excel forms; anything else is extra work |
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
| G7 | ~~Backup and restore scripts not written~~ ✅ written in step 3b; a restore has not been tested yet (part of G14) | DB Design §8 | Quarterly restore test after go-live |
| G8 | Scheduler (`app.jobs`, APScheduler) not built; `cfm-scheduler.service` is shipped but not enabled. The first job waiting for it: email alerts for expiring assets (BR-AST-03; the dashboard alerts are built, step 22) | System Design §3.4 | When the first job is needed; then add APScheduler and enable the unit |
| G9 | ~~Hand-written fetch wrapper instead of the generated client~~ ✅ fixed in step 4a | Tech Stack §1 | — |
| G10 | `opening_balances` table for go-live balances not created | DB Design §4 | Before go-live / with import |
| G11 | ~~`deploy/` held Docker files; no native unit files or scripts~~ ✅ fixed in step 3b | Deployment Guide | — |
| G12 | ~~Migrations granted to `'cfm_app'@'%'`~~ ✅ fixed in step 3b: host is the `DB_APP_HOST` setting (default `localhost`, validated); CI uses `%` | Deployment Guide §3.3 | — |
| G13 | ~~`.env.example` had container-era values and inline comments (systemd rejects those)~~ ✅ fixed in step 3b | Tech Stack §3.2 | — |
| G14 | Deploy files and scripts have not been run on Ubuntu: `deploy.sh`, `backup.sh` (incl. `mariadb-dump --master-data=2` and the `SHOW CREATE ROUTINE` grant), `restore.sh`, the Nginx site (nginx 1.24), the systemd sandboxing | Deployment Guide | Trial install on a VM (D10) before any real server |
| G15 | A failed backup only shows in journald; nobody is alerted | Security §7.3 | With G4 (notifications), or an `OnFailure=` mail unit |
| G16 | Kiswahili screen text was written by the developer, not checked by a native speaker | System Design §6 | Church reviewer (e.g. the Clerk) reads through the screens at UAT, or sooner |
| G17 | ~~Screens tested with a mocked API only~~ ✅ mostly fixed in step 10a: the main journeys run in a browser against the live API. Not covered yet: households, member edit and status change, church profile and departments screens, receipt void, deposit void, PDF download | Tech Stack §3 | Add journeys when those screens change |
| G18 | ~~Language choice kept per device only~~ ✅ fixed in step 5: the switch also saves it with `PATCH /me` (best effort; the device choice still wins on that device) | System Design §4.4 | — |
| G20 | Department leaders (`members.read` limited to a department) are refused all member endpoints: members cannot be matched to departments until department membership exists | Security §4.2 | Step 18 records who *leads* a department, not who *belongs* to it, so this stays open: it needs a department membership list (not in the DB design). Decide with the church whether leaders need it |
| G21 | Member search has no department filter (BR-MEM-06) for the same reason | BRS BR-MEM-06 | As G20 |
| G22 | Member photo upload (BR-MEM-08, "could") not built | BRS | With attachments (Phase 3 assets) |
| G24 | Security §7.3 wants an alert when an allocation rule changes; changes are only in the audit log and the proposal history | Security §7.3 | With G4 (notifications) |
| G23 | ~~Member change history showed a household or previous church as its id~~ ✅ fixed: the history API adds `before_label`/`after_label` with the name | BRS BR-MEM-03 | — |
| G25 | Receipt grid has no offline draft: a power or network cut loses rows typed since the last save | System Design §4 (slow links) | Keep unsaved rows in `localStorage` per batch, or accept (save often) |
| G26 | Receipt PDF (`GET /receipts/{id}/pdf`) not built; the PDF machinery now exists (step 9) | System Design API catalog | Small addition when the church wants printed receipts (they use pre-printed books today) |
| G27 | Deposits are recorded per batch only: money banked that came from no batch (e.g. a late cash gift) cannot be recorded yet | BRS BR-BNK-02 | Accept for Phase 1 (enter it as a SPECIAL batch first); revisit with month close |
| G28 | Voiding a receipt after its batch was banked leaves banked above collected (a negative *Tofauti*); nothing warns the treasurer at the time | BRS BR-BNK-03 | Shown in collected-vs-banked; add a warning on void if wanted |
| G29 | Taarifa ya Mwezi signature lines are blank: the System Design wants them pre-filled with the current Treasurer, Elder and Pastor from leadership | System Design §3.3 | Leadership exists since step 18: Treasurer and Head Elder can now come from the current term. The pastor is appointed by the Conference and is no church office, so the name needs a place (church profile field, or a PASTOR position) |
| G30 | Report PDFs have no letterhead logo: the church profile has `logo_path` but no logo upload exists | System Design §5 | With attachments/uploads (Phase 3) |
| G31 | The Taarifa ya Mwezi PDF has not been looked at yet: this PC has no Pango, so the layout (A4 portrait, column widths, page breaks) is unchecked by eye | — | Open the PDF from the first CI run (or the trial VM, D10) and adjust the template; or install Pango through MSYS2 here |
| G32 | Exports have no 10-per-minute limit (Security §6) | Security §6 | With G2 (shared limiter) |
| G33 | Leadership list report (BR-RPT-10, `/reports/leadership?term_id=`, PDF and Excel) not built; the term page shows the same list on screen | BRS BR-RPT-10 | With the membership reports (BR-RPT-09) after transfers and baptisms |
| G34 | The transfer letter's pastor signature line is blank (as G29: the pastor's name has no place yet); the letter PDF has not been looked at (no Pango, as G31) | BR-TRF-04 | With G29 and G31 |
| G35 | Transfers and baptisms reports (`/reports/membership?type=transfers\|baptisms`, BR-RPT-09) not built; the transfers and baptisms lists show the same rows (baptisms with the period's total) on screen | BRS BR-RPT-09, BR-BAP-05 | With the membership reports, with G33 |
| G36 | A person added to a baptism by mistake cannot be removed from it (members are never deleted; the certificate number is used); the clerk changes the member's status instead. The baptism certificate PDF has not been looked at (no Pango, as G31) | BR-BAP-02, BR-BAP-04 | Decide with the clerk whether an undo (within the day, before any certificate is printed) is wanted |
| G37 | Sale proceeds are not yet receipted as local income linked to the disposal (BR-AST-06, "should"); the proceeds are recorded on the disposal only. Photos and documents for assets (BR-AST-08, "could") not built | BRS BR-AST-06, BR-AST-08 | Receipt link: add an "asset sale" receipt in the weekly grid or a direct receipt, then set `receipt_id`. Uploads with G22/G30 |
| G38 | Printed asset reports (`/reports/assets?type=register\|expiring\|disposed`, BR-RPT-11, PDF and Excel) not built; the register and disposals screens show the same lists with totals | BRS BR-AST-07, BR-RPT-11 | With the other reports (G33, G35) |
| G19 | The 30-minute idle sign-out is per browser tab; an active second tab does not keep the first one signed in | Security §3 | Accept (safer), or share activity between tabs with `BroadcastChannel` |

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
| **No Docker: native install on Ubuntu with systemd** (client decision) | New Deployment Guide; Tech Stack, System Design, Security, README |
| Member history (BR-MEM-03) is read from the audit log (field-level before/after), plus `member_status_history` for status changes; no separate history table | System Design §2.4 |
| Duplicate warning is advisory: the form calls `GET /members/duplicates` before saving and the clerk can still save (BR-MEM-07 is a "should") | System Design §2.4 |
| Phone numbers are stored normalized (`+255…`) so duplicates and searches match however they were typed | — |
| `PATCH /me` added: users set their own language and phone (fixes G18 on the API side) | System Design §2.4 |
| `tzdata` added as a dependency so "today in Tanzania" works on Windows development machines too | Tech Stack |
| Forms in step 4a use plain React state, not React Hook Form + Zod (System Design §4.5): three small forms did not justify the libraries. React Hook Form + Zod adopted in step 5 for the data-entry forms; the sign-in forms stay as they are | System Design §4.5 |
| Screens after sign-in are loaded on first visit (route code splitting): the first download fell from 195 kB to 151 kB gzipped | — |
| openapi-typescript runs from `frontend/tools/openapi/` with TypeScript 5 (it does not work with the app's TypeScript 7) | Tech Stack §1, README |
| Development PCs may run the app and migrations as `root` (grants skipped, privilege tests skipped); refused when `APP_ENV` is staging or production. This PC uses that, on a native MariaDB 11.8.10 at port 3306 | Deployment Guide §9 |
| Split changes go through `allocation_rule_proposals` (+ lines): proposed with `finance.config`, approved or rejected by another user with `finance.config_approve`; approval closes the open rules the day before and inserts the new ones. A new split may not start on or before an existing rule start or a week that already has receipts for the category | DB Design §3.5, System Design §2.4 |
| A new income category has no split until its first proposal is approved | DB Design §3.5 |
| Fund account code and type, category code and receipt section, bank account type and fund type are fixed once created (reports and deposits group by them) | System Design §2.4 |
| Backups encrypted with age to **public keys** held off the server, not a passphrase (age cannot read a passphrase unattended; a stolen backup is then unreadable) | Deployment Guide §3.4, §6; Security §8 |
| `DB_APP_HOST` setting for the host of the `cfm_app` account; `.env.example` gains `CFM_REPO_URL`, `DB_BACKUP_*`, `BACKUP_AGE_RECIPIENTS_FILE`, loses `CFM_DOMAIN`, `CFM_VERSION`, `DB_ROOT_PASSWORD`, `BACKUP_PASSPHRASE` | Deployment Guide §3.4; Tech Stack §3.2 (now points to `.env.example` instead of copying it) |
| `cfm_backup` also gets `SHOW CREATE ROUTINE` (for `--routines`) | Deployment Guide §3.3 |
| TLS certificate requested with certbot's webroot method before the CFM site is enabled | Deployment Guide §3.6 |
| Backup timer runs at 02:00 church time (`Africa/Dar_es_Salaam`) although the server clock is UTC | Deployment Guide §5 |
| Receipts are saved as a whole grid (`PUT /batches/{id}/receipts`); the per-receipt POST/PATCH/DELETE endpoints were dropped. Rows left out are deleted (DRAFT/REJECTED only), so `cfm_app` gets DELETE on `receipts` (migration 0007) | System Design API catalog, DB Design §6 |
| Batches are read by anyone with a `receipts.*` permission or `giving.read` (there is no `receipts.read` code); the giver type-ahead needs `receipts.write` | System Design API catalog |
| Automatic receipt numbers `A-000001…` from `number_sequences` (`RECEIPT`, year 0) when no pre-printed number is typed; the `A-` prefix keeps them apart from book numbers, which the gap report reads as digits only | DB Design §3.1 |
| Business-rule problems may carry extra members (`row`, `category_id`) so the grid can point at the row | System Design API catalog |
| A Sabbath batch must be dated on a Saturday and there is one per Saturday; other batch types have no such rule | System Design API catalog |
| Deposits are voided with a reason (`void_reason`, `voided_by`, `voided_at` added to `bank_deposits`, migration 0008), like receipts | DB Design §3.7 |
| A deposit's fund type is its bank account's; only VERIFIED or POSTED batches can be banked; the batch amounts must equal the slip amount; a batch cannot be banked beyond what it collected for that fund type; a slip number is used once per account among active deposits | System Design API catalog |
| Deposits and collected-vs-banked are readable with `giving.read` too (pastor, auditor), not only `banking.manage`: they hold totals, not individual giving | System Design API catalog |
| Collected-vs-banked covers VERIFIED and POSTED batches (money is banked before posting); a midweek batch counts in the week ending the next Saturday | System Design API catalog |
| `ReasonDialog` moved to `components/ui` (used by receipts and deposits) | — |
| Taarifa ya Mwezi columns are every Saturday of the month (4 or 5), not only weeks with posted batches; a batch belongs to the Saturday on or after its date; unposted batches of the month are listed on the report | System Design §3.3 |
| Signature lines on the report are blank until leadership exists (Phase 3) | System Design §3.3 |
| WeasyPrint is imported only when a PDF is asked for; without Pango the API answers 503 `PDF_UNAVAILABLE`. CI installs Pango and sets `REQUIRE_PDF=1` | Deployment Guide §9 |
| Excel exports never contain formulas: cells whose text starts with `=` are stored as text (instead of an apostrophe prefix, which would show and spoil phone numbers like `+255…`) | — |
| Report downloads (PDF, Excel) are audited as `EXPORT` on entity `report` with the report name, month and format | System Design §3.3 |
| `payment_vouchers.fund_request_id` has a plain index, not a unique key: a voided voucher may be followed by a new one for the same request; the service keeps one live voucher per request. `posted_by` added (who posted it) | Database Design §3.8 |
| A request's voucher is created APPROVED, its approver being whoever gave the request final approval; the treasurer then posts it | BR-EXP-05 |
| Month close also needs every voucher of the month posted or voided (`PERIOD_HAS_UNPOSTED_VOUCHERS`) | BR-PRD-01 |
| `conference_remittances` has `notes` and void columns (`void_reason`, `voided_by`, `voided_at`), as deposits do; recording a bank balance again for the same account and day replaces it | Database Design §3.7 |
| A remittance line can be at most what its month still owes for that fund; the remittance date is on or after the first of its month | BR-BNK-04 |
| Bank balance comparison: book trust = posted trust income − remittances sent; book local = local fund balances; both as of the day. Unbanked cash shows as a difference | BR-BNK-05, System Design §3.3 |
| `budget_lines` allows DELETE for the app account: a draft's lines are replaced whole on each save (only drafts change; the service checks) | Database Design §3.9 |
| A budget is approved only by someone other than its preparer, and only with at least one line | BR-BUD-02 |
| `positions.dept_key` (generated `IFNULL(department_id, 0)`) carries the unique key with `code`: church offices have no department, and NULLs never collide in a unique key | Database Design §3.3 |
| `leader_appointments.replaces_id` links a mid-term successor to the appointment they took over; checks keep `end_date` set exactly when the status is not ACTIVE | Database Design §3.3 |
| `v_current_department_leaders` is `SQL SECURITY INVOKER` and also gives position, appointment id, start date and order | Database Design §3.3 |
| Leadership is readable by anyone signed in (names and posts only; a department's leader phone numbers for whole-church member readers); changes need `leadership.manage`. Added `GET /leadership-terms/current`, `GET /leadership-history`, `DELETE /appointments/{id}` (draft terms only) | System Design API catalog |
| A new department gets Leader, Assistant and Secretary positions | System Design API catalog |
| Activating a term closes the current one the day before the new one starts (never after its own end), ending its active appointments as ENDED; the new term must start after the current one started | BR-DEP-02 |
| A member whose status leaves Active has their current-term appointments ended on the effective date | BRL-09 |
| Transfers are created with `POST /transfers/out` and `POST /transfers/in` (different bodies), and are readable by whole-church member readers as well as `transfers.manage` | System Design API catalog |
| `membership_transfers` gains `close_reason`, the generated `open_flag` with `uq_transfers_one_open`, and the check `in_steps` (a transfer in has no board or letter steps) | Database Design §3.2 |
| Asset categories have `is_active` (retired, never deleted) and a code of 2–6 capital letters that never changes; asset tags count per category (`number_sequences` code `ASSET_<code>`, year 0) | Database Design §3.4, §6 |
| `asset_disposals` gains `asset_status_before` (a rejected or withdrawn disposal restores it, not always Active), `closed_by`, `closed_at`, `cancel_reason`; `assets` an index on the custodian and a quantity check | Database Design §3.4, System Design §5 (state machine) |
| A disposal can be withdrawn by the manager (REQUESTED or APPROVED → CANCELLED); the approver is never the requester; approval needs the board minute and a rejection a comment; a sale needs its proceeds on completion | BR-AST-05 |
| The custodian's "own assets" means assets whose `custodian_member_id` is the member linked to their user account; the principal now records which role grants each permission so this applies only to the ASSET_CUSTODIAN grant | Security §4.2 |
| No separate `/assets/{id}/events`: the history comes with `GET /assets/{id}`. Added `GET /asset-disposals`, `/cancel`, `PATCH /asset-categories/{id}`, and `expiring=true` | System Design API catalog |
| Baptisms are recorded after they took place: the date is never in the future, and the people added become members at once. Once people are recorded only the event's notes change (their records carry its date, place and pastor) | BR-BAP-01, BR-BAP-02 |
| `baptism_records.certificate_no` is NOT NULL: the number is given when the person is added. Both baptism tables carry the usual `updated_at`/`created_by`/`updated_by`, and `baptism_records` an index on the event | Database Design §3.2 |
| A known record can be linked to a baptism when it is a non-member, inactive or removed; an active member, a deceased or a transferred-out record cannot (the latter comes back by transfer in) | BR-BAP-03 |
| Baptisms are readable by whole-church member readers as well as `baptisms.manage`; added `PATCH /baptism-events/{id}` and `GET /baptism-records?member_id=` | System Design API catalog |
| The letter number is given when the board approves an OUT transfer (the letter can be printed from then on), not when it is sent | BR-TRF-04 |
| A transfer-in of a new person registers them as a non-member first; they become Active only when the transfer completes | BR-TRF-05 |
| `GET /dashboard` gains `asset_alerts` (alert days, expired and expiring counts, the 10 soonest) and the to-do keys `disposals_approve` and `disposals_complete`; the asset register screen opens filtered with `?expiring=1` | System Design §5 (dashboard), BR-AST-03 |
| Vitest's root is pinned to the config folder with an upper-case drive letter: run from Git Bash (working folder `c:\…`) it otherwise loaded vitest twice and every suite failed with "failed to find the current suite" | — |

---

## 6. Change log

| Date | Change |
|---|---|
| 2026-12-06 | Docs committed (`fdaf8f7`). Steps 1–3 built on `phase-1/foundation`. |
| 2026-12-07 | This tracking file added. |
| 2026-12-07 | Deployment changed to a native install (no Docker). Deployment Guide added; docs updated; G11–G13 recorded. |
| 2026-12-07 | Step 3b: native deploy files and scripts; Docker files and CI image job removed; G11–G13 fixed; G14, G15, D9, D10 added. |
| 2026-12-07 | Step 4a: sign-in, password change and two-step setup screens; generated API client (G9 fixed); G16–G19 added. |
| 2026-12-07 | Step 4b: allocation engine with rule-set and schedule checks; reconciled with the workbook's 58/42 cells. |
| 2026-12-07 | Step 5 done: member, household and settings screens with React Hook Form + Zod; language saved to the profile (G18 fixed); G23 added. |
| 2026-12-08 | Development database moved to the native MariaDB on port 3306 with `root`; root-as-app allowed in development only. |
| 2026-12-08 | Development database: native MariaDB 11.8.10 on port 3306 (upgraded from 10.4), migrated, full suite passing. Step 6 done: finance configuration API and screens with pastor approval of split changes (migration 0006); G24 added. |
| 2026-12-08 | G23 fixed (names in member change history). |
| 2026-12-08 | Step 7 done: weekly receipt grid, cash count and batch workflow (migration 0007); vitest drive-letter fix; G25, G26 added. |
| 2026-12-08 | Step 8 done: bank deposits and collected-vs-banked (migration 0008); D8 closed; G27, G28 added. |
| 2026-12-09 | Step 9 done: Taarifa ya Mwezi on screen, as PDF (WeasyPrint) and Excel; CI installs Pango; G29–G32 added, G26 updated. |
| 2026-12-09 | Step 10a done: Playwright end-to-end tests and CI job; G17 mostly fixed. |
| 2026-12-09 | Phase 2 started. Step 11 done: month close and reopen (migration 0009). |
| 2026-12-09 | Step 12 done: fund requests and their approval chain (migration 0010). The month-close test no longer leaves a draft batch behind in the shared database. |
| 2026-12-09 | Step 13 done: payment vouchers, paying/receiving/accounting for fund requests, Matumizi register with Excel (migration 0011); month close waits for unposted vouchers; e2e spec `06-vouchers`. |
| 2026-12-09 | Step 14 done: Conference remittances, bank balances against the books, remittance statement with Excel (migration 0012); e2e spec `07-remittances`. |
| 2026-12-09 | Step 15 done: budgets with approval, revisions, formula lines and copy from a year's budget or actuals (migration 0013); department budget in the funds check; e2e spec `08-budgets`. |
| 2026-12-09 | Step 16 done: Income & Expenditure vs Budget year to date, on screen, PDF and Excel; e2e spec `09-income-expenditure`. |
| 2026-12-09 | Step 17 done: dashboard with period totals, 12-month trend, to-do list by permission and membership; Phase 2 built. e2e spec `10-dashboard`; specs 02 and 09 match the Month field exactly. |
| 2026-12-10 | Phase 3 started. Step 18 done: leadership positions, terms and appointments (migration 0014); e2e spec `11-leadership`; G20, G21, G29 updated, G33 added. Integration tests now free the far-future test years first (budget tests had been skipping on this PC). |
| 2026-12-10 | Step 19 done: membership transfers in and out with the transfer letter (migration 0015); e2e spec `12-transfers`; G34, G35 added. |
| 2026-12-14 | Step 20 done: baptism events, the people baptized and the baptism certificate (migration 0016); e2e spec `13-baptisms`; G35 widened to the baptisms report, G36 added. |
| 2026-12-14 | Step 21 done: asset register with history, custody, expiry badges and disposals with approval (migration 0017); dialogs scroll when taller than the window; e2e spec `14-assets`; G37, G38 added. |
| 2026-12-16 | Step 22 done: expiry alerts and disposal to-dos on the dashboard; Phase 3 built (email alerts wait for the scheduler, G8). |
| 2026-12-16 | D1: the treasury workbooks removed from the whole history (force-pushed) and refused by `.gitignore`; D2: branch pushed, CI runs on `phase-*` branch pushes and by hand. |
