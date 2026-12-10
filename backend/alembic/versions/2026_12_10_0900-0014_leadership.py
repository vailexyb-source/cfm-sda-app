"""Leadership (Phase 3, step 18): leadership_terms, positions, leader_appointments and the
v_current_department_leaders view (Database Design §3.3), with the positions of §5.3.

At most one CURRENT term (generated current_flag under a unique key). Positions are unique
per department and code; church offices have no department, so the key uses the
generated dept_key (0 for them), since NULLs never collide in a unique key.

The app account may read, add and update terms and positions, never delete them; it may
delete appointments, which the service does only in a DRAFT term (a mistake typed while
preparing the next term). Appointments of a CURRENT or CLOSED term are ended, not deleted.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import FULL_DML, NO_DELETE, READ_ONLY, grant, revoke_all

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OPTS = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci", "mysql_engine": "InnoDB"}

# Church offices (no department): code, Kiswahili, English, max holders.
CHURCH_OFFICES = [
    ("HEAD_ELDER", "Mzee Kiongozi", "Head Elder", 1),
    ("ELDER", "Mzee wa Kanisa", "Elder", None),
    ("HEAD_DEACON", "Shemasi Mkuu", "Head Deacon", 1),
    ("DEACON", "Shemasi", "Deacon", None),
    ("DEACONESS", "Shemasi Mke", "Deaconess", None),
    ("TREASURER", "Mhazini", "Treasurer", 1),
    ("ASST_TREASURER", "Msaidizi Mhazini", "Assistant Treasurer", None),
    ("CLERK", "Karani", "Clerk", 1),
    ("ASST_CLERK", "Msaidizi Karani", "Assistant Clerk", None),
]

# Every department: code, Kiswahili, English, is head, max holders, order.
DEPARTMENT_POSITIONS = [
    ("LEADER", "Kiongozi", "Leader", True, 1, 1),
    ("ASSISTANT", "Msaidizi", "Assistant", False, None, 2),
    ("SECRETARY", "Katibu", "Secretary", False, 1, 3),
]

V_CURRENT_DEPARTMENT_LEADERS = """
CREATE OR REPLACE SQL SECURITY INVOKER VIEW v_current_department_leaders AS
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
WHERE a.status = 'ACTIVE'
"""


def _id(name: str, *, nullable: bool = False) -> sa.Column[int]:
    return sa.Column(name, mysql.BIGINT(unsigned=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "leadership_terms",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("term_year", mysql.SMALLINT(unsigned=True), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("election_date", sa.Date(), nullable=True),
        sa.Column("board_minute_ref", sa.String(length=60), nullable=True),
        sa.Column(
            "status",
            sa.Enum("DRAFT", "CURRENT", "CLOSED", name="termstatus"),
            server_default="DRAFT",
            nullable=False,
        ),
        sa.Column(
            "current_flag",
            mysql.TINYINT(),
            sa.Computed("IF(status = 'CURRENT', 1, NULL)", persisted=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint("end_date > start_date", name=op.f("ck_leadership_terms_dates")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("current_flag", name="uq_terms_one_current"),
        sa.UniqueConstraint("term_year", name="uq_terms_year"),
        **OPTS,
    )
    op.create_table(
        "positions",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        _id("department_id", nullable=True),
        sa.Column(
            "dept_key",
            mysql.BIGINT(unsigned=True),
            sa.Computed("IFNULL(department_id, 0)", persisted=True),
            nullable=True,  # MariaDB allows no NOT NULL on a generated column
        ),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("title_sw", sa.String(length=100), nullable=False),
        sa.Column("title_en", sa.String(length=100), nullable=False),
        sa.Column("is_head", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("max_holders", mysql.SMALLINT(unsigned=True), nullable=True),
        sa.Column(
            "display_order", mysql.SMALLINT(unsigned=True), server_default="0", nullable=False
        ),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.CheckConstraint("NOT is_head OR max_holders = 1", name=op.f("ck_positions_head_single")),
        sa.CheckConstraint(
            "max_holders IS NULL OR max_holders >= 1", name=op.f("ck_positions_max_holders")
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_positions_department_id_departments"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dept_key", "code", name="uq_positions_dept_code"),
        **OPTS,
    )
    op.create_table(
        "leader_appointments",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        _id("term_id"),
        _id("position_id"),
        _id("member_id"),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "RESIGNED", "REPLACED", "ENDED", name="appointmentstatus"),
            server_default="ACTIVE",
            nullable=False,
        ),
        sa.Column("end_reason", sa.String(length=255), nullable=True),
        sa.Column("board_minute_ref", sa.String(length=60), nullable=True),
        _id("replaces_id", nullable=True),
        _id("created_by", nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "end_date IS NULL OR end_date >= start_date", name=op.f("ck_leader_appointments_dates")
        ),
        sa.CheckConstraint(
            "(status = 'ACTIVE') = (end_date IS NULL)",
            name=op.f("ck_leader_appointments_end_date_when_ended"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_leader_appointments_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["member_id"], ["members.id"], name=op.f("fk_leader_appointments_member_id_members")
        ),
        sa.ForeignKeyConstraint(
            ["position_id"],
            ["positions.id"],
            name=op.f("fk_leader_appointments_position_id_positions"),
        ),
        sa.ForeignKeyConstraint(
            ["replaces_id"],
            ["leader_appointments.id"],
            name=op.f("fk_leader_appointments_replaces_id_leader_appointments"),
        ),
        sa.ForeignKeyConstraint(
            ["term_id"],
            ["leadership_terms.id"],
            name=op.f("fk_leader_appointments_term_id_leadership_terms"),
        ),
        sa.PrimaryKeyConstraint("id"),
        **OPTS,
    )
    op.create_index("ix_appt_member", "leader_appointments", ["member_id"], unique=False)
    op.create_index(
        "ix_appt_term_position",
        "leader_appointments",
        ["term_id", "position_id", "status"],
        unique=False,
    )

    positions = sa.table(
        "positions",
        sa.column("department_id", sa.Integer()),
        sa.column("code", sa.String()),
        sa.column("title_sw", sa.String()),
        sa.column("title_en", sa.String()),
        sa.column("is_head", sa.Boolean()),
        sa.column("max_holders", sa.Integer()),
        sa.column("display_order", sa.Integer()),
    )
    op.bulk_insert(
        positions,
        [
            {
                "department_id": None,
                "code": code,
                "title_sw": sw,
                "title_en": en,
                "is_head": False,
                "max_holders": most,
                "display_order": i,
            }
            for i, (code, sw, en, most) in enumerate(CHURCH_OFFICES, start=1)
        ],
    )
    # Every department, including any added through the app since 0004.
    for code, sw, en, head, most, order in DEPARTMENT_POSITIONS:
        op.execute(
            sa.text(
                "INSERT INTO positions"
                " (department_id, code, title_sw, title_en, is_head, max_holders, display_order)"
                " SELECT id, :code, :sw, :en, :head, :most, :order FROM departments"
            ).bindparams(code=code, sw=sw, en=en, head=head, most=most, order=order)
        )

    op.execute(V_CURRENT_DEPARTMENT_LEADERS)
    grant(NO_DELETE, "leadership_terms", "positions")
    grant(FULL_DML, "leader_appointments")
    grant(READ_ONLY, "v_current_department_leaders")


def downgrade() -> None:
    revoke_all(
        "v_current_department_leaders", "leader_appointments", "positions", "leadership_terms"
    )
    op.execute("DROP VIEW IF EXISTS v_current_department_leaders")
    op.drop_table("leader_appointments")
    op.drop_table("positions")
    op.drop_table("leadership_terms")
