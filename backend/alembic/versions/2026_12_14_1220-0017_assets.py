"""Assets (Phase 3, step 21): asset_categories, assets, asset_events, asset_disposals
(Database Design §3.4).

Seeds the usual categories; each has the code used in asset tags (MKG-ELE-0007). The
expiry date is optional, and when given it says what expires (a check). One disposal at
a time per asset, and none after one completed (generated active_flag under a unique
key). History rows are only ever added; nothing here is deleted by the app.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import APPEND_ONLY, NO_DELETE, grant, revoke_all

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CATEGORIES = [
    ("LND", "Ardhi na majengo (Land and buildings)"),
    ("FUR", "Samani (Furniture)"),
    ("MUS", "Vyombo vya muziki (Musical instruments)"),
    ("ELE", "Vifaa vya umeme na elektroniki (Electrical and electronics)"),
    ("VEH", "Magari (Vehicles)"),
    ("EQP", "Vifaa na zana (Equipment and tools)"),
    ("OTH", "Mengineyo (Other)"),
]


def upgrade() -> None:
    op.create_table(
        "asset_categories",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_asset_categories_code"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "assets",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("asset_tag", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("department_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("location", sa.String(length=150), nullable=True),
        sa.Column("serial_no", sa.String(length=100), nullable=True),
        sa.Column("quantity", mysql.INTEGER(unsigned=True), server_default="1", nullable=False),
        sa.Column("acquisition_date", sa.Date(), nullable=True),
        sa.Column(
            "acquisition_method",
            sa.Enum("PURCHASE", "DONATION", "CONSTRUCTION", "OTHER", name="acquisitionmethod"),
            nullable=False,
        ),
        sa.Column("supplier_or_donor", sa.String(length=150), nullable=True),
        sa.Column("cost", mysql.DECIMAL(precision=14, scale=2), nullable=True),
        sa.Column("custodian_member_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "condition",
            sa.Enum("NEW", "GOOD", "FAIR", "POOR", "DAMAGED", name="condition"),
            server_default="GOOD",
            nullable=False,
        ),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column(
            "expiry_type",
            sa.Enum(
                "WARRANTY",
                "INSURANCE",
                "LICENSE",
                "REGISTRATION",
                "CERTIFICATE",
                "OTHER",
                name="expirytype",
            ),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "ACTIVE", "UNDER_REPAIR", "LOST", "PENDING_DISPOSAL", "DISPOSED", name="assetstatus"
            ),
            server_default="ACTIVE",
            nullable=False,
        ),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("updated_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(expiry_date IS NULL) = (expiry_type IS NULL)", name=op.f("ck_assets_expiry_type")
        ),
        sa.CheckConstraint("cost IS NULL OR cost >= 0", name=op.f("ck_assets_cost_not_negative")),
        sa.CheckConstraint("quantity >= 1", name=op.f("ck_assets_quantity_positive")),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["asset_categories.id"],
            name=op.f("fk_assets_category_id_asset_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["custodian_member_id"],
            ["members.id"],
            name=op.f("fk_assets_custodian_member_id_members"),
        ),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.id"], name=op.f("fk_assets_department_id_departments")
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_tag", name="uq_assets_tag"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_assets_custodian", "assets", ["custodian_member_id"], unique=False)
    op.create_index("ix_assets_department", "assets", ["department_id"], unique=False)
    op.create_index("ix_assets_expiry", "assets", ["expiry_date"], unique=False)
    op.create_index("ix_assets_status", "assets", ["status"], unique=False)
    op.create_table(
        "asset_disposals",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("asset_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "method",
            sa.Enum(
                "SALE",
                "DONATION",
                "SCRAP",
                "WRITE_OFF",
                "THEFT_LOSS",
                "TRADE_IN",
                name="disposalmethod",
            ),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("expected_proceeds", mysql.DECIMAL(precision=14, scale=2), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "REQUESTED", "APPROVED", "REJECTED", "COMPLETED", "CANCELLED", name="disposalstatus"
            ),
            server_default="REQUESTED",
            nullable=False,
        ),
        sa.Column(
            "asset_status_before",
            sa.Enum(
                "ACTIVE", "UNDER_REPAIR", "LOST", "PENDING_DISPOSAL", "DISPOSED", name="assetstatus"
            ),
            nullable=False,
        ),
        sa.Column("requested_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "requested_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.Column("decided_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("decided_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("decision_comment", sa.String(length=500), nullable=True),
        sa.Column("board_minute_ref", sa.String(length=60), nullable=True),
        sa.Column("disposal_date", sa.Date(), nullable=True),
        sa.Column("actual_proceeds", mysql.DECIMAL(precision=14, scale=2), nullable=True),
        sa.Column("buyer_recipient", sa.String(length=150), nullable=True),
        sa.Column("receipt_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("closed_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("closed_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("cancel_reason", sa.String(length=500), nullable=True),
        sa.Column(
            "active_flag",
            mysql.TINYINT(),
            sa.Computed(
                "IF(status IN ('REQUESTED', 'APPROVED', 'COMPLETED'), 1, NULL)", persisted=True
            ),
            nullable=True,
        ),
        sa.CheckConstraint(
            "actual_proceeds IS NULL OR actual_proceeds >= 0",
            name=op.f("ck_asset_disposals_actual_not_negative"),
        ),
        sa.CheckConstraint(
            "expected_proceeds IS NULL OR expected_proceeds >= 0",
            name=op.f("ck_asset_disposals_expected_not_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["asset_id"], ["assets.id"], name=op.f("fk_asset_disposals_asset_id_assets")
        ),
        sa.ForeignKeyConstraint(
            ["closed_by"], ["users.id"], name=op.f("fk_asset_disposals_closed_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["users.id"], name=op.f("fk_asset_disposals_decided_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"], ["users.id"], name=op.f("fk_asset_disposals_requested_by_users")
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id", "active_flag", name="uq_disposals_one_active"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_disposals_status", "asset_disposals", ["status"], unique=False)
    op.create_table(
        "asset_events",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("asset_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "event_type",
            sa.Enum(
                "CREATED",
                "CONDITION",
                "LOCATION",
                "CUSTODIAN",
                "STATUS",
                "REPAIR",
                "EXPIRY_RENEWED",
                "NOTE",
                name="eventtype",
            ),
            nullable=False,
        ),
        sa.Column("old_value", sa.String(length=255), nullable=True),
        sa.Column("new_value", sa.String(length=255), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["asset_id"], ["assets.id"], name=op.f("fk_asset_events_asset_id_assets")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_asset_events_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_asset_events_asset", "asset_events", ["asset_id", "event_date"], unique=False
    )
    categories = sa.table(
        "asset_categories", sa.column("code", sa.String()), sa.column("name", sa.String())
    )
    op.bulk_insert(categories, [{"code": c, "name": n} for c, n in CATEGORIES])
    grant(NO_DELETE, "asset_categories", "assets", "asset_disposals")
    grant(APPEND_ONLY, "asset_events")


def downgrade() -> None:
    revoke_all("asset_events", "asset_disposals", "assets", "asset_categories")
    op.drop_table("asset_events")
    op.drop_table("asset_disposals")
    op.drop_table("assets")
    op.drop_table("asset_categories")
