"""Business document numbers from number_sequences (Database Design §6).

A yearly sequence row is created on first use (INSERT IGNORE, so two first uses at once do
not collide) and then locked with SELECT ... FOR UPDATE inside the business transaction:
numbers are unique and, unless that transaction rolls back, without gaps.
"""

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import NumberSequence


async def next_number(
    session: AsyncSession, code: str, year: int, prefix: str, pad_length: int = 4
) -> str:
    """E.g. next_number(s, "FUND_REQUEST", 2026, "FR-2026-") -> "FR-2026-0001"."""
    await session.execute(
        insert(NumberSequence)
        .prefix_with("IGNORE")
        .values(code=code, year=year, prefix=prefix, next_value=1, pad_length=pad_length)
    )
    sequence = (
        await session.execute(
            select(NumberSequence)
            .where(NumberSequence.code == code, NumberSequence.year == year)
            .with_for_update()
        )
    ).scalar_one()
    value = sequence.next_value
    sequence.next_value = value + 1
    return f"{sequence.prefix}{str(value).zfill(sequence.pad_length)}"
