# CFM App — Database Design Document

| Item | Value |
|---|---|
| DBMS | MariaDB 11.8 LTS (minimum 11.4 LTS) |
| Engine / charset | InnoDB, `utf8mb4` / `utf8mb4_unicode_ci` |
| Version | 1.0 (Draft) |
| Related | [01-BRS.md](01-BRS.md), [02-System-Design.md](02-System-Design.md) |

---

## 1. Design Principles

1. **Configuration, not columns.** Every Excel column (Zaka, Majengo, Kwaya, …) becomes a row in `income_categories` or `fund_accounts`. Adding a new offering type needs no change to the schema.
2. **Stored allocation.** When a receipt line is saved, its split (for example 58/42) is calculated once and stored in `receipt_allocations`. Reports add up the allocations. A later change to a split rule never rewrites history (BR-CFG-04).
3. **Calculated totals are never stored as editable values.** Totals come from SQL aggregation or from cached columns kept by the service layer inside the same transaction (`receipts.total_amount`). Users cannot edit them.
4. **No deletes of business data.** Records are voided, given a new status, or soft-deleted (`deleted_at`) instead.
5. **Money** is `DECIMAL(14,2)`. Floating-point types are never used for money.
6. **Dates** are `DATE`. Timestamps are `DATETIME(6)` in UTC.
7. **Primary keys** are `BIGINT UNSIGNED AUTO_INCREMENT`. Business numbers (member no., receipt no., PV no.) are separate `UNIQUE` columns.
8. **Common audit columns** on business tables: `created_at`, `updated_at`, `created_by`, `updated_by` (FK → `users.id`).
9. **Naming:** tables in plural `snake_case`; foreign keys named `<entity>_id`; indexes `ix_<table>_<cols>`; unique keys `uq_<table>_<cols>`.
10. **Enumerations** use `ENUM`, or a `VARCHAR` with a `CHECK` constraint where the list may grow.

---

## 2. Entity-Relationship Overview

### 2.1 Membership, leadership and assets

```mermaid
erDiagram
    households ||--o{ members : "has"
    churches ||--o{ membership_transfers : "from/to"
    members ||--o{ membership_transfers : "has"
    members ||--o{ member_status_history : "has"
    baptism_events ||--o{ baptism_records : "includes"
    members ||--o| baptism_records : "baptized in"
    departments ||--o{ positions : "has"
    leadership_terms ||--o{ leader_appointments : "contains"
    positions ||--o{ leader_appointments : "filled by"
    members ||--o{ leader_appointments : "holds"
    asset_categories ||--o{ assets : "classifies"
    departments ||--o{ assets : "owns"
    members ||--o{ assets : "custodian of"
    assets ||--o| asset_disposals : "disposed by"
    assets ||--o{ asset_events : "history"
```

### 2.2 Finance

```mermaid
erDiagram
    income_categories ||--o{ allocation_rules : "split by"
    income_categories ||--o{ allocation_rule_proposals : "split changes"
    allocation_rule_proposals ||--|{ allocation_rule_proposal_lines : "proposes"
    fund_accounts ||--o{ allocation_rules : "receives"
    departments ||--o{ fund_accounts : "earmarked"
    collection_batches ||--o{ receipts : "contains"
    members ||--o{ receipts : "gives"
    households ||--o{ receipts : "gives"
    receipts ||--o{ receipt_lines : "has"
    income_categories ||--o{ receipt_lines : "classifies"
    receipt_lines ||--o{ receipt_allocations : "split into"
    fund_accounts ||--o{ receipt_allocations : "credited"
    bank_accounts ||--o{ bank_deposits : "receives"
    bank_deposits ||--o{ deposit_batches : "covers"
    collection_batches ||--o{ deposit_batches : "deposited in"
    conference_remittances ||--o{ remittance_lines : "has"
    fund_accounts ||--o{ remittance_lines : "debited"
    departments ||--o{ fund_requests : "requests"
    fund_requests ||--o{ fund_request_actions : "workflow"
    fund_requests ||--o| payment_vouchers : "paid by"
    departments ||--o{ payment_vouchers : "charged"
    fund_accounts ||--o{ payment_vouchers : "paid from"
    budgets ||--o{ budget_lines : "has"
    fiscal_periods }o--|| budgets : "year"
```

---

## 3. Table Definitions (DDL)

> The DDL below is the reference schema. In the codebase it is created and evolved through **Alembic migrations** generated from SQLAlchemy models, and the two must stay in step.

### 3.1 Administration and security

