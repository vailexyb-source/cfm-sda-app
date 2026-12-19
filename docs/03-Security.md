# CFM App — Security Document

| Item | Value |
|---|---|
| Version | 1.0 (Draft) |
| Classification | Internal |
| Related | [01-BRS.md](01-BRS.md) · [02-System-Design.md](02-System-Design.md) · [04-Database-Design.md](04-Database-Design.md) |

---

## 1. Purpose and Scope
This document sets out the security requirements and controls for CFM: authentication, authorization, data protection, application security, infrastructure, audit, backup and incident response. It applies to the React frontend, the FastAPI backend, the MariaDB database, the hosting server and everyone who operates the system.

## 2. What We Protect and From Whom

### 2.1 Assets (by sensitivity)

| Data | Sensitivity | Why |
|---|---|---|
| Individual giving (tithe per member) | **High** | Confidential between the member and the church; misuse causes harm and loss of trust |
| Member personal data (DOB, phone, residence, marital status, photo, disciplinary status) | **High** | Personal data under the Tanzania Personal Data Protection Act, 2022 (PDPA) |
| Financial records (receipts, vouchers, deposits, bank balances) | **High (integrity)** | Fraud risk; accountability to the Conference and the congregation |
| User credentials, MFA secrets, tokens | **Critical** | They give access to everything else |
| Assets register, leadership, departments | Medium | Mostly internal, some public |
| Backups | **High** | They contain everything above |

### 2.2 Threats (STRIDE summary)

| Threat | Example in this system | Main controls |
|---|---|---|
| **S**poofing | Stolen treasurer password used to post fake receipts | Argon2id, MFA for finance and admin roles, lockout, session limits |
| **T**ampering | Editing posted receipts to hide missing cash; changing the split rate | Posted records immutable, voids with a reason, maker-checker, effective-dated rules, audit log |
| **R**epudiation | "I never approved that payment" | Per-step action records (user, time, IP), audit log the app cannot alter |
| **I**nformation disclosure | A department leader viewing members' tithe | RBAC + department scoping, `giving.read` restricted, field filtering, TLS |
| **D**enial of service | Brute-force login, large uploads | Rate limiting, upload size limits, request timeouts |
| **E**levation of privilege | A department leader approving their own request; IDOR on `/fund-requests/{id}` | Server-side permission and ownership checks on every request, self-approval blocked |

**Insider risk is the biggest risk** for a church treasury. Controls therefore focus on **separation of duties**, **immutability** and **transparency** as much as on outside attackers.

---

## 3. Authentication

| Control | Specification |
|---|---|
| Password hashing | **Argon2id** (via `pwdlib`/`argon2-cffi`), memory ≥ 64 MiB, time cost ≥ 3. Hashes are rehashed when parameters are raised |
| Password policy | At least 10 characters, passphrases allowed, checked against a common-password list. No forced periodic rotation (per NIST SP 800-63B), except after a suspected compromise. `must_change_password` on first login and after an admin reset |
| MFA | TOTP (RFC 6238, authenticator app). **Required** for ADMIN, TREASURER, ASST_TREASURER, PASTOR and HEAD_ELDER; optional for other roles. 10 one-time recovery codes, stored hashed |
| Account lockout | After 5 failed attempts, a 15-minute lock that grows with repeated lockouts. Admin can unlock. Every failure is written to the audit log |
| Login rate limit | 10 requests per minute per IP and 5 per minute per username (Nginx + application) |
| Generic errors | "Invalid username or password". The response never reveals whether an account exists |
| Access token | JWT (HS256 with a 256-bit secret, or EdDSA), **15-minute** lifetime, kept **in memory only** in the SPA (not in localStorage). Claims: `sub`, `exp`, `iat`, `jti`, `ver` (token version) |
| Refresh token | Opaque random 256-bit token in an **httpOnly, Secure, SameSite=Strict** cookie scoped to `/api/v1/auth`. 8-hour lifetime (one working session), **rotated on each use**. Reuse of an old token revokes the whole token family. Only a SHA-256 hash is stored |
| Idle timeout | 30 minutes without activity → logout (client side, with refresh denied after the idle limit) |
| Logout / revoke | Revokes the refresh token family. Admin "force logout" increments `users.token_version` |
| Password reset | Done by an admin, who sets a temporary password with `must_change_password`. An optional email link (single use, 30-minute expiry, token stored hashed) |

---

## 4. Authorization (RBAC + Scope)

