"""Opening balances at go-live, as the balance calculations use them (G10).

With opening balances as at day D, a fund's balance on any day from D on is its opening
amount plus what happened after D; what was entered for D or earlier (an imported
workbook, say) is already in the opening amount. A balance for a day before D, or when
no opening balances exist, counts everything as before.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.finance_config.models import FundAccount, FundType, OpeningBalance

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class Opening:
    as_of: date | None = None
    amounts: dict[int, Decimal] = field(default_factory=dict)
    types: dict[int, FundType] = field(default_factory=dict)

    def cut(self, day: date | None = None) -> date | None:
        """Movements after this day count toward a balance on `day` (None: all of them)."""
        if self.as_of is None or (day is not None and day < self.as_of):
            return None
        return self.as_of

    def of(self, fund_id: int, day: date | None = None) -> Decimal:
        return ZERO if self.cut(day) is None else self.amounts.get(fund_id, ZERO)

    def total(self, fund_type: FundType, day: date | None = None) -> Decimal:
        if self.cut(day) is None:
            return ZERO
        return sum(
            (amount for fund, amount in self.amounts.items() if self.types[fund] == fund_type),
            ZERO,
        )


async def load(session: AsyncSession) -> Opening:
    rows = (
        await session.execute(
            select(OpeningBalance, FundAccount.fund_type).join(
                FundAccount, FundAccount.id == OpeningBalance.fund_account_id
            )
        )
    ).all()
    if not rows:
        return Opening()
    return Opening(
        as_of=rows[0][0].as_of_date,
        amounts={o.fund_account_id: o.amount for o, _ in rows},
        types={o.fund_account_id: t for o, t in rows},
    )