```sql
CREATE TABLE church_profile (
  id                       TINYINT UNSIGNED PRIMARY KEY DEFAULT 1,
  name                     VARCHAR(150) NOT NULL,          -- "Kanisa la Waadventista wa Sabato Mikongeni"
  district_name            VARCHAR(150) NULL,              -- Mtaa
  conference_name          VARCHAR(150) NULL,              -- "Southern-Eastern Tanzania Conference"
  union_name               VARCHAR(150) NULL,
  pastor_name              VARCHAR(150) NULL,              -- signs letters and reports as Mchungaji (0024)
  address                  VARCHAR(255) NULL,
  phone                    VARCHAR(30)  NULL,
  email                    VARCHAR(150) NULL,
  logo_path                VARCHAR(255) NULL,
  currency_code            CHAR(3) NOT NULL DEFAULT 'TZS',
  fiscal_year_start_month  TINYINT UNSIGNED NOT NULL DEFAULT 1,
  member_no_prefix         VARCHAR(10) NOT NULL DEFAULT 'MKG',
  expiry_alert_days        SMALLINT UNSIGNED NOT NULL DEFAULT 30,
  updated_at               DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  CONSTRAINT ck_church_profile_singleton CHECK (id = 1)
);

CREATE TABLE users (
  id                    BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  member_id             BIGINT UNSIGNED NULL,               -- link to member record (FK added after members)
  username              VARCHAR(60)  NOT NULL,
  email                 VARCHAR(150) NULL,
  phone                 VARCHAR(30)  NULL,
  full_name             VARCHAR(150) NOT NULL,
  password_hash         VARCHAR(255) NOT NULL,              -- Argon2id
  preferred_language    ENUM('sw','en') NOT NULL DEFAULT 'sw',
  is_active             BOOLEAN NOT NULL DEFAULT TRUE,
  must_change_password  BOOLEAN NOT NULL DEFAULT TRUE,
  mfa_enabled           BOOLEAN NOT NULL DEFAULT FALSE,
  mfa_secret_enc        VARBINARY(255) NULL,                -- TOTP secret, AES-GCM encrypted
  token_version         INT UNSIGNED NOT NULL DEFAULT 0,    -- bumped by admin "force logout" (JWT `ver` claim)
  failed_login_count    SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  locked_until          DATETIME(6) NULL,
  last_login_at         DATETIME(6) NULL,
  password_changed_at   DATETIME(6) NULL,
  created_at            DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at            DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_users_username (username),
  UNIQUE KEY uq_users_email (email)
);

CREATE TABLE roles (
  id          SMALLINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  code        VARCHAR(40) NOT NULL,      -- ADMIN, PASTOR, HEAD_ELDER, ELDER, TREASURER, ASST_TREASURER,
                                          -- CLERK, DEPT_LEADER, HEAD_DEACON, AUDITOR, ASSET_CUSTODIAN
  name        VARCHAR(80) NOT NULL,
  description VARCHAR(255) NULL,
  UNIQUE KEY uq_roles_code (code)
);

CREATE TABLE permissions (
  id          SMALLINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  code        VARCHAR(80) NOT NULL,      -- e.g. members.read, members.write, receipts.verify, requests.approve_final
  description VARCHAR(255) NULL,
  UNIQUE KEY uq_permissions_code (code)
);

CREATE TABLE role_permissions (
  role_id       SMALLINT UNSIGNED NOT NULL,
  permission_id SMALLINT UNSIGNED NOT NULL,
  PRIMARY KEY (role_id, permission_id),
  FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE,
  FOREIGN KEY (permission_id) REFERENCES permissions(id) ON DELETE CASCADE
);

CREATE TABLE user_roles (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id       BIGINT UNSIGNED NOT NULL,
  role_id       SMALLINT UNSIGNED NOT NULL,
  department_id BIGINT UNSIGNED NULL,     -- scope: DEPT_LEADER / ELDER limited to these departments
  granted_by    BIGINT UNSIGNED NULL,
  granted_at    DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_user_roles (user_id, role_id, department_id),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (role_id) REFERENCES roles(id)
);

CREATE TABLE refresh_tokens (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id     BIGINT UNSIGNED NOT NULL,
  token_hash  CHAR(64) NOT NULL,          -- SHA-256 of the opaque token
  family_id   CHAR(36) NOT NULL,          -- rotation family; reuse => revoke family
  expires_at  DATETIME(6) NOT NULL,
  revoked_at  DATETIME(6) NULL,
  ip_address  VARCHAR(45) NULL,
  user_agent  VARCHAR(255) NULL,
  created_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_refresh_tokens_hash (token_hash),
  KEY ix_refresh_tokens_user (user_id),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE mfa_recovery_codes (         -- 10 one-time codes per user (Security §3)
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id     BIGINT UNSIGNED NOT NULL,
  code_hash   CHAR(64) NOT NULL,          -- SHA-256 of the normalized code
  used_at     DATETIME(6) NULL,
  created_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_mfa_recovery_codes_user_code (user_id, code_hash),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE audit_logs (
  id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  occurred_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  user_id      BIGINT UNSIGNED NULL,
  action       VARCHAR(40) NOT NULL,      -- CREATE, UPDATE, DELETE, VOID, APPROVE, REJECT, POST, LOGIN, LOGIN_FAILED, EXPORT ...
  entity_type  VARCHAR(60) NOT NULL,
  entity_id    VARCHAR(40) NULL,
  before_data  JSON NULL,
  after_data   JSON NULL,
  ip_address   VARCHAR(45) NULL,
  user_agent   VARCHAR(255) NULL,
  request_id   CHAR(36) NULL,
  KEY ix_audit_entity (entity_type, entity_id),
  KEY ix_audit_user_time (user_id, occurred_at),
  KEY ix_audit_time (occurred_at)
);
-- The application DB user has INSERT + SELECT only on audit_logs (no UPDATE/DELETE). See Security doc §7.

CREATE TABLE number_sequences (
  code        VARCHAR(30) NOT NULL,       -- MEMBER, ASSET_<category code> (year 0), PV, FUND_REQUEST, BAPTISM_CERT, RECEIPT (year 0, 'A-000001': rows typed without a book number)
  year        SMALLINT UNSIGNED NOT NULL DEFAULT 0,   -- 0 = not reset yearly
  prefix      VARCHAR(20) NOT NULL,
  next_value  INT UNSIGNED NOT NULL DEFAULT 1,
  pad_length  TINYINT UNSIGNED NOT NULL DEFAULT 5,
  PRIMARY KEY (code, year)
);
-- Allocated with SELECT ... FOR UPDATE inside the business transaction.

CREATE TABLE attachments (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  entity_type   VARCHAR(60) NOT NULL,     -- member, asset, fund_request, payment_voucher, asset_disposal
  entity_id     BIGINT UNSIGNED NOT NULL,
  file_name     VARCHAR(255) NOT NULL,
  storage_key   VARCHAR(255) NOT NULL,    -- random path outside web root
  mime_type     VARCHAR(100) NOT NULL,
  size_bytes    INT UNSIGNED NOT NULL,
  sha256        CHAR(64) NOT NULL,
  uploaded_by   BIGINT UNSIGNED NOT NULL,
  uploaded_at   DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY ix_attachments_entity (entity_type, entity_id),
  FOREIGN KEY (uploaded_by) REFERENCES users(id)
);

CREATE TABLE notifications (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id     BIGINT UNSIGNED NOT NULL,
  type        VARCHAR(40) NOT NULL,       -- APPROVAL_PENDING, ASSET_EXPIRING, BATCH_SUBMITTED ...
  title       VARCHAR(200) NOT NULL,
  body        VARCHAR(1000) NULL,
  link        VARCHAR(255) NULL,
  read_at     DATETIME(6) NULL,
  emailed_at  DATETIME(6) NULL,           -- when the job mailed it (SMTP set up)
  created_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY ix_notifications_user_unread (user_id, read_at),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Which asset was announced for which expiry date and stage (migration 0018): once
-- when it enters the alert window, once when it expires. Append-only.
CREATE TABLE asset_expiry_notices (
  id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  asset_id     BIGINT UNSIGNED NOT NULL,
  expiry_date  DATE NOT NULL,
  stage        ENUM('EXPIRING','EXPIRED') NOT NULL,
  recipients   SMALLINT UNSIGNED NOT NULL,
  notified_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_asset_expiry_notices (asset_id, expiry_date, stage),
  FOREIGN KEY (asset_id) REFERENCES assets(id)
);

-- One row per scheduled job and church day (migration 0018): the scheduler claims the
-- day by inserting it, so a job runs once a day. Updated once, when the run ends.
CREATE TABLE job_runs (
  id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  job          VARCHAR(40) NOT NULL,
  run_date     DATE NOT NULL,
  status       ENUM('RUNNING','OK','FAILED') NOT NULL,
  detail       VARCHAR(1000) NULL,
  started_at   DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  finished_at  DATETIME(6) NULL,
  UNIQUE KEY uq_job_runs_daily (job, run_date)
);
```

### 3.2 Membership