### 4.1 Model
- **Users ↔ Roles ↔ Permissions** (DB tables `user_roles`, `role_permissions`).
- A role assignment can be **scoped to a department** (`user_roles.department_id`) for DEPT_LEADER and ELDER.
- Every endpoint declares the permission it needs (`Depends(require("receipts.verify"))`). Endpoints that touch records also check **ownership or scope**, to prevent IDOR.
- **The frontend only hides UI. The backend is the only place where access is enforced.**

### 4.2 Permission matrix

| Permission | ADMIN | PASTOR | HEAD_ELDER | ELDER | TREASURER | ASST_TREAS | CLERK | DEPT_LEADER | HEAD_DEACON | AUDITOR | CUSTODIAN |
|---|---|---|---|---|---|---|---|---|---|---|---|
| users.manage, settings.manage | ✔ | | | | | | | | | | |
| audit.read | ✔ | ✔ | | | | | | | | ✔ | |
| members.read | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | own dept members (basic fields) | | ✔ | |
| members.write / status / transfers / baptisms | | | | | | | ✔ | | | | |
| leadership.manage | | | | | | | ✔ | | | | |
| giving.read (individual giving) | | ✔ | | | ✔ | ✔ | | | | ✔ | |
| finance.config (categories, splits) | | | | | ✔ (needs PASTOR co-approval for split changes) | | | | | | |
| receipts.write | | | | | ✔ | ✔ | | | ✔ | | |
| receipts.verify | | | | | ✔ | | | | ✔ | | |
| receipts.post / void | | | | | ✔ | | | | | | |
| banking.manage | | | | | ✔ | ✔ | | | | | |
| requests.create | | | | | ✔ | | | ✔ (own dept) | | | |
| requests.approve_dept | | | | ✔ (assigned depts) | | | | | | | |
| requests.funds_check | | | | | ✔ | | | | | | |
| requests.approve_final | | ✔ | | | | | | | | | |
| vouchers.write / post | | | | | ✔ | ✔ (write only) | | | | | |
| vouchers.approve | | ✔ | ✔ | | | | | | | | |
| budgets.manage | | | | | ✔ | | | | | | |
| budgets.approve | | ✔ | | | | | | | | | |
| periods.close | | | | | ✔ | | | | | | |
| periods.reopen | ✔ (with recorded Pastor request) | | | | | | | | | | |
| assets.read | ✔ | ✔ | ✔ | ✔ | ✔ | | ✔ | own dept | | ✔ | own assets |
| assets.manage | ✔ | | | | ✔ | | | | | | condition/location only |
| assets.dispose_approve | | ✔ | | | | | | | | | |
| reports (financial summary) | | ✔ | ✔ | ✔ | ✔ | ✔ | | own dept | | ✔ | |
| imports.run | ✔ | | | | ✔ | | | | | | |

The ADMIN role deliberately has **no financial transaction rights**. Technical administration is kept separate from money handling.

Importing a workbook needs `imports.run` **and** `giving.read`, because the review shows each giver's amounts: the ADMIN role holds `imports.run` but cannot import on its own (step 29).

### 4.3 Separation of duties (enforced in code and DB constraints)

| Rule | Enforcement |
|---|---|
| The preparer of a batch cannot verify it | DB `CHECK (verified_by <> prepared_by)` + service check |
| The preparer of a voucher cannot approve it | DB `CHECK (approved_by <> prepared_by)` + service check |
| The requester of funds cannot approve at any step | Service: actor ≠ requester for DEPT_APPROVAL and FINAL_APPROVAL |
| The same person cannot do the department approval and the final approval | Service check across `fund_request_actions` |
| A split-rate change needs two people | The treasurer proposes and the pastor confirms (pending rule until confirmed) |
| The disposal requester cannot approve the disposal | Service check |
| Reopening a closed month | ADMIN only, with a reason; an alert goes to the Pastor and the Auditor |

---

## 5. Data Protection and Privacy

