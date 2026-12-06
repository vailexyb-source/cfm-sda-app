"""Reporting views used by the weekly sheet and Taarifa ya Mwezi (Database Design §4).

SQL SECURITY INVOKER: a view never grants more than the caller already has.
v_monthly_department_expense comes with payment vouchers in Phase 2.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Posted allocations with period info: the single source for all income reports.
V_POSTED_ALLOCATIONS = """
CREATE OR REPLACE SQL SECURITY INVOKER VIEW v_posted_allocations AS
SELECT b.id AS batch_id, b.week_ending_date,
       YEAR(b.week_ending_date) AS yr, MONTH(b.week_ending_date) AS mon,
       r.id AS receipt_id, r.receipt_no, r.giver_type, r.member_id, r.household_id, r.giver_name,
       rl.income_category_id, ra.fund_account_id, fa.fund_type, fa.department_id, ra.amount
FROM receipt_allocations ra
JOIN receipt_lines rl      ON rl.id = ra.receipt_line_id
JOIN receipts r            ON r.id = rl.receipt_id AND r.status = 'ACTIVE'
JOIN collection_batches b  ON b.id = r.batch_id AND b.status = 'POSTED'
JOIN fund_accounts fa      ON fa.id = ra.fund_account_id
"""

# Weekly totals per fund account: the rows of Taarifa ya Mwezi.
V_WEEKLY_FUND_TOTALS = """
CREATE OR REPLACE SQL SECURITY INVOKER VIEW v_weekly_fund_totals AS
SELECT yr, mon, week_ending_date, fund_account_id, fund_type, SUM(amount) AS amount
FROM v_posted_allocations
GROUP BY yr, mon, week_ending_date, fund_account_id, fund_type
"""

# Collected vs banked per posted batch ("Zilizopelekwa Benki" / "Tofauti").
V_BATCH_BANKING = """
CREATE OR REPLACE SQL SECURITY INVOKER VIEW v_batch_banking AS
SELECT b.id AS batch_id, b.week_ending_date,
       SUM(CASE WHEN fa.fund_type = 'CONFERENCE' THEN ra.amount ELSE 0 END) AS conference_collected,
       SUM(CASE WHEN fa.fund_type = 'LOCAL'      THEN ra.amount ELSE 0 END) AS local_collected,
       (SELECT COALESCE(SUM(db.amount), 0) FROM deposit_batches db
          JOIN bank_deposits d ON d.id = db.deposit_id AND d.status = 'ACTIVE'
         WHERE db.batch_id = b.id AND d.fund_type = 'CONFERENCE') AS conference_banked,
       (SELECT COALESCE(SUM(db.amount), 0) FROM deposit_batches db
          JOIN bank_deposits d ON d.id = db.deposit_id AND d.status = 'ACTIVE'
         WHERE db.batch_id = b.id AND d.fund_type = 'LOCAL') AS local_banked
FROM collection_batches b
JOIN receipts r             ON r.batch_id = b.id AND r.status = 'ACTIVE'
JOIN receipt_lines rl       ON rl.receipt_id = r.id
JOIN receipt_allocations ra ON ra.receipt_line_id = rl.id
JOIN fund_accounts fa       ON fa.id = ra.fund_account_id
WHERE b.status = 'POSTED'
GROUP BY b.id, b.week_ending_date
"""


def upgrade() -> None:
    op.execute(V_POSTED_ALLOCATIONS)
    op.execute(V_WEEKLY_FUND_TOTALS)
    op.execute(V_BATCH_BANKING)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_batch_banking")
    op.execute("DROP VIEW IF EXISTS v_weekly_fund_totals")
    op.execute("DROP VIEW IF EXISTS v_posted_allocations")
