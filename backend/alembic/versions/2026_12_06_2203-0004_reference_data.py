"""Reference data: departments, fund accounts, income categories, split rules, roles,
permissions, the church profile and the member-number sequence.

Sources: Database Design §5 (from the Hazina workbook columns) and the Security §4.2
permission matrix. Department scope ("own dept") is applied through user_roles.department_id,
not through separate permissions.

Data is frozen here on purpose: later changes go in new migrations or through the app.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-06
"""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Split rules apply from this date. BRS §8.3 Q1 (has the 58/42 split ever differed?) is
# still open; if it has, add closed-off historical rules before importing old workbooks.
RULES_FROM = date(2000, 1, 1)

# --- Departments (code, Kiswahili, English) --------------------------------------------
DEPARTMENTS = [
    ("MASHEMASI", "Mashemasi", "Deacons"),
    ("HUDUMA", "Huduma/Uinjilisti", "Personal Ministries/Evangelism"),
    ("HAZINA", "Hazina", "Treasury"),
    ("WANAWAKE", "Wanawake", "Women's Ministries"),
    ("MAWASILIANO", "Mawasiliano", "Communication"),
    ("KWAYA", "Kwaya", "Choir/Music"),
    ("KARANI", "Karani", "Clerk"),
    ("VIJANA", "Vijana", "Youth"),
    ("SAUTI_UNABII", "Sauti ya Unabii", "Voice of Prophecy"),
    ("MAJENGO", "Majengo", "Buildings"),
    ("ELIMU", "Elimu", "Education"),
    ("AFYA", "Afya", "Health"),
    ("FAMILIA", "Kaya na Familia", "Family Ministries"),
    ("WATOTO", "Watoto", "Children"),
    ("WAZEE", "Wazee wa Kanisa", "Elders"),
    ("AMO_DORKAS", "AMO/Dorkas", "AMO/Dorcas"),
    ("UWAKILI", "Uwakili/Mipango", "Stewardship/Planning"),
    ("CHAPLENSIA", "Chaplensia", "Chaplaincy"),
    ("UCHAPAJI", "Uchapaji", "Printing"),
    ("SHULE_SABATO", "Shule ya Sabato", "Sabbath School"),
    ("VBS", "VBS", "Vacation Bible School"),
    ("ATAPE", "ATAPE", "Publishing"),
    ("UHURU_DINI", "Uhuru wa Dini", "Religious Liberty"),
    ("WALEMAVU", "Huduma ya Walemavu", "Disability Ministries"),
    ("AMR", "AMR", "Adventist Muslim Relations"),
    ("ROHO_UNABII", "Roho ya Unabii", "Spirit of Prophecy"),
]
DEPT_ID = {code: i for i, (code, _, _) in enumerate(DEPARTMENTS, start=1)}

# --- Fund accounts (code, Kiswahili, English, fund type, earmarked department) ---------
FUND_ACCOUNTS = [
    ("C_ZAKA", "Zaka", "Tithe", "CONFERENCE", None),
    ("C_SADAKA_58", "Sadaka 58%", "Combined Offering 58%", "CONFERENCE", None),
    ("C_MAKAMBI", "Makambi", "Camp Meeting", "CONFERENCE", None),
    (
        "C_SADAKA_ZINGINE",
        "Sadaka Zingine (Konferensi)",
        "Other Offerings (Conference)",
        "CONFERENCE",
        None,
    ),
    ("L_SADAKA_42", "Sadaka 42%", "Combined Offering 42%", "LOCAL", None),
    ("L_MAJENGO", "Majengo", "Building Fund", "LOCAL", "MAJENGO"),
    ("L_WAHITAJI", "Wahitaji", "Needy Fund", "LOCAL", None),
    ("L_KWAYA", "Kwaya", "Choir", "LOCAL", "KWAYA"),
    ("L_AMO_DORKAS", "AMO/Dorkas", "AMO/Dorcas", "LOCAL", "AMO_DORKAS"),
    ("L_VIJANA", "Vijana", "Youth", "LOCAL", "VIJANA"),
    ("L_WANAWAKE", "Wanawake", "Women's Ministries", "LOCAL", "WANAWAKE"),
    ("L_UINJILISTI", "Uinjilisti", "Evangelism", "LOCAL", "HUDUMA"),
    ("L_ATAPE", "ATAPE", "Publishing", "LOCAL", "ATAPE"),
    ("L_SHULE_SABATO", "Shule ya Sabato", "Sabbath School", "LOCAL", "SHULE_SABATO"),
    ("L_SADAKA_ZINGINE", "Sadaka Zingine (Mahalia)", "Other Offerings (Local)", "LOCAL", None),
    ("L_BAJETI_KANISA", "Mfuko wa Bajeti ya Kanisa", "Church Budget Fund", "LOCAL", None),
    ("L_MAPATO_MENGINEYO", "Mapato Mengineyo", "Other Income", "LOCAL", None),
]
FUND_ID = {code: i for i, (code, *_) in enumerate(FUND_ACCOUNTS, start=1)}

