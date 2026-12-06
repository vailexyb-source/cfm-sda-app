"""Phase 1 schema: administration, membership, departments, finance config, receipting, deposits.

Mirrors Database Design §3 for the Phase 1 tables (System Design §10). Phase 2+ tables
(remittances, fund requests, vouchers, budgets, periods, leadership, assets, transfers,
baptisms, notifications) arrive in later migrations.

Revision ID: 0001
Revises:
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_logs",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column(
            "occurred_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("entity_type", sa.String(length=60), nullable=False),
        sa.Column("entity_id", sa.String(length=40), nullable=True),
        sa.Column("before_data", sa.JSON(), nullable=True),
        sa.Column("after_data", sa.JSON(), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("request_id", mysql.CHAR(length=36), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_audit_entity", "audit_logs", ["entity_type", "entity_id"], unique=False)
    op.create_index("ix_audit_time", "audit_logs", ["occurred_at"], unique=False)
    op.create_index("ix_audit_user_time", "audit_logs", ["user_id", "occurred_at"], unique=False)
    op.create_table(
        "bank_accounts",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("institution", sa.String(length=100), nullable=False),
        sa.Column(
            "account_type",
            sa.Enum("BANK", "MOBILE_MONEY", "CASH", name="bankaccounttype"),
            nullable=False,
        ),
        sa.Column("account_no_last4", sa.String(length=4), nullable=True),
        sa.Column("fund_type", sa.Enum("CONFERENCE", "LOCAL", name="fundtype"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bank_accounts")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "church_profile",
        sa.Column(
            "id",
            mysql.TINYINT(unsigned=True),
            server_default="1",
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("district_name", sa.String(length=150), nullable=True),
        sa.Column("conference_name", sa.String(length=150), nullable=True),
        sa.Column("union_name", sa.String(length=150), nullable=True),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("email", sa.String(length=150), nullable=True),
        sa.Column("logo_path", sa.String(length=255), nullable=True),
        sa.Column("currency_code", mysql.CHAR(length=3), server_default="TZS", nullable=False),
        sa.Column(
            "fiscal_year_start_month",
            mysql.TINYINT(unsigned=True),
            server_default="1",
            nullable=False,
        ),
        sa.Column("member_no_prefix", sa.String(length=10), server_default="MKG", nullable=False),
        sa.Column(
            "expiry_alert_days", mysql.SMALLINT(unsigned=True), server_default="30", nullable=False
        ),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_church_profile_singleton")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_church_profile")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "churches",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("district_name", sa.String(length=150), nullable=True),
        sa.Column("conference_name", sa.String(length=150), nullable=True),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("email", sa.String(length=150), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_churches")),
        sa.UniqueConstraint("name", "district_name", name="uq_churches_name_district"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "departments",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name_sw", sa.String(length=100), nullable=False),
        sa.Column("name_en", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column(
            "display_order", mysql.SMALLINT(unsigned=True), server_default="0", nullable=False
        ),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_departments")),
        sa.UniqueConstraint("code", name="uq_departments_code"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "households",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_households")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_households_name", "households", ["name"], unique=False)
    op.create_table(
        "income_categories",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name_sw", sa.String(length=100), nullable=False),
        sa.Column("name_en", sa.String(length=100), nullable=False),
        sa.Column("grid_group", sa.Enum("CONFERENCE", "LOCAL", name="fundtype"), nullable=False),
        sa.Column(
            "display_order", mysql.SMALLINT(unsigned=True), server_default="0", nullable=False
        ),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_income_categories")),
        sa.UniqueConstraint("code", name="uq_income_categories_code"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "number_sequences",
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("year", mysql.SMALLINT(unsigned=True), server_default="0", nullable=False),
        sa.Column("prefix", sa.String(length=20), nullable=False),
        sa.Column("next_value", mysql.INTEGER(unsigned=True), server_default="1", nullable=False),
        sa.Column("pad_length", mysql.TINYINT(unsigned=True), server_default="5", nullable=False),
        sa.PrimaryKeyConstraint("code", "year", name=op.f("pk_number_sequences")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "permissions",
        sa.Column("id", mysql.SMALLINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permissions")),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "roles",
        sa.Column("id", mysql.SMALLINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("code", name="uq_roles_code"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "users",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("member_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("username", sa.String(length=60), nullable=False),
        sa.Column("email", sa.String(length=150), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "preferred_language",
            sa.Enum("sw", "en", name="language"),
            server_default="sw",
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("must_change_password", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("mfa_enabled", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("mfa_secret_enc", sa.VARBINARY(length=255), nullable=True),
        sa.Column(
            "token_version", mysql.INTEGER(unsigned=True), server_default="0", nullable=False
        ),
        sa.Column(
            "failed_login_count", mysql.SMALLINT(unsigned=True), server_default="0", nullable=False
        ),
        sa.Column("locked_until", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("last_login_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("password_changed_at", mysql.DATETIME(fsp=6), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("username", name="uq_users_username"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "attachments",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("entity_type", sa.String(length=60), nullable=False),
        sa.Column("entity_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("sha256", mysql.CHAR(length=64), nullable=False),
        sa.Column("uploaded_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "uploaded_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["users.id"], name=op.f("fk_attachments_uploaded_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attachments")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_attachments_entity", "attachments", ["entity_type", "entity_id"], unique=False
    )
    op.create_table(
        "bank_deposits",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("bank_account_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("fund_type", sa.Enum("CONFERENCE", "LOCAL", name="fundtype"), nullable=False),
        sa.Column("deposit_date", sa.Date(), nullable=False),
        sa.Column("amount", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.Column("slip_no", sa.String(length=60), nullable=True),
        sa.Column("deposited_by", sa.String(length=150), nullable=True),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "VOID", name="recordstatus"),
            server_default="ACTIVE",
            nullable=False,
        ),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_bank_deposits_amount_positive")),
        sa.ForeignKeyConstraint(
            ["bank_account_id"],
            ["bank_accounts.id"],
            name=op.f("fk_bank_deposits_bank_account_id_bank_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_bank_deposits_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bank_deposits")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_deposits_date", "bank_deposits", ["deposit_date"], unique=False)
    op.create_table(
        "collection_batches",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("week_ending_date", sa.Date(), nullable=False),
        sa.Column(
            "batch_type",
            sa.Enum("SABBATH", "MIDWEEK", "SPECIAL", "IMPORT", name="batchtype"),
            server_default="SABBATH",
            nullable=False,
        ),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column(
            "status",
            sa.Enum("DRAFT", "SUBMITTED", "VERIFIED", "POSTED", "REJECTED", name="batchstatus"),
            server_default="DRAFT",
            nullable=False,
        ),
        sa.Column("cash_counted", mysql.DECIMAL(precision=14, scale=2), nullable=True),
        sa.Column("count_details", sa.JSON(), nullable=True),
        sa.Column("prepared_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("submitted_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("verified_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("verified_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("posted_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("posted_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("rejection_reason", sa.String(length=500), nullable=True),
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
            "cash_counted IS NULL OR cash_counted >= 0",
            name=op.f("ck_collection_batches_cash_counted"),
        ),
        sa.CheckConstraint(
            "verified_by IS NULL OR verified_by <> prepared_by",
            name=op.f("ck_collection_batches_maker_checker"),
        ),
        sa.ForeignKeyConstraint(
            ["posted_by"], ["users.id"], name=op.f("fk_collection_batches_posted_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["prepared_by"], ["users.id"], name=op.f("fk_collection_batches_prepared_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["verified_by"], ["users.id"], name=op.f("fk_collection_batches_verified_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_collection_batches")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_batches_status", "collection_batches", ["status"], unique=False)
    op.create_index("ix_batches_week", "collection_batches", ["week_ending_date"], unique=False)
    op.create_table(
        "fund_accounts",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name_sw", sa.String(length=100), nullable=False),
        sa.Column("name_en", sa.String(length=100), nullable=False),
        sa.Column("fund_type", sa.Enum("CONFERENCE", "LOCAL", name="fundtype"), nullable=False),
        sa.Column("department_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "display_order", mysql.SMALLINT(unsigned=True), server_default="0", nullable=False
        ),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_fund_accounts_department_id_departments"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fund_accounts")),
        sa.UniqueConstraint("code", name="uq_fund_accounts_code"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "refresh_tokens",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("token_hash", mysql.CHAR(length=64), nullable=False),
        sa.Column("family_id", mysql.CHAR(length=36), nullable=False),
        sa.Column("expires_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("revoked_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_hash"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_refresh_tokens_user", "refresh_tokens", ["user_id"], unique=False)
    op.create_table(
        "role_permissions",
        sa.Column("role_id", mysql.SMALLINT(unsigned=True), nullable=False),
        sa.Column("permission_id", mysql.SMALLINT(unsigned=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permissions.id"],
            name=op.f("fk_role_permissions_permission_id_permissions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name=op.f("fk_role_permissions_role_id_roles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name=op.f("pk_role_permissions")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "user_roles",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("role_id", mysql.SMALLINT(unsigned=True), nullable=False),
        sa.Column("department_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("granted_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "granted_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_user_roles_department_id_departments"),
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name=op.f("fk_user_roles_role_id_roles")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_roles_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_roles")),
        sa.UniqueConstraint("user_id", "role_id", "department_id", name="uq_user_roles"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "allocation_rules",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("income_category_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("fund_account_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("percentage", mysql.DECIMAL(precision=5, scale=2), nullable=False),
        sa.Column("receives_remainder", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name=op.f("ck_allocation_rules_effective_dates"),
        ),
        sa.CheckConstraint(
            "percentage > 0 AND percentage <= 100",
            name=op.f("ck_allocation_rules_percentage_range"),
        ),
        sa.ForeignKeyConstraint(
            ["fund_account_id"],
            ["fund_accounts.id"],
            name=op.f("fk_allocation_rules_fund_account_id_fund_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["income_category_id"],
            ["income_categories.id"],
            name=op.f("fk_allocation_rules_income_category_id_income_categories"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_allocation_rules")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_alloc_category_dates",
        "allocation_rules",
        ["income_category_id", "effective_from", "effective_to"],
        unique=False,
    )
    op.create_table(
        "deposit_batches",
        sa.Column("deposit_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("batch_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("amount", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.CheckConstraint("amount > 0", name=op.f("ck_deposit_batches_amount_positive")),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["collection_batches.id"],
            name=op.f("fk_deposit_batches_batch_id_collection_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["deposit_id"],
            ["bank_deposits.id"],
            name=op.f("fk_deposit_batches_deposit_id_bank_deposits"),
        ),
        sa.PrimaryKeyConstraint("deposit_id", "batch_id", name=op.f("pk_deposit_batches")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "members",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("member_no", sa.String(length=20), nullable=False),
        sa.Column("first_name", sa.String(length=60), nullable=False),
        sa.Column("middle_name", sa.String(length=60), nullable=True),
        sa.Column("last_name", sa.String(length=60), nullable=False),
        sa.Column("gender", sa.Enum("M", "F", name="gender"), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column(
            "marital_status",
            sa.Enum("SINGLE", "MARRIED", "WIDOWED", "DIVORCED", "SEPARATED", name="maritalstatus"),
            nullable=True,
        ),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("alt_phone", sa.String(length=30), nullable=True),
        sa.Column("email", sa.String(length=150), nullable=True),
        sa.Column("residence", sa.String(length=255), nullable=True),
        sa.Column("occupation", sa.String(length=100), nullable=True),
        sa.Column("household_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "household_role",
            sa.Enum("HEAD", "SPOUSE", "CHILD", "RELATIVE", "OTHER", name="householdrole"),
            nullable=True,
        ),
        sa.Column("photo_attachment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "membership_status",
            sa.Enum(
                "ACTIVE",
                "INACTIVE",
                "TRANSFERRED_OUT",
                "DECEASED",
                "REMOVED",
                "NON_MEMBER",
                name="membershipstatus",
            ),
            server_default="ACTIVE",
            nullable=False,
        ),
        sa.Column(
            "join_method",
            sa.Enum("BAPTISM", "PROFESSION_OF_FAITH", "TRANSFER_IN", "OTHER", name="joinmethod"),
            nullable=True,
        ),
        sa.Column("join_date", sa.Date(), nullable=True),
        sa.Column("baptism_date", sa.Date(), nullable=True),
        sa.Column("baptism_place", sa.String(length=150), nullable=True),
        sa.Column("baptized_by", sa.String(length=150), nullable=True),
        sa.Column("previous_church_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("deleted_at", mysql.DATETIME(fsp=6), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["household_id"], ["households.id"], name=op.f("fk_members_household_id_households")
        ),
        sa.ForeignKeyConstraint(
            ["photo_attachment_id"],
            ["attachments.id"],
            name=op.f("fk_members_photo_attachment_id_attachments"),
        ),
        sa.ForeignKeyConstraint(
            ["previous_church_id"],
            ["churches.id"],
            name=op.f("fk_members_previous_church_id_churches"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_members")),
        sa.UniqueConstraint("member_no", name="uq_members_member_no"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ft_members_names",
        "members",
        ["first_name", "middle_name", "last_name"],
        unique=False,
        mysql_prefix="FULLTEXT",
    )
    op.create_index("ix_members_household", "members", ["household_id"], unique=False)
    op.create_index("ix_members_name", "members", ["last_name", "first_name"], unique=False)
    op.create_index("ix_members_phone", "members", ["phone"], unique=False)
    op.create_index("ix_members_status", "members", ["membership_status"], unique=False)
    op.create_table(
        "member_status_history",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("member_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("from_status", sa.String(length=20), nullable=True),
        sa.Column("to_status", sa.String(length=20), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("board_minute_ref", sa.String(length=60), nullable=True),
        sa.Column("changed_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "changed_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["changed_by"], ["users.id"], name=op.f("fk_member_status_history_changed_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["member_id"], ["members.id"], name=op.f("fk_member_status_history_member_id_members")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_member_status_history")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_msh_member", "member_status_history", ["member_id", "effective_date"], unique=False
    )
    op.create_table(
        "receipts",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("batch_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("receipt_no", sa.String(length=30), nullable=False),
        sa.Column("line_no", mysql.SMALLINT(unsigned=True), nullable=False),
        sa.Column(
            "giver_type",
            sa.Enum("MEMBER", "HOUSEHOLD", "VISITOR", "ANONYMOUS", name="givertype"),
            nullable=False,
        ),
        sa.Column("member_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("household_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("giver_name", sa.String(length=150), nullable=False),
        sa.Column(
            "payment_method",
            sa.Enum("CASH", "MOBILE_MONEY", "BANK_TRANSFER", "CHEQUE", name="paymentmethod"),
            server_default="CASH",
            nullable=False,
        ),
        sa.Column("payment_ref", sa.String(length=60), nullable=True),
        sa.Column(
            "total_amount", mysql.DECIMAL(precision=14, scale=2), server_default="0", nullable=False
        ),
        sa.Column(
            "conference_total",
            mysql.DECIMAL(precision=14, scale=2),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "local_total", mysql.DECIMAL(precision=14, scale=2), server_default="0", nullable=False
        ),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "VOID", name="recordstatus"),
            server_default="ACTIVE",
            nullable=False,
        ),
        sa.Column("void_reason", sa.String(length=500), nullable=True),
        sa.Column("voided_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("voided_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=False),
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
            "(giver_type = 'MEMBER' AND member_id IS NOT NULL) OR (giver_type = 'HOUSEHOLD' AND household_id IS NOT NULL) OR (giver_type IN ('VISITOR', 'ANONYMOUS'))",
            name=op.f("ck_receipts_giver"),
        ),
        sa.CheckConstraint(
            "total_amount = conference_total + local_total", name=op.f("ck_receipts_totals")
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["collection_batches.id"],
            name=op.f("fk_receipts_batch_id_collection_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_receipts_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["household_id"], ["households.id"], name=op.f("fk_receipts_household_id_households")
        ),
        sa.ForeignKeyConstraint(
            ["member_id"], ["members.id"], name=op.f("fk_receipts_member_id_members")
        ),
        sa.ForeignKeyConstraint(
            ["voided_by"], ["users.id"], name=op.f("fk_receipts_voided_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_receipts")),
        sa.UniqueConstraint("receipt_no", name="uq_receipts_receipt_no"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_receipts_batch", "receipts", ["batch_id", "line_no"], unique=False)
    op.create_index("ix_receipts_household", "receipts", ["household_id"], unique=False)
    op.create_index("ix_receipts_member", "receipts", ["member_id"], unique=False)
    op.create_table(
        "receipt_lines",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("receipt_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("income_category_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("amount", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.CheckConstraint("amount > 0", name=op.f("ck_receipt_lines_amount_positive")),
        sa.ForeignKeyConstraint(
            ["income_category_id"],
            ["income_categories.id"],
            name=op.f("fk_receipt_lines_income_category_id_income_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["receipt_id"],
            ["receipts.id"],
            name=op.f("fk_receipt_lines_receipt_id_receipts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_receipt_lines")),
        sa.UniqueConstraint("receipt_id", "income_category_id", name="uq_receipt_lines"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "receipt_allocations",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("receipt_line_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("fund_account_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("allocation_rule_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("amount", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_receipt_allocations_amount_non_negative")),
        sa.ForeignKeyConstraint(
            ["allocation_rule_id"],
            ["allocation_rules.id"],
            name=op.f("fk_receipt_allocations_allocation_rule_id_allocation_rules"),
        ),
        sa.ForeignKeyConstraint(
            ["fund_account_id"],
            ["fund_accounts.id"],
            name=op.f("fk_receipt_allocations_fund_account_id_fund_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["receipt_line_id"],
            ["receipt_lines.id"],
            name=op.f("fk_receipt_allocations_receipt_line_id_receipt_lines"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_receipt_allocations")),
        sa.UniqueConstraint("receipt_line_id", "fund_account_id", name="uq_receipt_alloc"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_receipt_alloc_fund", "receipt_allocations", ["fund_account_id"], unique=False
    )
    op.create_foreign_key("fk_users_member_id_members", "users", "members", ["member_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("fk_users_member_id_members", "users", type_="foreignkey")
    op.drop_table("receipt_allocations")
    op.drop_table("receipt_lines")
    op.drop_table("receipts")
    op.drop_table("member_status_history")
    op.drop_table("members")
    op.drop_table("deposit_batches")
    op.drop_table("allocation_rules")
    op.drop_table("user_roles")
    op.drop_table("role_permissions")
    op.drop_table("refresh_tokens")
    op.drop_table("fund_accounts")
    op.drop_table("collection_batches")
    op.drop_table("bank_deposits")
    op.drop_table("attachments")
    op.drop_table("users")
    op.drop_table("roles")
    op.drop_table("permissions")
    op.drop_table("number_sequences")
    op.drop_table("income_categories")
    op.drop_table("households")
    op.drop_table("departments")
    op.drop_table("churches")
    op.drop_table("church_profile")
    op.drop_table("bank_accounts")
    op.drop_table("audit_logs")