```sql
CREATE TABLE churches (                   -- other churches, for transfers
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name             VARCHAR(150) NOT NULL,
  district_name    VARCHAR(150) NULL,
  conference_name  VARCHAR(150) NULL,
  address          VARCHAR(255) NULL,
  phone            VARCHAR(30)  NULL,
  email            VARCHAR(150) NULL,
  created_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_churches_name_district (name, district_name)
);

CREATE TABLE households (
  id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name         VARCHAR(150) NOT NULL,     -- "Familia ya Laurian", "Mr & Mrs January Nkoma"
  address      VARCHAR(255) NULL,
  phone        VARCHAR(30) NULL,
  is_active    BOOLEAN NOT NULL DEFAULT TRUE,
  created_at   DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at   DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  created_by   BIGINT UNSIGNED NULL,
  updated_by   BIGINT UNSIGNED NULL,
  KEY ix_households_name (name)
);

CREATE TABLE members (
  id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  member_no           VARCHAR(20) NOT NULL,
  first_name          VARCHAR(60) NOT NULL,
  middle_name         VARCHAR(60) NULL,
  last_name           VARCHAR(60) NOT NULL,
  gender              ENUM('M','F') NOT NULL,
  date_of_birth       DATE NULL,
  marital_status      ENUM('SINGLE','MARRIED','WIDOWED','DIVORCED','SEPARATED') NULL,
  phone               VARCHAR(30) NULL,
  alt_phone           VARCHAR(30) NULL,
  email               VARCHAR(150) NULL,
  residence           VARCHAR(255) NULL,     -- street / mtaa / ward
  occupation          VARCHAR(100) NULL,
  household_id        BIGINT UNSIGNED NULL,
  household_role      ENUM('HEAD','SPOUSE','CHILD','RELATIVE','OTHER') NULL,
  photo_attachment_id BIGINT UNSIGNED NULL,
  membership_status   ENUM('ACTIVE','INACTIVE','TRANSFERRED_OUT','DECEASED','REMOVED','NON_MEMBER')
                        NOT NULL DEFAULT 'ACTIVE',  -- NON_MEMBER: adherents/children/regular visitors
  join_method         ENUM('BAPTISM','PROFESSION_OF_FAITH','TRANSFER_IN','OTHER') NULL,
  join_date           DATE NULL,
  baptism_date        DATE NULL,
  baptism_place       VARCHAR(150) NULL,
  baptized_by         VARCHAR(150) NULL,
  previous_church_id  BIGINT UNSIGNED NULL,
  notes               TEXT NULL,
  created_at          DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at          DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  created_by          BIGINT UNSIGNED NULL,
  updated_by          BIGINT UNSIGNED NULL,
  deleted_at          DATETIME(6) NULL,
  UNIQUE KEY uq_members_member_no (member_no),
  KEY ix_members_name (last_name, first_name),
  KEY ix_members_phone (phone),
  KEY ix_members_status (membership_status),
  KEY ix_members_household (household_id),
  FULLTEXT KEY ft_members_names (first_name, middle_name, last_name),
  FOREIGN KEY (household_id) REFERENCES households(id),
  FOREIGN KEY (previous_church_id) REFERENCES churches(id),
  FOREIGN KEY (photo_attachment_id) REFERENCES attachments(id)
);

ALTER TABLE users ADD CONSTRAINT fk_users_member FOREIGN KEY (member_id) REFERENCES members(id);

CREATE TABLE member_status_history (
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  member_id        BIGINT UNSIGNED NOT NULL,
  from_status      VARCHAR(20) NULL,
  to_status        VARCHAR(20) NOT NULL,
  effective_date   DATE NOT NULL,
  reason           VARCHAR(500) NULL,
  board_minute_ref VARCHAR(60) NULL,
  changed_by       BIGINT UNSIGNED NOT NULL,
  changed_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY ix_msh_member (member_id, effective_date),
  FOREIGN KEY (member_id) REFERENCES members(id),
  FOREIGN KEY (changed_by) REFERENCES users(id)
);

CREATE TABLE membership_transfers (
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  member_id        BIGINT UNSIGNED NOT NULL,
  direction        ENUM('IN','OUT') NOT NULL,
  other_church_id  BIGINT UNSIGNED NOT NULL,
  request_date     DATE NOT NULL,
  reason           VARCHAR(500) NULL,
  board_vote_date  DATE NULL,
  board_minute_ref VARCHAR(60) NULL,
  letter_no        VARCHAR(40) NULL,
  letter_date      DATE NULL,
  status           ENUM('REQUESTED','BOARD_APPROVED','LETTER_SENT','COMPLETED','REJECTED','CANCELLED')
                     NOT NULL DEFAULT 'REQUESTED',
  completed_date   DATE NULL,
  close_reason     VARCHAR(500) NULL,        -- why it was rejected or withdrawn
  notes            TEXT NULL,
  -- 1 while the transfer is open, NULL once closed: one open transfer per member
  open_flag        TINYINT GENERATED ALWAYS AS
                     (IF(status IN ('REQUESTED','BOARD_APPROVED','LETTER_SENT'), 1, NULL)) STORED,
  created_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  created_by       BIGINT UNSIGNED NULL,
  updated_by       BIGINT UNSIGNED NULL,
  UNIQUE KEY uq_transfers_one_open (member_id, open_flag),
  KEY ix_transfers_member (member_id),
  KEY ix_transfers_status (status),
  -- a transfer in has no board or letter steps
  CONSTRAINT in_steps CHECK (direction = 'OUT' OR status IN ('REQUESTED','COMPLETED','REJECTED','CANCELLED')),
  FOREIGN KEY (member_id) REFERENCES members(id),
  FOREIGN KEY (other_church_id) REFERENCES churches(id)
);

CREATE TABLE baptism_events (
  id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  event_date          DATE NOT NULL,
  location            VARCHAR(150) NOT NULL,
  officiating_pastor  VARCHAR(150) NOT NULL,
  notes               TEXT NULL,
  created_at          DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at          DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  created_by          BIGINT UNSIGNED NULL,
  updated_by          BIGINT UNSIGNED NULL,
  KEY ix_baptism_events_date (event_date)
);

CREATE TABLE baptism_records (
  id                 BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  baptism_event_id   BIGINT UNSIGNED NOT NULL,
  member_id          BIGINT UNSIGNED NOT NULL,
  certificate_no     VARCHAR(30) NOT NULL,     -- UB-<year>-NNNN, given when the person is added
  created_at         DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at         DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  created_by         BIGINT UNSIGNED NULL,
  updated_by         BIGINT UNSIGNED NULL,
  UNIQUE KEY uq_baptism_records_member (member_id),
  KEY ix_baptism_records_event (baptism_event_id),
  UNIQUE KEY uq_baptism_records_cert (certificate_no),
  FOREIGN KEY (baptism_event_id) REFERENCES baptism_events(id),
  FOREIGN KEY (member_id) REFERENCES members(id)
);
```

### 3.3 Departments and leadership

```sql
CREATE TABLE departments (
  id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  code         VARCHAR(30) NOT NULL,
  name_sw      VARCHAR(100) NOT NULL,
  name_en      VARCHAR(100) NOT NULL,
  description  VARCHAR(500) NULL,
  display_order SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  is_active    BOOLEAN NOT NULL DEFAULT TRUE,
  created_at   DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_departments_code (code)
);

ALTER TABLE user_roles ADD CONSTRAINT fk_user_roles_dept FOREIGN KEY (department_id) REFERENCES departments(id);

CREATE TABLE leadership_terms (
  id             BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  term_year      SMALLINT UNSIGNED NOT NULL,
  start_date     DATE NOT NULL,
  end_date       DATE NOT NULL,
  election_date  DATE NULL,
  board_minute_ref VARCHAR(60) NULL,
  status         ENUM('DRAFT','CURRENT','CLOSED') NOT NULL DEFAULT 'DRAFT',
  -- generated column enforces "only one CURRENT term" via unique index (NULLs allowed many times)
  current_flag   TINYINT GENERATED ALWAYS AS (IF(status = 'CURRENT', 1, NULL)) STORED,
  created_at     DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_terms_year (term_year),
  UNIQUE KEY uq_terms_one_current (current_flag),
  CONSTRAINT ck_terms_dates CHECK (end_date > start_date)
);

CREATE TABLE positions (
  id             BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  department_id  BIGINT UNSIGNED NULL,     -- NULL = church office (Head Elder, Treasurer, Clerk ...)
  -- NULLs never collide in a unique key, so church offices are keyed as department 0
  dept_key       BIGINT UNSIGNED GENERATED ALWAYS AS (IFNULL(department_id, 0)) STORED,
  code           VARCHAR(40) NOT NULL,
  title_sw       VARCHAR(100) NOT NULL,    -- "Kiongozi", "Msaidizi", "Katibu", "Mzee Kiongozi"
  title_en       VARCHAR(100) NOT NULL,
  is_head        BOOLEAN NOT NULL DEFAULT FALSE,   -- marks "the leader" of the department
  max_holders    SMALLINT UNSIGNED NULL,           -- e.g. 1 for leader, NULL = unlimited (elders, deacons)
  display_order  SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  is_active      BOOLEAN NOT NULL DEFAULT TRUE,
  UNIQUE KEY uq_positions_dept_code (dept_key, code),
  CONSTRAINT ck_positions_head_single CHECK (NOT is_head OR max_holders = 1),
  CONSTRAINT ck_positions_max_holders CHECK (max_holders IS NULL OR max_holders >= 1),
  FOREIGN KEY (department_id) REFERENCES departments(id)
);

CREATE TABLE leader_appointments (
  id                BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  term_id           BIGINT UNSIGNED NOT NULL,
  position_id       BIGINT UNSIGNED NOT NULL,
  member_id         BIGINT UNSIGNED NOT NULL,
  start_date        DATE NOT NULL,
  end_date          DATE NULL,             -- set on resignation / replacement
  status            ENUM('ACTIVE','RESIGNED','REPLACED','ENDED') NOT NULL DEFAULT 'ACTIVE',
  end_reason        VARCHAR(255) NULL,
  board_minute_ref  VARCHAR(60) NULL,
  replaces_id       BIGINT UNSIGNED NULL,   -- the appointment a mid-term successor took over
  created_at        DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  created_by        BIGINT UNSIGNED NULL,
  KEY ix_appt_term_position (term_id, position_id, status),
  KEY ix_appt_member (member_id),
  CONSTRAINT ck_leader_appointments_dates CHECK (end_date IS NULL OR end_date >= start_date),
  CONSTRAINT ck_leader_appointments_end_date_when_ended CHECK ((status = 'ACTIVE') = (end_date IS NULL)),
  FOREIGN KEY (replaces_id) REFERENCES leader_appointments(id),
  FOREIGN KEY (created_by) REFERENCES users(id),
  FOREIGN KEY (term_id) REFERENCES leadership_terms(id),
  FOREIGN KEY (position_id) REFERENCES positions(id),
  FOREIGN KEY (member_id) REFERENCES members(id)
);

-- Current department leaders
CREATE SQL SECURITY INVOKER VIEW v_current_department_leaders AS
SELECT d.id AS department_id, d.name_sw, d.name_en,
       p.id AS position_id, p.title_sw, p.title_en, p.is_head, p.display_order,
       a.id AS appointment_id, a.start_date,
       m.id AS member_id, m.member_no,
       CONCAT_WS(' ', m.first_name, m.middle_name, m.last_name) AS member_name, m.phone
FROM leader_appointments a
JOIN leadership_terms t ON t.id = a.term_id AND t.status = 'CURRENT'
JOIN positions p        ON p.id = a.position_id
JOIN departments d      ON d.id = p.department_id
JOIN members m          ON m.id = a.member_id
WHERE a.status = 'ACTIVE';
```

### 3.4 Assets