# --- Income categories: receipt grid columns (code, Kiswahili, English, grid group) ----
INCOME_CATEGORIES = [
    ("ZAKA", "Zaka", "Tithe", "CONFERENCE"),
    ("SADAKA_PAMOJA", "Sadaka ya Pamoja", "Combined Offering", "CONFERENCE"),
    ("MAKAMBI", "Makambi", "Camp Meeting", "CONFERENCE"),
    (
        "C_SADAKA_ZINGINE",
        "Sadaka Zingine (Konferensi)",
        "Other Offerings (Conference)",
        "CONFERENCE",
    ),
    ("MAJENGO", "Majengo", "Building", "LOCAL"),
    ("WAHITAJI", "Wahitaji", "Needy", "LOCAL"),
    ("KWAYA", "Kwaya", "Choir", "LOCAL"),
    ("AMO_DORKAS", "AMO/Dorkas (Mnacho)", "AMO/Dorcas", "LOCAL"),
    ("VIJANA", "Vijana", "Youth", "LOCAL"),
    ("WANAWAKE", "Wanawake", "Women", "LOCAL"),
    ("UINJILISTI", "Uinjilisti", "Evangelism", "LOCAL"),
    ("ATAPE", "ATAPE/Uchapishaji", "Publishing", "LOCAL"),
    ("SHULE_SABATO", "Shule ya Sabato", "Sabbath School", "LOCAL"),
    ("L_SADAKA_ZINGINE", "Sadaka Zingine (Mahalia)", "Other Offerings (Local)", "LOCAL"),
    ("BAJETI_KANISA", "Mfuko wa Bajeti ya Kanisa", "Church Budget Fund", "LOCAL"),
    ("MAPATO_MENGINEYO", "Mapato Mengineyo", "Other Income", "LOCAL"),
]
CATEGORY_ID = {code: i for i, (code, *_) in enumerate(INCOME_CATEGORIES, start=1)}

# --- Allocation rules (category, fund account, percentage, receives remainder) ---------
# Per category the percentages sum to 100 and exactly one rule takes the rounding
# remainder (BRL-02). Sadaka ya Pamoja: 58% Conference, 42% local (remainder).
ALLOCATION_RULES = [
    ("ZAKA", "C_ZAKA", "100.00", True),
    ("SADAKA_PAMOJA", "C_SADAKA_58", "58.00", False),
    ("SADAKA_PAMOJA", "L_SADAKA_42", "42.00", True),
    ("MAKAMBI", "C_MAKAMBI", "100.00", True),
    ("C_SADAKA_ZINGINE", "C_SADAKA_ZINGINE", "100.00", True),
    ("MAJENGO", "L_MAJENGO", "100.00", True),
    ("WAHITAJI", "L_WAHITAJI", "100.00", True),
    ("KWAYA", "L_KWAYA", "100.00", True),
    ("AMO_DORKAS", "L_AMO_DORKAS", "100.00", True),
    ("VIJANA", "L_VIJANA", "100.00", True),
    ("WANAWAKE", "L_WANAWAKE", "100.00", True),
    ("UINJILISTI", "L_UINJILISTI", "100.00", True),
    ("ATAPE", "L_ATAPE", "100.00", True),
    ("SHULE_SABATO", "L_SHULE_SABATO", "100.00", True),
    ("L_SADAKA_ZINGINE", "L_SADAKA_ZINGINE", "100.00", True),
    ("BAJETI_KANISA", "L_BAJETI_KANISA", "100.00", True),
    ("MAPATO_MENGINEYO", "L_MAPATO_MENGINEYO", "100.00", True),
]

