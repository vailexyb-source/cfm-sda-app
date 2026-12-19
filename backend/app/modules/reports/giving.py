"""Member giving statement (BR-RPT-06): what a member or a household gave in a period.

Individual giving is confidential (Security §5): only `giving.read` without a department
limit reads it, the report is marked confidential and the PDF carries a watermark.

What counts is what is in the books: receipts of posted batches that were not voided,
dated by the batch's week (the Sabbath it belongs to, as on Taarifa ya Mwezi). A
household's statement holds what was given in the household's name and what its members
gave themselves; membership of a household is taken as it is today.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.modules.finance_config.models import FundType, IncomeCategory
from app.modules.members.models import Household, Member
from app.modules.members.repository import full_name
from app.modules.receipts.models import (
    BatchStatus,
    CollectionBatch,
    PaymentMethod,
    Receipt,
    ReceiptLine,
    RecordStatus,
)
from app.modules.reports.registers import NO, _report, col, period_text
from app.modules.reports.schemas import Cell, ListReport, ReportTable

METHOD_SW = {
    PaymentMethod.CASH: "Taslimu",
    PaymentMethod.MOBILE_MONEY: "M-Pesa",
    PaymentMethod.BANK_TRANSFER: "Benki",
    PaymentMethod.CHEQUE: "Hundi",
}
GROUP_SW = {FundType.CONFERENCE: "Fedha za Amana", FundType.LOCAL: "Kanisa mahalia"}
CONFIDENTIAL_NOTE = (
    "SIRI: taarifa hii ni ya mtoaji na kanisa tu. Usiitoe kwa mtu mwingine wala usiiache"
    " mahali pa wazi."
)
OWN_NOTE = (
    "Michango iliyotolewa kwa jina la familia haimo hapa. Ukiona kosa, wasiliana na"
    " Mhazini ukiwa na risiti yako."
)
COUNTED_NOTE = (
    "Zimehesabiwa risiti za makundi yaliyothibitishwa na kuingizwa vitabuni tu, kwa tarehe"
    " ya Sabato ya kundi; risiti zilizofutwa hazihesabiwi."
)


@dataclass
class _Kind:
    group: FundType
    order: int
    name: str
    amount: Decimal = Decimal(0)
    receipts: set[str] = field(default_factory=set)


async def giving_statement(
    session: AsyncSession,
    *,
    member_id: int | None,
    household_id: int | None,
    date_from: date,
    date_to: date,
    today: date,
    own: bool = False,
) -> ListReport:
    """Exactly one of member_id and household_id (the router checks). `own`: a member
    reading their own statement (giving.own), who is told what it leaves out."""
    notes: list[str] = []
    if member_id is not None:
        member = await session.get(Member, member_id)
        if member is None:
            raise not_found("MEMBER_NOT_FOUND", "Member not found")
        giver = Receipt.member_id == member.id
        notes.append(f"Mshiriki: {full_name(member)} (Na. {member.member_no})")
        report_name = f"michango-{member.member_no}"
        household = False
    else:
        found = await session.get(Household, household_id)
        if found is None:
            raise not_found("HOUSEHOLD_NOT_FOUND", "Household not found")
        members = list(
            (
                await session.scalars(
                    select(Member)
                    .where(Member.household_id == found.id)
                    .order_by(Member.last_name, Member.first_name)
                )
            ).all()
        )
        giver = or_(
            Receipt.household_id == found.id,
            Receipt.member_id.in_([m.id for m in members]),  # an empty IN is false
        )
        notes.append(f"Familia: {found.name}")
        if members:
            notes.append("Wanafamilia: " + ", ".join(full_name(m) for m in members))
        report_name = f"michango-familia-{found.id}"
        household = True
    notes.append(COUNTED_NOTE)
    if own:
        notes.append(OWN_NOTE)
    notes.append(CONFIDENTIAL_NOTE)

    rows = (
        await session.execute(
            select(
                CollectionBatch.week_ending_date,
                Receipt.receipt_no,
                Receipt.giver_name,
                Receipt.payment_method,
                IncomeCategory.id,
                IncomeCategory.name_sw,
                IncomeCategory.grid_group,
                IncomeCategory.display_order,
                ReceiptLine.amount,
            )
            .join(Receipt, Receipt.batch_id == CollectionBatch.id)
            .join(ReceiptLine, ReceiptLine.receipt_id == Receipt.id)
            .join(IncomeCategory, IncomeCategory.id == ReceiptLine.income_category_id)
            .where(
                giver,
                CollectionBatch.status == BatchStatus.POSTED,
                Receipt.status == RecordStatus.ACTIVE,
                CollectionBatch.week_ending_date.between(date_from, date_to),
            )
            .order_by(
                CollectionBatch.week_ending_date,
                Receipt.receipt_no,
                IncomeCategory.grid_group,
                IncomeCategory.display_order,
            )
        )
    ).all()

    # Totals by kind of giving, Conference (trust) funds first, in the grid's order.
    kinds: dict[int, _Kind] = {}
    for r in rows:
        kind = kinds.setdefault(r.id, _Kind(r.grid_group, r.display_order, r.name_sw))
        kind.amount += r.amount
        kind.receipts.add(r.receipt_no)
    ordered = sorted(
        kinds.values(), key=lambda k: (k.group != FundType.CONFERENCE, k.order, k.name)
    )
    total = sum((r.amount for r in rows), Decimal(0))
    summary = ReportTable(
        title="MUHTASARI KWA AINA YA MCHANGO",
        columns=[
            NO,
            col("Aina ya mchango"),
            col("Kundi"),
            col("Risiti", "number"),
            col("Kiasi (TSh)", "money"),
        ],
        rows=[
            [i, k.name, GROUP_SW[k.group], len(k.receipts), k.amount]
            for i, k in enumerate(ordered, start=1)
        ],
        total=[None, "JUMLA", None, len({r.receipt_no for r in rows}), total],
    )

    columns = [col("Tarehe", "date"), col("Na. ya risiti")]
    if household:
        columns.append(col("Mtoaji"))
    columns += [col("Njia"), col("Aina ya mchango"), col("Kiasi (TSh)", "money")]
    detail_rows: list[list[Cell]] = []
    for r in rows:
        cells: list[Cell] = [r.week_ending_date, r.receipt_no]
        if household:
            cells.append(r.giver_name)
        cells += [METHOD_SW[r.payment_method], r.name_sw, r.amount]
        detail_rows.append(cells)
    detail_total: list[Cell] = ["JUMLA", *[None] * (len(columns) - 2)]
    detail = ReportTable(
        title="MICHANGO KWA KILA RISITI",
        columns=columns,
        rows=detail_rows,
        total=[*detail_total, total],  # under Kiasi, the last column
    )

    report = await _report(
        session,
        today,
        report=report_name,
        title="TAARIFA YA MICHANGO YA FAMILIA" if household else "TAARIFA YA MICHANGO YA MSHIRIKI",
        period=period_text(date_from, date_to),
        tables=[summary, detail],
        notes=notes,
        signers=[("Mhazini", "TREASURER")],
    )
    report.confidential = True
    return report