```sql
CREATE TABLE asset_categories (
  id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name         VARCHAR(100) NOT NULL,     -- Land & Buildings, Furniture, Musical Instruments, Electronics, Vehicles ...
  code         VARCHAR(20) NOT NULL,      -- used in asset tag: MKG-ELE-0007; 2-6 capital letters, never changed
  is_active    BOOLEAN NOT NULL DEFAULT TRUE,
  UNIQUE KEY uq_asset_categories_code (code)
);

CREATE TABLE assets (
  id                   BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  asset_tag            VARCHAR(30) NOT NULL,
  name                 VARCHAR(150) NOT NULL,
  description          TEXT NULL,
  category_id          BIGINT UNSIGNED NOT NULL,
  department_id        BIGINT UNSIGNED NULL,
  location             VARCHAR(150) NULL,
  serial_no            VARCHAR(100) NULL,
  quantity             INT UNSIGNED NOT NULL DEFAULT 1,
  acquisition_date     DATE NULL,
  acquisition_method   ENUM('PURCHASE','DONATION','CONSTRUCTION','OTHER') NOT NULL,
  supplier_or_donor    VARCHAR(150) NULL,
  cost                 DECIMAL(14,2) NULL CHECK (cost IS NULL OR cost >= 0),
  custodian_member_id  BIGINT UNSIGNED NULL,
  `condition`          ENUM('NEW','GOOD','FAIR','POOR','DAMAGED') NOT NULL DEFAULT 'GOOD',
  expiry_date          DATE NULL,           -- OPTIONAL (BR-AST-02 / BRL-11)
  expiry_type          ENUM('WARRANTY','INSURANCE','LICENSE','REGISTRATION','CERTIFICATE','OTHER') NULL,
  status               ENUM('ACTIVE','UNDER_REPAIR','LOST','PENDING_DISPOSAL','DISPOSED') NOT NULL DEFAULT 'ACTIVE',
  created_at           DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at           DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  created_by           BIGINT UNSIGNED NULL,
  updated_by           BIGINT UNSIGNED NULL,
  UNIQUE KEY uq_assets_tag (asset_tag),
  KEY ix_assets_status (status),
  KEY ix_assets_expiry (expiry_date),
  KEY ix_assets_department (department_id),
  KEY ix_assets_custodian (custodian_member_id),
  CONSTRAINT ck_assets_expiry_type CHECK ((expiry_date IS NULL) = (expiry_type IS NULL)),
  CONSTRAINT ck_assets_quantity_positive CHECK (quantity >= 1),
  FOREIGN KEY (category_id) REFERENCES asset_categories(id),
  FOREIGN KEY (department_id) REFERENCES departments(id),
  FOREIGN KEY (custodian_member_id) REFERENCES members(id)
);

CREATE TABLE asset_events (               -- history: condition/location/custodian/status changes
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  asset_id    BIGINT UNSIGNED NOT NULL,
  event_type  ENUM('CREATED','CONDITION','LOCATION','CUSTODIAN','STATUS','REPAIR','EXPIRY_RENEWED','NOTE') NOT NULL,
  old_value   VARCHAR(255) NULL,
  new_value   VARCHAR(255) NULL,
  note        VARCHAR(500) NULL,
  event_date  DATE NOT NULL,
  created_by  BIGINT UNSIGNED NOT NULL,
  created_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY ix_asset_events_asset (asset_id, event_date),
  FOREIGN KEY (asset_id) REFERENCES assets(id),
  FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE asset_disposals (
  id                 BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  asset_id           BIGINT UNSIGNED NOT NULL,
  method             ENUM('SALE','DONATION','SCRAP','WRITE_OFF','THEFT_LOSS','TRADE_IN') NOT NULL,
  reason             VARCHAR(500) NOT NULL,
  expected_proceeds  DECIMAL(14,2) NULL,
  status             ENUM('REQUESTED','APPROVED','REJECTED','COMPLETED','CANCELLED') NOT NULL DEFAULT 'REQUESTED',
  asset_status_before ENUM('ACTIVE','UNDER_REPAIR','LOST','PENDING_DISPOSAL','DISPOSED') NOT NULL,
                                            -- restored if the disposal is rejected or withdrawn
  requested_by       BIGINT UNSIGNED NOT NULL,
  requested_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  decided_by         BIGINT UNSIGNED NULL,
  decided_at         DATETIME(6) NULL,
  decision_comment   VARCHAR(500) NULL,
  board_minute_ref   VARCHAR(60) NULL,
  disposal_date      DATE NULL,
  actual_proceeds    DECIMAL(14,2) NULL CHECK (actual_proceeds IS NULL OR actual_proceeds >= 0),
  buyer_recipient    VARCHAR(150) NULL,
  receipt_id         BIGINT UNSIGNED NULL,   -- proceeds receipted as local income (BR-AST-06; not used yet)
  closed_by          BIGINT UNSIGNED NULL,   -- who completed or withdrew it
  closed_at          DATETIME(6) NULL,
  cancel_reason      VARCHAR(500) NULL,
  -- only one open/complete disposal per asset
  active_flag        TINYINT GENERATED ALWAYS AS
                       (IF(status IN ('REQUESTED','APPROVED','COMPLETED'), 1, NULL)) STORED,
  UNIQUE KEY uq_disposals_one_active (asset_id, active_flag),
  KEY ix_disposals_status (status),
  CHECK (expected_proceeds IS NULL OR expected_proceeds >= 0),
  FOREIGN KEY (asset_id) REFERENCES assets(id),
  FOREIGN KEY (requested_by) REFERENCES users(id),
  FOREIGN KEY (decided_by) REFERENCES users(id)
);
```

### 3.5 Finance configuration