# --- Roles -------------------------------------------------------------------------------
ROLES = [
    (
        "ADMIN",
        "Msimamizi wa Mfumo (System Administrator)",
        "Technical administration; no financial transaction rights",
    ),
    ("PASTOR", "Mchungaji (Pastor)", None),
    ("HEAD_ELDER", "Mzee Kiongozi (Head Elder)", None),
    ("ELDER", "Mzee wa Kanisa (Elder)", "Department approvals for assigned departments"),
    ("TREASURER", "Mhazini (Treasurer)", None),
    ("ASST_TREASURER", "Msaidizi Mhazini (Assistant Treasurer)", None),
    ("CLERK", "Karani (Church Clerk)", None),
    ("DEPT_LEADER", "Kiongozi wa Idara (Department Leader)", "Scoped to own department"),
    ("HEAD_DEACON", "Shemasi Mkuu (Head Deacon)", "Counts and enters loose offerings"),
    ("AUDITOR", "Mkaguzi (Auditor)", "Read-only oversight"),
    ("ASSET_CUSTODIAN", "Mtunzaji wa Mali (Asset Custodian)", "Own assets only"),
]
ROLE_ID = {code: i for i, (code, _, _) in enumerate(ROLES, start=1)}

# --- Permissions and who holds them (Security §4.2) ----------------------------------
FIN_READERS = [
    "PASTOR",
    "HEAD_ELDER",
    "ELDER",
    "TREASURER",
    "ASST_TREASURER",
    "DEPT_LEADER",
    "AUDITOR",
]
PERMISSIONS: list[tuple[str, str, list[str]]] = [
    ("users.manage", "Manage user accounts and role assignments", ["ADMIN"]),
    ("settings.manage", "Manage church profile and system settings", ["ADMIN"]),
    ("audit.read", "Read the audit log", ["ADMIN", "PASTOR", "AUDITOR"]),
    (
        "members.read",
        "Read member records (DEPT_LEADER: own department, basic fields)",
        [
            "ADMIN",
            "PASTOR",
            "HEAD_ELDER",
            "ELDER",
            "TREASURER",
            "ASST_TREASURER",
            "CLERK",
            "DEPT_LEADER",
            "AUDITOR",
        ],
    ),
    ("members.write", "Register and edit members and households", ["CLERK"]),
    ("members.status", "Change membership status", ["CLERK"]),
    ("transfers.manage", "Record membership transfers in and out", ["CLERK"]),
    ("baptisms.manage", "Record baptisms", ["CLERK"]),
    ("leadership.manage", "Manage leadership terms and appointments", ["CLERK"]),
    ("giving.read", "See individual giving", ["PASTOR", "TREASURER", "ASST_TREASURER", "AUDITOR"]),
    ("finance.config", "Manage income categories, fund accounts and split rules", ["TREASURER"]),
    ("finance.config_approve", "Confirm a split-rule change proposed by the treasurer", ["PASTOR"]),
    (
        "receipts.write",
        "Enter receipts in a collection batch",
        ["TREASURER", "ASST_TREASURER", "HEAD_DEACON"],
    ),
    (
        "receipts.verify",
        "Verify a submitted batch (not one you prepared)",
        ["TREASURER", "HEAD_DEACON"],
    ),
    ("receipts.post", "Post a verified batch", ["TREASURER"]),
    ("receipts.void", "Void a receipt", ["TREASURER"]),
    ("banking.manage", "Record bank deposits and remittances", ["TREASURER", "ASST_TREASURER"]),
    (
        "requests.create",
        "Create a fund request (DEPT_LEADER: own department)",
        ["TREASURER", "DEPT_LEADER"],
    ),
    (
        "requests.approve_dept",
        "Department approval of a fund request (assigned departments)",
        ["ELDER"],
    ),
    ("requests.funds_check", "Confirm whether funds are available", ["TREASURER"]),
    ("requests.approve_final", "Final approval of a fund request", ["PASTOR", "HEAD_ELDER"]),
    ("vouchers.write", "Prepare payment vouchers", ["TREASURER", "ASST_TREASURER"]),
    ("vouchers.post", "Post approved payment vouchers", ["TREASURER"]),
    ("vouchers.approve", "Approve payment vouchers", ["PASTOR", "HEAD_ELDER"]),
    ("budgets.manage", "Prepare budgets", ["TREASURER"]),
    ("budgets.approve", "Approve budgets", ["PASTOR"]),
    ("periods.close", "Close a month", ["TREASURER"]),
    ("periods.reopen", "Reopen a closed month (with recorded Pastor request)", ["ADMIN"]),
    (
        "assets.read",
        "Read the asset register (scoped for DEPT_LEADER and ASSET_CUSTODIAN)",
        [
            "ADMIN",
            "PASTOR",
            "HEAD_ELDER",
            "ELDER",
            "TREASURER",
            "CLERK",
            "DEPT_LEADER",
            "AUDITOR",
            "ASSET_CUSTODIAN",
        ],
    ),
    ("assets.manage", "Register and edit assets", ["ADMIN", "TREASURER"]),
    (
        "assets.update_custody",
        "Update condition and location of assets in your custody",
        ["ASSET_CUSTODIAN"],
    ),
    ("assets.dispose_approve", "Approve asset disposals", ["PASTOR", "HEAD_ELDER"]),
    ("reports.financial", "Financial summary reports (DEPT_LEADER: own department)", FIN_READERS),
    ("imports.run", "Import historical Excel workbooks", ["ADMIN", "TREASURER"]),
]