| Area | Control |
|---|---|
| Legal basis | Data is processed under the Tanzania **Personal Data Protection Act, 2022**. Members are informed (consent statement on the registration form) of what is collected and why |
| Data minimization | Only the fields needed are collected. National ID is not stored unless required. Bank account numbers are stored as the last 4 digits only |
| Confidential giving | Individual giving is visible only with `giving.read`. Department leaders and clerks see totals, never individual amounts. Dashboard figures are aggregates |
| Field-level filtering | Response schemas differ by role (for example, the member list for DEPT_LEADER has no DOB or address) |
| Encryption in transit | TLS 1.2+ (prefer 1.3) on every connection; HSTS (`max-age=31536000; includeSubDomains`). The DB connection is over TLS if the DB is on a separate host |
| Encryption at rest | Server disk encryption (LUKS/BitLocker). MFA secrets encrypted with AES-256-GCM using a key from the environment. Backups encrypted (age/GPG) before leaving the server |
| Attachments | Stored outside the web root with random names. Served only through an authorized API endpoint with `Content-Disposition: attachment` |
| Data subject rights | Export of a member's own data on request. Correction through the Clerk. Deletion is limited by financial retention duties, so personal data is anonymized where it legally can be |
| Exports | Every PDF and Excel export is written to the audit log (who, what, filters). Exports of individual giving carry a "CONFIDENTIAL" watermark |
| Retention | As in DB doc §8. Leavers' user accounts are deactivated, never deleted |

---

## 6. Application Security (OWASP Top 10 mapping)

| OWASP 2021 | Controls in CFM |
|---|---|
| A01 Broken Access Control | Permission dependency on every route; scope and ownership checks; deny by default; tests for every endpoint × role; no sequential-ID enumeration without authorization |
| A02 Cryptographic Failures | TLS everywhere, Argon2id, AES-GCM for secrets, no home-made crypto, secrets only in env/secret store |
| A03 Injection | SQLAlchemy ORM / bound parameters only, no string-built SQL; Pydantic validation (types, lengths, enums, `Decimal` ≥ 0); Jinja2 autoescape in PDF templates; Excel exports escape leading `= + - @` (CSV/formula injection) |
| A04 Insecure Design | Threat model (§2), maker-checker, state machines, immutability of posted records, period close |
| A05 Security Misconfiguration | Production: `debug=False`, OpenAPI docs disabled for the public, services run as an unprivileged `cfm` user with systemd sandboxing, DB and API bound to 127.0.0.1, default credentials removed |
| A06 Vulnerable Components | Dependabot / `pip-audit` / `npm audit` in CI; pinned lock files (`uv.lock`, `package-lock.json`); monthly patch window |
| A07 Identification & Auth Failures | §3 controls: MFA, lockout, rotation, short-lived tokens |
| A08 Software & Data Integrity | CI runs on protected branches; only tagged releases that passed CI are installed; dependencies installed from lock files (`uv sync --frozen`, `npm ci`); migrations reviewed; signed commits recommended. The import feature validates file type and structure and never runs macros (openpyxl, read-only, no formula evaluation) |
| A09 Logging & Monitoring Failures | Audit log (§7), security event alerts (§7.3), centralized logs |
| A10 SSRF | The backend makes no requests to user-supplied URLs. Outbound access is only to the configured SMTP/SMS gateway |

