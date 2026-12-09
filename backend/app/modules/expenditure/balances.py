"""Fund balances (Database Design §4, "Fund balance").

A local fund's balance is what posted receipts put in it, less what posted payment
vouchers took out of it (from step 13). Opening balances from the workbook come with the
go-live import (G10).
"""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.finance_config.models import FundAccount, FundType
from app.modules.receipts.models import (
    BatchStatus,
    CollectionBatch,
    Receipt,
    ReceiptAllocation,
    ReceiptLine,
    RecordStatus,
)

ZERO = Decimal("0.00")


async def income_by_fund(session: AsyncSession, fund_type: FundType) -> dict[int, Decimal]:
    rows = await session.execute(
        select(ReceiptAllocation.fund_account_id, func.sum(ReceiptAllocation.amount))
        .join(ReceiptLine, ReceiptLine.id == ReceiptAllocation.receipt_line_id)
        .join(Receipt, Receipt.id == ReceiptLine.receipt_id)
        .join(CollectionBatch, CollectionBatch.id == Receipt.batch_id)
        .join(FundAccount, FundAccount.id == ReceiptAllocation.fund_account_id)
        .where(
            Receipt.status == RecordStatus.ACTIVE,
            CollectionBatch.status == BatchStatus.POSTED,
            FundAccount.fund_type == fund_type,
        )
        .group_by(ReceiptAllocation.fund_account_id)
    )
    return {fund_id: amount for fund_id, amount in rows.all()}


async def local_balances(session: AsyncSession) -> list[tuple[FundAccount, Decimal]]:
    """Every active local fund (and any inactive one holding money), in display order."""
    income = await income_by_fund(session, FundType.LOCAL)
    funds = (
        await session.execute(
            select(FundAccount)
            .where(FundAccount.fund_type == FundType.LOCAL)
            .order_by(FundAccount.display_order, FundAccount.id)
        )
    ).scalars()
    return [
        (fund, income.get(fund.id, ZERO))
        for fund in funds
        if fund.is_active or income.get(fund.id, ZERO)
    ]