CHURCH_PROFILE = {
    "id": 1,
    "name": "Kanisa la Waadventista wa Sabato Mikongeni",
    # As written in the workbook's Taarifa ya Mwezi header; editable in settings.
    "conference_name": "Southern-East Tanzania Conference",
    "currency_code": "TZS",
    "fiscal_year_start_month": 1,
    "member_no_prefix": "MKG",
    "expiry_alert_days": 30,
}


_SQL_TYPES: dict[type, sa.types.TypeEngine[object]] = {
    bool: sa.Boolean(),  # before int: bool is a subclass of int
    int: sa.Integer(),
    str: sa.String(),
    Decimal: sa.Numeric(14, 2),
    date: sa.Date(),
}


def _sql_type(values: list[object]) -> sa.types.TypeEngine[object]:
    """Column type from the Python values, so offline (--sql) mode can render literals."""
    for value in values:
        if value is None:
            continue
        for py_type, sql_type in _SQL_TYPES.items():
            if isinstance(value, py_type):
                return sql_type
    return sa.Integer()  # all NULL (e.g. a nullable foreign key)


def _insert(table_name: str, rows: list[dict[str, object]]) -> None:
    columns = [sa.column(name, _sql_type([r[name] for r in rows])) for name in rows[0]]
    op.bulk_insert(sa.table(table_name, *columns), rows)


def upgrade() -> None:
    _insert("church_profile", [dict(CHURCH_PROFILE)])
    _insert(
        "number_sequences",
        [{"code": "MEMBER", "year": 0, "prefix": "MKG-", "next_value": 1, "pad_length": 5}],
    )
    _insert(
        "departments",
        [
            {"id": DEPT_ID[c], "code": c, "name_sw": sw, "name_en": en, "display_order": i}
            for i, (c, sw, en) in enumerate(DEPARTMENTS, start=1)
        ],
    )
    _insert(
        "fund_accounts",
        [
            {
                "id": FUND_ID[c],
                "code": c,
                "name_sw": sw,
                "name_en": en,
                "fund_type": ft,
                "department_id": DEPT_ID[d] if d else None,
                "display_order": i,
            }
            for i, (c, sw, en, ft, d) in enumerate(FUND_ACCOUNTS, start=1)
        ],
    )
    _insert(
        "income_categories",
        [
            {
                "id": CATEGORY_ID[c],
                "code": c,
                "name_sw": sw,
                "name_en": en,
                "grid_group": g,
                "display_order": i,
            }
            for i, (c, sw, en, g) in enumerate(INCOME_CATEGORIES, start=1)
        ],
    )
    _insert(
        "allocation_rules",
        [
            {
                "income_category_id": CATEGORY_ID[cat],
                "fund_account_id": FUND_ID[fund],
                "percentage": Decimal(pct),
                "receives_remainder": rem,
                "effective_from": RULES_FROM,
            }
            for cat, fund, pct, rem in ALLOCATION_RULES
        ],
    )
    _insert(
        "roles",
        [{"id": ROLE_ID[c], "code": c, "name": n, "description": d} for c, n, d in ROLES],
    )
    _insert(
        "permissions",
        [
            {"id": i, "code": code, "description": desc}
            for i, (code, desc, _) in enumerate(PERMISSIONS, start=1)
        ],
    )
    _insert(
        "role_permissions",
        [
            {"role_id": ROLE_ID[role], "permission_id": i}
            for i, (_, _, roles) in enumerate(PERMISSIONS, start=1)
            for role in roles
        ],
    )


def downgrade() -> None:
    # Child rows first. This empties the reference tables: downgrading past 0004 is only
    # meant for an empty development database.
    op.execute("DELETE FROM role_permissions")
    op.execute("DELETE FROM permissions")
    op.execute("DELETE FROM roles")
    op.execute("DELETE FROM allocation_rules")
    op.execute("DELETE FROM income_categories")
    op.execute("DELETE FROM fund_accounts")
    op.execute("DELETE FROM departments")
    op.execute("DELETE FROM number_sequences WHERE code = 'MEMBER' AND year = 0")
    op.execute("DELETE FROM church_profile WHERE id = 1")