### 6.1 Web-layer protections
- **CSRF**: the access token travels in the `Authorization` header, so it is not sent automatically. The refresh cookie is `SameSite=Strict`, path-scoped, and `/auth/refresh` also requires an `X-Requested-With` header.
- **CORS**: same origin. If a separate origin is ever needed, use an explicit allow-list and never `*` with credentials.
- **Security headers (Nginx)**:
  `Content-Security-Policy: default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`,
  `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, `Strict-Transport-Security`.
- **XSS**: React escapes output by default. `dangerouslySetInnerHTML` is forbidden (oxlint rule `react/no-danger`). User text in PDFs goes through autoescaped templates.
- **File uploads**: allow-list of types (`jpg, png, pdf, xlsx`), checked by magic bytes as well as extension. Maximum 5 MB (20 MB for imports). Image metadata is stripped. Files are stored outside the web root and never executed.
- **Request limits**: body size limit (Nginx `client_max_body_size`), request timeouts, pagination cap (`page_size ≤ 200`).
- **Rate limiting**: login and refresh (§3), general API limit of 300 requests per minute per user, export endpoints 10 per minute.

---

## 7. Audit Logging and Monitoring

### 7.1 What is logged (`audit_logs`)
Every create, update, status change, void, approval or rejection, post, period close or reopen, login (success and failure), logout, MFA change, role change, export and import. Each entry records the user, timestamp (UTC), IP address, user agent, request ID, entity, and **values before and after** (passwords, tokens and secrets removed).

### 7.2 Tamper resistance
- The application DB account has **only INSERT and SELECT** on `audit_logs`. Changes and deletes need a separate DBA account that is not used by the app.
- Optional hash chain: each row stores `SHA-256(prev_hash ‖ row_data)`. A nightly job checks the chain and alerts on any break.
- The audit log is visible read-only to the AUDITOR, PASTOR and ADMIN roles.

### 7.3 Security alerts (email/in-app to Admin + Pastor)
- More than 10 failed logins for one account or IP within 15 minutes.
- Login by an ADMIN or TREASURER from a new device or IP.
- Reopening of a closed period; a change to an allocation rule; more than 3 voids in one day; a role granted.
- The backup job failed, or the audit hash-chain check failed.

---

## 8. Infrastructure and Secrets

| Area | Control |
|---|---|
| Hosting | A Linux VPS or on-premise server. Firewall (ufw): open only 443 (and 80 to redirect to 443). SSH on key-only auth, no root login, fail2ban |
| Services | Native install, no containers (Deployment Guide). API and scheduler run under systemd as the no-login `cfm` user with `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp`; they can write only to `/var/lib/cfm`. Release folders are owned by root and read-only to the app |
| Database | MariaDB bound to 127.0.0.1 only (never reachable from the network); the API also listens on 127.0.0.1 behind Nginx. Separate accounts: `cfm_app` (DML only, no `DROP`/`ALTER`, no `DELETE` on finance and audit tables), `cfm_migrate` (DDL, used only during deployment), `cfm_backup` (read + lock). `mariadb-secure-installation` hardening; `local_infile=0` |
| Secrets | On the server `/etc/cfm/cfm.env` (owner `root:cfm`, mode 640); in development `.env`; **never committed** (`.gitignore`). `.env.example` contains placeholders only. Secrets: the three database passwords, `JWT_SECRET`, `ENCRYPTION_KEY`, `SMTP_*`. Backups are encrypted to age public keys; the private keys are kept off the server (Deployment Guide §3.4). Rotate JWT and encryption keys yearly or after any compromise (keys are versioned) |
| TLS certificates | Let's Encrypt (certbot) with auto-renewal |
| Patching | OS security updates automatic (`unattended-upgrades`); MariaDB, Nginx and app dependencies (`uv.lock`, `package-lock.json`) updated in a monthly patch window |
| Time | NTP sync so that audit timestamps are reliable |

---

## 9. Backup, Recovery and Continuity

| Item | Target |
|---|---|
| RPO (maximum data loss) | 24 h with daily dumps; less than 1 h with binary logs |
| RTO (time to restore) | 4 h |
| Backups | Daily encrypted dump, 30 daily / 12 monthly / yearly copies kept, off-site copy (DB doc §8) |
| Restore test | Quarterly, documented, with report totals reconciled |
| Paper fallback | If the system is down on a Sabbath, use the paper receipt book and enter the receipts later. Receipt numbers keep the link between the two |

---

## 10. Secure Development Lifecycle
1. Pull requests reviewed by at least one other developer. Security-sensitive modules (auth, receipts, approvals) need a second check against this document.
2. CI gates: `ruff`, `mypy`, `bandit`, `pip-audit`, `oxlint`, `npm audit`, unit and permission tests.
3. Automated **authorization tests**: a generated matrix that calls every endpoint as every role and expects 2xx or 403 as listed in §4.2.
4. No real member or giving data in dev or test. Use the seed or faker scripts. Staging data copied from production must be anonymized.
5. Yearly external review or penetration test before major releases, when the budget allows.

---

## 11. Incident Response
1. **Detect**: from alerts (§7.3), user reports or the auditor.
2. **Contain**: disable affected accounts (`is_active = false`, token version bump), rotate secrets, and take the system read-only if needed.
3. **Investigate**: use the audit log and server logs; preserve evidence (snapshot).
4. **Recover**: restore from backup if data was damaged; reconcile with paper receipts and bank statements.
5. **Notify**: the church board and the Pastor. If personal data was breached, notify the **Personal Data Protection Commission** and the affected members as the PDPA requires (without undue delay).
6. **Learn**: write a post-incident report and update the controls.

---

## 12. User Responsibilities (Acceptable Use, to be signed by each user)
- Keep your password and MFA device private. Never share an account. The Treasurer and Assistant Treasurer have separate accounts.
- Lock the screen when you leave the computer. Do not save passwords in shared browsers.
- Export member or giving data only for church business, and delete local copies after use.
- Report lost devices or suspicious activity to the Administrator immediately.
- Count offerings with at least two people present (Treasurer + Head Deacon), matching the verification step in the system.