```sql
CREATE TABLE fund_accounts (              -- where money lands (report lines)
  id             BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  code           VARCHAR(30) NOT NULL,
  name_sw        VARCHAR(100) NOT NULL,
  name_en        VARCHAR(100) NOT NULL,
  fund_type      ENUM('CONFERENCE','LOCAL') NOT NULL,
  department_id  BIGINT UNSIGNED NULL,     -- earmark (e.g. KWAYA -> Choir dept)
  display_order  SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  is_active      BOOLEAN NOT NULL DEFAULT TRUE,
  UNIQUE KEY uq_fund_accounts_code (code),
  FOREIGN KEY (department_id) REFERENCES departments(id)
);

CREATE TABLE income_categories (          -- what is entered on a receipt (receipt grid columns)
  id             BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  code           VARCHAR(30) NOT NULL,
  name_sw        VARCHAR(100) NOT NULL,
  name_en        VARCHAR(100) NOT NULL,
  grid_group     ENUM('CONFERENCE','LOCAL') NOT NULL,   -- which side of the receipt grid
  display_order  SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  is_active      BOOLEAN NOT NULL DEFAULT TRUE,
  UNIQUE KEY uq_income_categories_code (code)
);

CREATE TABLE allocation_rules (
  id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  income_category_id  BIGINT UNSIGNED NOT NULL,
  fund_account_id     BIGINT UNSIGNED NOT NULL,
  percentage          DECIMAL(5,2) NOT NULL CHECK (percentage > 0 AND percentage <= 100),
  receives_remainder  BOOLEAN NOT NULL DEFAULT FALSE,   -- gets rounding remainder (BRL-02)
  effective_from      DATE NOT NULL,
  effective_to        DATE NULL,
  created_by          BIGINT UNSIGNED NULL,
  created_at          DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY ix_alloc_category_dates (income_category_id, effective_from, effective_to),
  FOREIGN KEY (income_category_id) REFERENCES income_categories(id),
  FOREIGN KEY (fund_account_id) REFERENCES fund_accounts(id)
);
-- Service-layer invariant: for any category and date, active rules sum to exactly 100.00
-- and exactly one rule has receives_remainder = TRUE.

-- A split change is proposed (finance.config, the treasurer) and approved by someone else
-- (finance.config_approve, the pastor; Security §4.2). Approval closes the category's open
-- rules the day before effective_from and inserts the proposed lines as new rules. The
-- service requires effective_from to be after every existing rule start and after the
-- week of every batch holding the category, so stored allocations never disagree with
-- the rule of their date (BR-CFG-04). Added in migration 0006.
CREATE TABLE allocation_rule_proposals (
  id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  income_category_id  BIGINT UNSIGNED NOT NULL,
  effective_from      DATE NOT NULL,
  reason              VARCHAR(500) NOT NULL,
  status              ENUM('PENDING','APPROVED','REJECTED','CANCELLED') NOT NULL DEFAULT 'PENDING',
  proposed_by         BIGINT UNSIGNED NOT NULL,
  decided_by          BIGINT UNSIGNED NULL,        -- approver or rejecter; NULL when cancelled
  decided_at          DATETIME(6) NULL,
  decision_note       VARCHAR(500) NULL,
  created_at          DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY ix_alloc_proposals_category (income_category_id, status),
  CONSTRAINT ck_allocation_rule_proposals_maker_checker
    CHECK (decided_by IS NULL OR decided_by <> proposed_by),
  CONSTRAINT fk_alloc_proposals_category FOREIGN KEY (income_category_id) REFERENCES income_categories(id),
  CONSTRAINT fk_alloc_proposals_proposed_by FOREIGN KEY (proposed_by) REFERENCES users(id),
  CONSTRAINT fk_alloc_proposals_decided_by FOREIGN KEY (decided_by) REFERENCES users(id)
);
-- App account: SELECT, INSERT, UPDATE (a proposal keeps its outcome; never deleted).

CREATE TABLE allocation_rule_proposal_lines (
  id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  proposal_id         BIGINT UNSIGNED NOT NULL,
  fund_account_id     BIGINT UNSIGNED NOT NULL,
  percentage          DECIMAL(5,2) NOT NULL CHECK (percentage > 0 AND percentage <= 100),
  receives_remainder  BOOLEAN NOT NULL DEFAULT FALSE,
  UNIQUE KEY uq_alloc_proposal_lines_fund (proposal_id, fund_account_id),
  CONSTRAINT fk_alloc_proposal_lines_proposal FOREIGN KEY (proposal_id) REFERENCES allocation_rule_proposals(id),
  CONSTRAINT fk_alloc_proposal_lines_fund FOREIGN KEY (fund_account_id) REFERENCES fund_accounts(id)
);
-- App account: SELECT, INSERT only (lines never change once written).

CREATE TABLE bank_accounts (
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name             VARCHAR(100) NOT NULL,
  institution      VARCHAR(100) NOT NULL,   -- CRDB, NMB, M-Pesa ...
  account_type     ENUM('BANK','MOBILE_MONEY','CASH') NOT NULL,
  account_no_last4 VARCHAR(4) NULL,          -- full number not stored
  fund_type        ENUM('CONFERENCE','LOCAL') NOT NULL,
  is_active        BOOLEAN NOT NULL DEFAULT TRUE
);

-- Go-live balances (migration 0020, G10): one row per fund, every row with the same day.
-- LOCAL: money in hand at the end of as_of_date; CONFERENCE: amount still owed then.
-- A balance for that day or later = amount + movements dated after it (receipts by batch
-- date, vouchers by PV date, remittances by remittance date). Changed only while the month
-- after as_of_date is open; the audit log keeps each change.
CREATE TABLE opening_balances (
  id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  fund_account_id BIGINT UNSIGNED NOT NULL,
  as_of_date      DATE NOT NULL,
  amount          DECIMAL(14,2) NOT NULL,      -- may be negative
  updated_by      BIGINT UNSIGNED NOT NULL,
  created_at      DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at      DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  CONSTRAINT uq_opening_balances_fund UNIQUE (fund_account_id),
  CONSTRAINT fk_opening_balances_fund FOREIGN KEY (fund_account_id) REFERENCES fund_accounts(id),
  CONSTRAINT fk_opening_balances_updated_by FOREIGN KEY (updated_by) REFERENCES users(id)
);
-- App account: SELECT, INSERT, UPDATE (no DELETE).
```

### 3.6 Receipting

```sql
CREATE TABLE collection_batches (
  id                BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  week_ending_date  DATE NOT NULL,          -- Sabbath date ("Wiki inayoishia tarehe")
  batch_type        ENUM('SABBATH','MIDWEEK','SPECIAL','IMPORT') NOT NULL DEFAULT 'SABBATH',
  description       VARCHAR(255) NULL,
  status            ENUM('DRAFT','SUBMITTED','VERIFIED','POSTED','REJECTED') NOT NULL DEFAULT 'DRAFT',
  cash_counted      DECIMAL(14,2) NULL,     -- physical count (BR-RCP-09)
  count_details     JSON NULL,              -- denominations {"10000": 12, "5000": 7, ...}
  prepared_by       BIGINT UNSIGNED NOT NULL,
  submitted_at      DATETIME(6) NULL,
  verified_by       BIGINT UNSIGNED NULL,
  verified_at       DATETIME(6) NULL,
  posted_by         BIGINT UNSIGNED NULL,
  posted_at         DATETIME(6) NULL,
  rejection_reason  VARCHAR(500) NULL,
  created_at        DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at        DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  KEY ix_batches_week (week_ending_date),
  KEY ix_batches_status (status),
  CONSTRAINT ck_batches_maker_checker CHECK (verified_by IS NULL OR verified_by <> prepared_by),
  FOREIGN KEY (prepared_by) REFERENCES users(id),
  FOREIGN KEY (verified_by) REFERENCES users(id),
  FOREIGN KEY (posted_by) REFERENCES users(id)
);

CREATE TABLE receipts (
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  batch_id         BIGINT UNSIGNED NOT NULL,
  receipt_no       VARCHAR(30) NOT NULL,
  line_no          SMALLINT UNSIGNED NOT NULL,      -- S/NO within batch (display order)
  giver_type       ENUM('MEMBER','HOUSEHOLD','VISITOR','ANONYMOUS') NOT NULL,
  member_id        BIGINT UNSIGNED NULL,
  household_id     BIGINT UNSIGNED NULL,
  giver_name       VARCHAR(150) NOT NULL,           -- snapshot / free text for visitors ("SHEMASI MKUU")
  payment_method   ENUM('CASH','MOBILE_MONEY','BANK_TRANSFER','CHEQUE') NOT NULL DEFAULT 'CASH',
  payment_ref      VARCHAR(60) NULL,
  total_amount     DECIMAL(14,2) NOT NULL DEFAULT 0, -- cached sum of lines, service-maintained
  conference_total DECIMAL(14,2) NOT NULL DEFAULT 0, -- cached sum of CONFERENCE allocations
  local_total      DECIMAL(14,2) NOT NULL DEFAULT 0, -- cached sum of LOCAL allocations
  status           ENUM('ACTIVE','VOID') NOT NULL DEFAULT 'ACTIVE',
  void_reason      VARCHAR(500) NULL,
  voided_by        BIGINT UNSIGNED NULL,
  voided_at        DATETIME(6) NULL,
  created_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  created_by       BIGINT UNSIGNED NOT NULL,
  updated_by       BIGINT UNSIGNED NULL,
  UNIQUE KEY uq_receipts_receipt_no (receipt_no),
  KEY ix_receipts_batch (batch_id, line_no),
  KEY ix_receipts_member (member_id),
  KEY ix_receipts_household (household_id),
  CONSTRAINT ck_receipts_giver CHECK (
       (giver_type = 'MEMBER'    AND member_id IS NOT NULL)
    OR (giver_type = 'HOUSEHOLD' AND household_id IS NOT NULL)
    OR (giver_type IN ('VISITOR','ANONYMOUS'))),
  CONSTRAINT ck_receipts_totals CHECK (total_amount = conference_total + local_total),
  FOREIGN KEY (batch_id) REFERENCES collection_batches(id),
  FOREIGN KEY (member_id) REFERENCES members(id),
  FOREIGN KEY (household_id) REFERENCES households(id),
  FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE receipt_lines (
  id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  receipt_id          BIGINT UNSIGNED NOT NULL,
  income_category_id  BIGINT UNSIGNED NOT NULL,
  amount              DECIMAL(14,2) NOT NULL CHECK (amount > 0),
  UNIQUE KEY uq_receipt_lines (receipt_id, income_category_id),
  FOREIGN KEY (receipt_id) REFERENCES receipts(id) ON DELETE CASCADE,  -- cascade only while DRAFT (service enforced)
  FOREIGN KEY (income_category_id) REFERENCES income_categories(id)
);

CREATE TABLE receipt_allocations (
  id                BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  receipt_line_id   BIGINT UNSIGNED NOT NULL,
  fund_account_id   BIGINT UNSIGNED NOT NULL,
  allocation_rule_id BIGINT UNSIGNED NOT NULL,     -- which rule produced it (traceability)
  amount            DECIMAL(14,2) NOT NULL CHECK (amount >= 0),
  UNIQUE KEY uq_receipt_alloc (receipt_line_id, fund_account_id),
  KEY ix_receipt_alloc_fund (fund_account_id),
  FOREIGN KEY (receipt_line_id) REFERENCES receipt_lines(id) ON DELETE CASCADE,
  FOREIGN KEY (fund_account_id) REFERENCES fund_accounts(id),
  FOREIGN KEY (allocation_rule_id) REFERENCES allocation_rules(id)
);

-- A Hazina workbook between upload and import (§9). `content` holds the read workbook and
-- the treasurer's choices; it is cleared when the import is committed or discarded.
CREATE TABLE import_jobs (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  kind          VARCHAR(20) NOT NULL,                 -- HAZINA
  file_name     VARCHAR(255) NOT NULL,
  file_sha256   CHAR(64) NOT NULL,
  status        ENUM('STAGED','COMMITTED','DISCARDED') NOT NULL DEFAULT 'STAGED',
  content       JSON NULL,
  weeks         SMALLINT UNSIGNED NOT NULL DEFAULT 0, -- weeks to import
  receipts      SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  total         DECIMAL(14,2) NOT NULL DEFAULT 0,
  batch_ids     JSON NULL,                            -- the IMPORT batches made
  created_by    BIGINT UNSIGNED NOT NULL,
  finished_by   BIGINT UNSIGNED NULL,
  finished_at   DATETIME(6) NULL,
  created_at    DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at    DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  KEY ix_import_jobs_status (status),
  FOREIGN KEY (created_by) REFERENCES users(id),
  FOREIGN KEY (finished_by) REFERENCES users(id)
);
```

### 3.7 Banking and remittance

```sql
CREATE TABLE bank_deposits (
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  bank_account_id  BIGINT UNSIGNED NOT NULL,
  fund_type        ENUM('CONFERENCE','LOCAL') NOT NULL,
  deposit_date     DATE NOT NULL,
  amount           DECIMAL(14,2) NOT NULL CHECK (amount > 0),
  slip_no          VARCHAR(60) NULL,
  deposited_by     VARCHAR(150) NULL,
  status           ENUM('ACTIVE','VOID') NOT NULL DEFAULT 'ACTIVE',
  notes            VARCHAR(500) NULL,
  void_reason      VARCHAR(500) NULL,          -- a wrong deposit is voided, never edited
  voided_by        BIGINT UNSIGNED NULL,
  voided_at        DATETIME(6) NULL,
  created_by       BIGINT UNSIGNED NOT NULL,
  created_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY ix_deposits_date (deposit_date),
  FOREIGN KEY (bank_account_id) REFERENCES bank_accounts(id),
  FOREIGN KEY (voided_by) REFERENCES users(id),
  FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE deposit_batches (            -- which batches a deposit covers (many-to-many, partial amounts)
  deposit_id  BIGINT UNSIGNED NOT NULL,
  batch_id    BIGINT UNSIGNED NOT NULL,
  amount      DECIMAL(14,2) NOT NULL CHECK (amount > 0),
  PRIMARY KEY (deposit_id, batch_id),
  FOREIGN KEY (deposit_id) REFERENCES bank_deposits(id),
  FOREIGN KEY (batch_id) REFERENCES collection_batches(id)
);

CREATE TABLE conference_remittances (
  id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  period_year     SMALLINT UNSIGNED NOT NULL,
  period_month    TINYINT UNSIGNED NOT NULL CHECK (period_month BETWEEN 1 AND 12),
  remittance_date DATE NOT NULL,
  reference       VARCHAR(60) NULL,
  bank_account_id BIGINT UNSIGNED NULL,
  total_amount    DECIMAL(14,2) NOT NULL,
  status          ENUM('ACTIVE','VOID') NOT NULL DEFAULT 'ACTIVE',
  created_by      BIGINT UNSIGNED NOT NULL,
  created_at      DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY ix_remit_period (period_year, period_month),
  FOREIGN KEY (bank_account_id) REFERENCES bank_accounts(id),
  FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE remittance_lines (
  remittance_id   BIGINT UNSIGNED NOT NULL,
  fund_account_id BIGINT UNSIGNED NOT NULL,   -- must be CONFERENCE type (service enforced)
  amount          DECIMAL(14,2) NOT NULL CHECK (amount > 0),
  PRIMARY KEY (remittance_id, fund_account_id),
  FOREIGN KEY (remittance_id) REFERENCES conference_remittances(id),
  FOREIGN KEY (fund_account_id) REFERENCES fund_accounts(id)
);

CREATE TABLE bank_balance_snapshots (     -- "Salio Halisi Benki"
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  bank_account_id  BIGINT UNSIGNED NOT NULL,
  as_of_date       DATE NOT NULL,
  balance          DECIMAL(14,2) NOT NULL,
  statement_ref    VARCHAR(60) NULL,
  created_by       BIGINT UNSIGNED NOT NULL,
  created_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_balance_snap (bank_account_id, as_of_date),
  FOREIGN KEY (bank_account_id) REFERENCES bank_accounts(id)
);
```

### 3.8 Fund requests and expenditure

```sql
CREATE TABLE fund_requests (
  id                 BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  request_no         VARCHAR(30) NOT NULL,          -- "Na. ya Fomu"
  request_date       DATE NOT NULL,
  department_id      BIGINT UNSIGNED NOT NULL,
  requester_user_id  BIGINT UNSIGNED NOT NULL,
  requester_name     VARCHAR(150) NOT NULL,          -- "Jina" (may differ if entered by treasurer)
  amount_requested   DECIMAL(14,2) NOT NULL CHECK (amount_requested > 0),
  purpose            TEXT NOT NULL,                  -- "Madhumuni"
  needed_by          DATE NULL,
  status             ENUM('SUBMITTED','DEPT_APPROVED','FUNDS_CONFIRMED','FUNDS_UNAVAILABLE',
                          'APPROVED','REJECTED','DISBURSED','RECEIVED','RETIRED','CANCELLED')
                       NOT NULL DEFAULT 'SUBMITTED',
  funds_available    BOOLEAN NULL,                   -- treasurer check
  amount_approved    DECIMAL(14,2) NULL CHECK (amount_approved IS NULL OR amount_approved >= 0),
  amount_disbursed   DECIMAL(14,2) NULL,
  amount_received    DECIMAL(14,2) NULL,
  amount_spent       DECIMAL(14,2) NULL,             -- retirement (BR-EXP-07)
  amount_returned    DECIMAL(14,2) NULL,
  created_at         DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at         DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_fund_requests_no (request_no),
  KEY ix_fund_requests_status (status),
  KEY ix_fund_requests_dept (department_id, request_date),
  CONSTRAINT ck_fr_disbursed CHECK (amount_disbursed IS NULL OR amount_disbursed <= amount_approved),
  FOREIGN KEY (department_id) REFERENCES departments(id),
  FOREIGN KEY (requester_user_id) REFERENCES users(id)
);

CREATE TABLE fund_request_actions (       -- one row per workflow step (sections 2-6 of paper form)
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  fund_request_id  BIGINT UNSIGNED NOT NULL,
  step             ENUM('SUBMIT','DEPT_APPROVAL','FUNDS_CHECK','FINAL_APPROVAL','DISBURSE','RECEIVE','RETIRE','CANCEL') NOT NULL,
  decision         ENUM('APPROVED','REJECTED','AVAILABLE','UNAVAILABLE','DONE') NOT NULL,
  amount           DECIMAL(14,2) NULL,
  comment          VARCHAR(500) NULL,
  actor_user_id    BIGINT UNSIGNED NULL,           -- NULL for RECEIVE by non-user recipient
  actor_name       VARCHAR(150) NOT NULL,          -- printed name ("Jina")
  acted_at         DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  ip_address       VARCHAR(45) NULL,
  KEY ix_fra_request (fund_request_id, acted_at),
  FOREIGN KEY (fund_request_id) REFERENCES fund_requests(id),
  FOREIGN KEY (actor_user_id) REFERENCES users(id)
);

CREATE TABLE payment_vouchers (
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  pv_no            VARCHAR(30) NOT NULL,
  pv_date          DATE NOT NULL,
  department_id    BIGINT UNSIGNED NOT NULL,       -- expense column in "Matumizi"
  fund_account_id  BIGINT UNSIGNED NOT NULL,       -- paying LOCAL fund (BRL-06)
  fund_request_id  BIGINT UNSIGNED NULL,
  payee            VARCHAR(150) NOT NULL,
  description      VARCHAR(500) NOT NULL,          -- "Maelezo"
  amount           DECIMAL(14,2) NOT NULL CHECK (amount > 0),
  payment_method   ENUM('CASH','MOBILE_MONEY','BANK_TRANSFER','CHEQUE') NOT NULL,
  payment_ref      VARCHAR(60) NULL,
  bank_account_id  BIGINT UNSIGNED NULL,
  status           ENUM('DRAFT','APPROVED','POSTED','VOID') NOT NULL DEFAULT 'DRAFT',
  prepared_by      BIGINT UNSIGNED NOT NULL,
  approved_by      BIGINT UNSIGNED NULL,
  approved_at      DATETIME(6) NULL,
  posted_at        DATETIME(6) NULL,
  void_reason      VARCHAR(500) NULL,
  voided_by        BIGINT UNSIGNED NULL,
  voided_at        DATETIME(6) NULL,
  created_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_pv_no (pv_no),
  UNIQUE KEY uq_pv_fund_request (fund_request_id),
  KEY ix_pv_date (pv_date),
  KEY ix_pv_dept_date (department_id, pv_date),
  CONSTRAINT ck_pv_maker_checker CHECK (approved_by IS NULL OR approved_by <> prepared_by),
  FOREIGN KEY (department_id) REFERENCES departments(id),
  FOREIGN KEY (fund_account_id) REFERENCES fund_accounts(id),
  FOREIGN KEY (fund_request_id) REFERENCES fund_requests(id),
  FOREIGN KEY (bank_account_id) REFERENCES bank_accounts(id),
  FOREIGN KEY (prepared_by) REFERENCES users(id),
  FOREIGN KEY (approved_by) REFERENCES users(id)
);
```

### 3.9 Budget and periods

```sql
CREATE TABLE budgets (
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  fiscal_year      SMALLINT UNSIGNED NOT NULL,
  revision_no      SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  status           ENUM('DRAFT','APPROVED','SUPERSEDED') NOT NULL DEFAULT 'DRAFT',
  board_minute_ref VARCHAR(60) NULL,
  approved_by      BIGINT UNSIGNED NULL,
  approved_at      DATETIME(6) NULL,
  notes            TEXT NULL,
  created_by       BIGINT UNSIGNED NOT NULL,
  created_at       DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  approved_flag    TINYINT GENERATED ALWAYS AS (IF(status = 'APPROVED', 1, NULL)) STORED,
  UNIQUE KEY uq_budget_rev (fiscal_year, revision_no),
  UNIQUE KEY uq_budget_one_approved (fiscal_year, approved_flag),
  FOREIGN KEY (approved_by) REFERENCES users(id),
  FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE budget_lines (
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  budget_id        BIGINT UNSIGNED NOT NULL,
  line_type        ENUM('INCOME','EXPENSE') NOT NULL,
  fund_account_id  BIGINT UNSIGNED NULL,     -- INCOME lines (Zaka, Sadaka 58%, Sadaka 42%, ...)
  department_id    BIGINT UNSIGNED NULL,     -- EXPENSE lines
  label            VARCHAR(100) NULL,         -- free lines e.g. "Mfuko wa Bajeti ya Kanisa"
  amount           DECIMAL(14,2) NOT NULL CHECK (amount >= 0),
  formula          VARCHAR(100) NULL,         -- optional helper, e.g. "PCT:ZAKA:4"
  UNIQUE KEY uq_budget_line_fund (budget_id, fund_account_id),
  UNIQUE KEY uq_budget_line_dept (budget_id, department_id),
  CONSTRAINT ck_budget_line_target CHECK (
       (line_type = 'INCOME'  AND department_id IS NULL)
    OR (line_type = 'EXPENSE' AND department_id IS NOT NULL AND fund_account_id IS NULL)),
  FOREIGN KEY (budget_id) REFERENCES budgets(id) ON DELETE CASCADE,
  FOREIGN KEY (fund_account_id) REFERENCES fund_accounts(id),
  FOREIGN KEY (department_id) REFERENCES departments(id)
);

CREATE TABLE fiscal_periods (
  year        SMALLINT UNSIGNED NOT NULL,
  month       TINYINT UNSIGNED NOT NULL CHECK (month BETWEEN 1 AND 12),
  status      ENUM('OPEN','CLOSED') NOT NULL DEFAULT 'OPEN',
  closed_by   BIGINT UNSIGNED NULL,
  closed_at   DATETIME(6) NULL,
  reopened_by BIGINT UNSIGNED NULL,
  reopened_at DATETIME(6) NULL,
  reopen_reason VARCHAR(500) NULL,
  PRIMARY KEY (year, month)
);
```

---

## 4. Reporting Views

```sql
-- Posted allocations with period info: the single source for all income reports
CREATE VIEW v_posted_allocations AS
SELECT b.id AS batch_id, b.week_ending_date,
       YEAR(b.week_ending_date) AS yr, MONTH(b.week_ending_date) AS mon,
       r.id AS receipt_id, r.receipt_no, r.giver_type, r.member_id, r.household_id, r.giver_name,
       rl.income_category_id, ra.fund_account_id, fa.fund_type, fa.department_id, ra.amount
FROM receipt_allocations ra
JOIN receipt_lines rl      ON rl.id = ra.receipt_line_id
JOIN receipts r            ON r.id = rl.receipt_id AND r.status = 'ACTIVE'
JOIN collection_batches b  ON b.id = r.batch_id AND b.status = 'POSTED'
JOIN fund_accounts fa      ON fa.id = ra.fund_account_id;

-- Weekly totals per fund account (rows of Taarifa ya Mwezi)
CREATE VIEW v_weekly_fund_totals AS
SELECT yr, mon, week_ending_date, fund_account_id, fund_type, SUM(amount) AS amount
FROM v_posted_allocations
GROUP BY yr, mon, week_ending_date, fund_account_id, fund_type;

-- Posted expenditure by department and month (Matumizi)
CREATE VIEW v_monthly_department_expense AS
SELECT YEAR(pv_date) AS yr, MONTH(pv_date) AS mon, department_id, fund_account_id, SUM(amount) AS amount
FROM payment_vouchers WHERE status = 'POSTED'
GROUP BY YEAR(pv_date), MONTH(pv_date), department_id, fund_account_id;

-- Collected vs banked per batch
CREATE VIEW v_batch_banking AS
SELECT b.id AS batch_id, b.week_ending_date,
       SUM(CASE WHEN fa.fund_type='CONFERENCE' THEN ra.amount ELSE 0 END) AS conference_collected,
       SUM(CASE WHEN fa.fund_type='LOCAL'      THEN ra.amount ELSE 0 END) AS local_collected,
       (SELECT COALESCE(SUM(db.amount),0) FROM deposit_batches db
          JOIN bank_deposits d ON d.id = db.deposit_id AND d.status='ACTIVE'
         WHERE db.batch_id = b.id AND d.fund_type='CONFERENCE') AS conference_banked,
       (SELECT COALESCE(SUM(db.amount),0) FROM deposit_batches db
          JOIN bank_deposits d ON d.id = db.deposit_id AND d.status='ACTIVE'
         WHERE db.batch_id = b.id AND d.fund_type='LOCAL') AS local_banked
FROM collection_batches b
JOIN receipts r            ON r.batch_id = b.id AND r.status = 'ACTIVE'
JOIN receipt_lines rl      ON rl.receipt_id = r.id
JOIN receipt_allocations ra ON ra.receipt_line_id = rl.id
JOIN fund_accounts fa      ON fa.id = ra.fund_account_id
WHERE b.status = 'POSTED'
GROUP BY b.id, b.week_ending_date;
```

**Fund balance** for any local fund account = Σ posted allocations − Σ posted vouchers paid from it (plus any opening balance). For a Conference fund account = Σ posted allocations − Σ remittance lines, which gives the amount still **owed to the Conference**. The `opening_balances` table (§3.5, migration 0020) carries forward the balances from the workbook: from its day on, a balance is the opening amount plus what is dated after the day, and the Conference amount still owed at that day counts as owed in that day's month.

---

## 5. Seed (Reference) Data

### 5.1 Income categories and allocation rules (from the workbook columns)

| Income category (receipt column) | Grid | Allocation → fund account |
|---|---|---|
| `ZAKA` Zaka / Tithe | CONFERENCE | 100% → `C_ZAKA` |
| `SADAKA_PAMOJA` Sadaka ya Pamoja / Combined Offering | CONFERENCE | 58% → `C_SADAKA_58`; 42% → `L_SADAKA_42` (remainder) |
| `MAKAMBI` Makambi / Camp Meeting | CONFERENCE | 100% → `C_MAKAMBI` |
| `C_SADAKA_ZINGINE` Sadaka Zingine (Conference) | CONFERENCE | 100% → `C_SADAKA_ZINGINE` |
| `MAJENGO` Majengo / Building | LOCAL | 100% → `L_MAJENGO` (dept Majengo) |
| `WAHITAJI` Wahitaji / Needy | LOCAL | 100% → `L_WAHITAJI` |
| `KWAYA` Kwaya / Choir | LOCAL | 100% → `L_KWAYA` (dept Kwaya) |
| `AMO_DORKAS` AMO/Dorkas | LOCAL | 100% → `L_AMO_DORKAS` (dept AMO/Dorkas) |
| `MNACHO` Mnacho | LOCAL | 100% → `L_MNACHO` (no department; migration 0019, board answer Q2) |
| `VIJANA` Vijana / Youth | LOCAL | 100% → `L_VIJANA` (dept Vijana) |
| `WANAWAKE` Wanawake / Women | LOCAL | 100% → `L_WANAWAKE` (dept Wanawake) |
| `UINJILISTI` Uinjilisti / Evangelism | LOCAL | 100% → `L_UINJILISTI` (dept Huduma) |
| `ATAPE` ATAPE / Uchapishaji | LOCAL | 100% → `L_ATAPE` (dept ATAPE) |
| `SHULE_SABATO` Shule ya Sabato | LOCAL | 100% → `L_SHULE_SABATO` (dept Shule ya Sabato) |
| `L_SADAKA_ZINGINE` Sadaka Zingine (Local) | LOCAL | 100% → `L_SADAKA_ZINGINE` |
| `BAJETI_KANISA` Mfuko wa Bajeti ya Kanisa | LOCAL | 100% → `L_BAJETI_KANISA` |
| `MAPATO_MENGINEYO` Mapato Mengineyo / Other income (incl. asset sale proceeds) | LOCAL | 100% → `L_MAPATO_MENGINEYO` |

### 5.2 Departments (from the expenditure columns and budget)
`MASHEMASI` Mashemasi (Deacons) · `HUDUMA` Huduma/Uinjilisti (Personal Ministries/Evangelism) · `HAZINA` Hazina (Treasury) · `WANAWAKE` Wanawake (Women's Ministries) · `MAWASILIANO` Mawasiliano (Communication) · `KWAYA` Kwaya (Choir/Music) · `KARANI` Karani (Clerk) · `VIJANA` Vijana (Youth) · `SAUTI_UNABII` Sauti ya Unabii (Voice of Prophecy) · `MAJENGO` Majengo (Buildings) · `ELIMU` Elimu (Education) · `AFYA` Afya (Health) · `FAMILIA` Kaya na Familia (Family Ministries) · `WATOTO` Watoto (Children) · `WAZEE` Wazee wa Kanisa (Elders) · `AMO_DORKAS` AMO/Dorkas · `UWAKILI` Uwakili/Mipango (Stewardship/Planning) · `CHAPLENSIA` Chaplensia (Chaplaincy) · `UCHAPAJI` Uchapaji (Printing) · `SHULE_SABATO` Shule ya Sabato (Sabbath School) · `VBS` VBS (Vacation Bible School) · `ATAPE` ATAPE (Publishing) · `UHURU_DINI` Uhuru wa Dini (Religious Liberty) · `WALEMAVU` Huduma ya Walemavu (Disability Ministries) · `AMR` AMR (Adventist Muslim Relations) · `ROHO_UNABII` Roho ya Unabii (Spirit of Prophecy)

### 5.3 Positions
- Church offices (department NULL): Mzee Kiongozi (Head Elder), Mzee wa Kanisa (Elder), Shemasi Mkuu (Head Deacon), Shemasi (Deacon), Shemasi Mke (Deaconess), Mhazini (Treasurer), Msaidizi Mhazini (Assistant Treasurer), Karani (Clerk), Msaidizi Karani (Assistant Clerk).
- For each department: Kiongozi (Leader, `is_head = 1`, max 1), Msaidizi (Assistant), Katibu (Secretary).

### 5.4 Roles
ADMIN, PASTOR, HEAD_ELDER, ELDER, TREASURER, ASST_TREASURER, CLERK, DEPT_LEADER, HEAD_DEACON, AUDITOR, ASSET_CUSTODIAN. Permissions are listed in the Security Document §4. The matrix is expanded into permission codes (for example `members.write`, `members.status`, `transfers.manage`, `finance.config_approve` for the pastor's confirmation of split changes, and `assets.update_custody` for custodians) in migration `0004_reference_data`, which is the authoritative list.

---

## 6. Integrity, Concurrency and Transactions

| Concern | Mechanism |
|---|---|
| Split and total consistency | Allocation is computed in the service when a receipt is saved, in the same transaction; `ck_receipts_totals` check constraint |
| Unique business numbers | `UNIQUE` keys and `number_sequences` row locked with `SELECT … FOR UPDATE` |
| Maker-checker | `CHECK` constraints on batches and vouchers, plus a service-layer check on fund-request approvals |
| One current term / one approved budget / one active disposal | Generated column + `UNIQUE` index pattern |
| Concurrent edits | An optimistic `updated_at` check (sent as `If-Match`/version) on update endpoints |
| Closed periods | Service rejects writes whose date falls in a `CLOSED` `fiscal_periods` row |
| Posted immutability | Service rejects changes to `POSTED` batches and vouchers; the DB user has no `DELETE` on finance tables, except `receipts`, `receipt_lines` and `receipt_allocations` (migration 0007 for `receipts`), which the service deletes only while the batch is `DRAFT` or `REJECTED`. Posted receipts are voided |

**Isolation level:** `READ COMMITTED` for the application, with explicit row locks for sequences and status transitions.

---

## 7. Indexing and Performance Notes

- Expected volume: about 150 receipts per week × 4 lines → about 30 k lines per year. Five years is under 200 k allocation rows, which is small for MariaDB.
- Hot report paths are covered by `ix_batches_week`, `ix_receipt_alloc_fund` and `ix_pv_dept_date`.
- Member search uses the `FULLTEXT` index for names and B-tree indexes for phone and member number.
- When the closed-month YTD reports get slow, an optional `monthly_fund_summary` table can be filled by the month-close job.

---

## 8. Backup, Retention and Archival

| Item | Policy |
|---|---|
| Daily backup | `mariadb-dump --single-transaction --routines --triggers` at 02:00, compressed and encrypted (age/GPG) |
| Retention | 30 daily backups, 12 monthly backups, plus one yearly backup kept for 10 years |
| Off-site | Monthly copy to cloud storage **and** to an external drive held by the Treasurer (decision D9) |
| Point in time | Binary logs enabled (`log_bin`, 7-day retention) for recovery to a point in time |
| Restore test | Quarterly restore into a staging database, checked by comparing report totals |
| Retention rules | Finance data kept for 10 years or more; membership kept permanently; `audit_logs` kept for 7 years, then archived to cold storage |

---

## 9. Data Migration from the Excel Workbooks

1. **Extract**: read each month sheet and find the week blocks by the `WIKI INAYOISHIA TAREHE` header rows. Parse the week date, which can be text in several formats or a real date.
2. **Map columns by header text**, not by column letter, because the columns move between blocks (see BRS P7). Map `MNACHO` to its own category `MNACHO` (a separate fund, board answer Q2) and handle the swapped WAHITAJI and SADAKA ZINGINE headers.
3. **Rows**: name (B), receipt no. (C) and the input columns only (F, H, L, M, Q–Z). Formula columns (J, K, N, P, AA, D) are **ignored and recomputed**.
4. **Giver matching**: names are compared word by word with a similarity score (difflib). Only an exact match to one member or household is chosen by itself; close spellings are suggestions the treasurer confirms, and any member or household can be searched for. Anything else is a "visitor" (the name as typed) or "anonymous" (SHEMASI MKUU). Members are not created by the import (gap G42).
5. **Load** as `IMPORT` batches in DRAFT, dated by the week date (confirmed by the treasurer), through the ordinary receipt grid with the allocation rules in effect at that date. They are then submitted, verified by someone else and posted like any week. The review is kept in `import_jobs` (§3.6) and cleared once imported.
6. **Reconcile**: compare the system's weekly totals with the workbook totals. Where they differ, list them; differences are expected wherever the workbook formulas were wrong (P1–P4).
