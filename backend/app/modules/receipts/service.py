"""Receipt entry and the batch workflow (BR-RCP-01 to BR-RCP-09, BRL-04/07/08/09).

Draft → Submitted → Verified (by someone other than the preparer, against the counted
cash) → Posted. Rejected batches go back to the preparer for correction. Receipts are
edited as a whole grid while the batch is DRAFT or REJECTED; splits are calculated here,
once, with the rules in effect on the batch's week-ending date, and stored (Database
Design §1 rule 2). A posted receipt is corrected only by voiding it.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import church_today
from app.core.errors import ApiError, business_rule, conflict, not_found
from app.core.models import NumberSequence
from app.core.security import utcnow
from app.core.text import like_escape
from app.modules.finance_config.models import AllocationRule, IncomeCategory
from app.modules.members.models import Household, Member, MembershipStatus
from app.modules.members.repository import full_name, search_conditions
from app.modules.periods.guard import ensure_open
from app.modules.receipts import repository
from app.modules.receipts.allocation import (
    Allocation,
    AllocationError,
    allocate,
    receipt_totals,
)
from app.modules.receipts.models import (
    BatchStatus,
    BatchType,
    CollectionBatch,
    GiverType,
    PaymentMethod,
    Receipt,
    ReceiptAllocation,
    ReceiptLine,
    RecordStatus,
)
from app.modules.receipts.schemas import (
    BatchCreate,
    BatchDetail,
    BatchOut,
    BatchTotals,
    BatchUpdate,
    CashCount,
    Giver,
    GridCategory,
    GridRow,
    NumberGaps,
    ReceiptOut,
)
from app.modules.users.models import User

ZERO = Decimal("0.00")
EDITABLE = (BatchStatus.DRAFT, BatchStatus.REJECTED)
COUNTABLE = (BatchStatus.DRAFT, BatchStatus.REJECTED, BatchStatus.SUBMITTED)
# BRL-09: cannot be chosen as a new giver; their earlier receipts stay as they are.
UNAVAILABLE = (
    MembershipStatus.TRANSFERRED_OUT,
    MembershipStatus.DECEASED,
    MembershipStatus.REMOVED,
)
ANONYMOUS_NAME = "Sadaka isiyo na jina"


def row_error(code: str, title: str, row: int, detail: str | None = None) -> ApiError:
    """A rule broken by one grid row (1-based, as the S/NO column shows)."""
    return business_rule(code, title, detail, extra={"row": row})


# --- Reading ---------------------------------------------------------------------------


async def require_batch(
    session: AsyncSession, batch_id: int, *, lock: bool = False
) -> CollectionBatch:
    query = select(CollectionBatch).where(CollectionBatch.id == batch_id)
    if lock:
        query = query.with_for_update()  # one change to a batch at a time
    batch = (await session.execute(query)).scalar_one_or_none()
    if batch is None:
        raise not_found("BATCH_NOT_FOUND", "Batch not found")
    return batch


async def _names(session: AsyncSession, ids: Iterable[int | None]) -> dict[int, str]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    rows = await session.execute(select(User.id, User.full_name).where(User.id.in_(wanted)))
    return {user_id: name for user_id, name in rows}


async def _totals(
    session: AsyncSession, batches: Sequence[CollectionBatch]
) -> dict[int, BatchTotals]:
    ids = [b.id for b in batches]
    sums: dict[int, tuple[int, Decimal, Decimal, Decimal, Decimal]] = {}
    by_category: dict[int, dict[int, Decimal]] = defaultdict(dict)
    if ids:
        active = Receipt.status == RecordStatus.ACTIVE
        cash = case((Receipt.payment_method == PaymentMethod.CASH, Receipt.total_amount), else_=0)
        rows = await session.execute(
            select(
                Receipt.batch_id,
                func.count(Receipt.id),
                func.sum(Receipt.total_amount),
                func.sum(Receipt.conference_total),
                func.sum(Receipt.local_total),
                func.sum(cash),
            )
            .where(Receipt.batch_id.in_(ids), active)
            .group_by(Receipt.batch_id)
        )
        for batch_id, count, total, conference, local, cash_total in rows:
            sums[batch_id] = (count, total, conference, local, Decimal(cash_total))
        rows = await session.execute(
            select(Receipt.batch_id, ReceiptLine.income_category_id, func.sum(ReceiptLine.amount))
            .join(ReceiptLine, ReceiptLine.receipt_id == Receipt.id)
            .where(Receipt.batch_id.in_(ids), active)
            .group_by(Receipt.batch_id, ReceiptLine.income_category_id)
        )
        for batch_id, category_id, amount in rows:
            by_category[batch_id][category_id] = amount
    out: dict[int, BatchTotals] = {}
    for b in batches:
        count, total, conference, local, cash_total = sums.get(b.id, (0, ZERO, ZERO, ZERO, ZERO))
        out[b.id] = BatchTotals(
            receipts=count,
            total=total,
            conference=conference,
            local=local,
            cash=cash_total,
            difference=None if b.cash_counted is None else b.cash_counted - cash_total,
            by_category=by_category.get(b.id, {}),
        )
    return out


async def batch_outs(session: AsyncSession, batches: Sequence[CollectionBatch]) -> list[BatchOut]:
    totals = await _totals(session, batches)
    names = await _names(
        session, [u for b in batches for u in (b.prepared_by, b.verified_by, b.posted_by)]
    )
    return [
        BatchOut(
            id=b.id,
            week_ending_date=b.week_ending_date,
            batch_type=b.batch_type,
            description=b.description,
            status=b.status,
            cash_counted=b.cash_counted,
            count_details=b.count_details,
            prepared_by=b.prepared_by,
            prepared_by_name=names.get(b.prepared_by, ""),
            submitted_at=b.submitted_at,
            verified_by=b.verified_by,
            verified_by_name=names.get(b.verified_by) if b.verified_by else None,
            verified_at=b.verified_at,
            posted_by_name=names.get(b.posted_by) if b.posted_by else None,
            posted_at=b.posted_at,
            rejection_reason=b.rejection_reason,
            created_at=b.created_at,
            totals=totals[b.id],
        )
        for b in batches
    ]


async def grid_categories(
    session: AsyncSession, on: date, used: Iterable[int] = ()
) -> list[GridCategory]:
    """Active categories with a split on the date, plus any already used in the batch."""
    with_rules = select(AllocationRule.income_category_id).where(
        AllocationRule.effective_from <= on,
        or_(AllocationRule.effective_to.is_(None), AllocationRule.effective_to >= on),
    )
    condition = (IncomeCategory.is_active.is_(True)) & IncomeCategory.id.in_(with_rules)
    used_ids = list(used)
    if used_ids:
        condition = condition | IncomeCategory.id.in_(used_ids)
    rows = await session.execute(
        select(IncomeCategory)
        .where(condition)
        .order_by(IncomeCategory.grid_group, IncomeCategory.display_order, IncomeCategory.code)
    )
    return [
        GridCategory(
            id=c.id, code=c.code, name_sw=c.name_sw, name_en=c.name_en, grid_group=c.grid_group
        )
        for c in rows.scalars()
    ]


async def batch_detail(session: AsyncSession, batch: CollectionBatch) -> BatchDetail:
    [out] = await batch_outs(session, [batch])
    receipts = list(
        (
            await session.execute(
                select(Receipt).where(Receipt.batch_id == batch.id).order_by(Receipt.line_no)
            )
        ).scalars()
    )
    lines: dict[int, dict[int, Decimal]] = defaultdict(dict)
    if receipts:
        rows = await session.execute(
            select(ReceiptLine).where(ReceiptLine.receipt_id.in_([r.id for r in receipts]))
        )
        for line in rows.scalars():
            lines[line.receipt_id][line.income_category_id] = line.amount
    names = await _names(session, [r.voided_by for r in receipts])
    used = {cid for receipt_lines in lines.values() for cid in receipt_lines}
    return BatchDetail(
        **out.model_dump(),
        categories=await grid_categories(session, batch.week_ending_date, used),
        receipts=[
            ReceiptOut(
                id=r.id,
                line_no=r.line_no,
                receipt_no=r.receipt_no,
                giver_type=r.giver_type,
                member_id=r.member_id,
                household_id=r.household_id,
                giver_name=r.giver_name,
                payment_method=r.payment_method,
                payment_ref=r.payment_ref,
                lines=lines.get(r.id, {}),
                total_amount=r.total_amount,
                conference_total=r.conference_total,
                local_total=r.local_total,
                status=r.status,
                void_reason=r.void_reason,
                voided_at=r.voided_at,
                voided_by_name=names.get(r.voided_by) if r.voided_by else None,
            )
            for r in receipts
        ],
    )


# --- Batches ---------------------------------------------------------------------------


async def _check_date(
    session: AsyncSession, week: date, batch_type: BatchType, batch_id: int | None = None
) -> None:
    if week > church_today():
        raise business_rule("BATCH_DATE_IN_FUTURE", "The batch date is in the future")
    if batch_type == BatchType.SABBATH:
        if week.weekday() != 5:
            raise business_rule("NOT_A_SABBATH", "A Sabbath batch is dated on a Saturday")
        same = select(CollectionBatch.id).where(
            CollectionBatch.week_ending_date == week,
            CollectionBatch.batch_type == BatchType.SABBATH,
        )
        if batch_id is not None:
            same = same.where(CollectionBatch.id != batch_id)
        if await session.scalar(same.limit(1)) is not None:
            raise conflict(
                "SABBATH_BATCH_EXISTS", "This Sabbath already has a batch; add receipts to it"
            )


async def create_batch(session: AsyncSession, body: BatchCreate, user_id: int) -> CollectionBatch:
    await ensure_open(session, batch_dates=[body.week_ending_date])
    await _check_date(session, body.week_ending_date, body.batch_type)
    batch = CollectionBatch(**body.model_dump(), prepared_by=user_id)
    session.add(batch)
    await session.flush()
    await session.refresh(batch)
    return batch


async def update_batch(session: AsyncSession, batch: CollectionBatch, body: BatchUpdate) -> None:
    _require_editable(batch)
    changes = body.model_dump(exclude_unset=True)
    week = changes.get("week_ending_date") or batch.week_ending_date
    await ensure_open(session, batch_dates=[batch.week_ending_date, week])
    batch_type = changes.get("batch_type") or batch.batch_type
    if week != batch.week_ending_date:
        has_receipts = await session.scalar(
            select(Receipt.id).where(Receipt.batch_id == batch.id).limit(1)
        )
        if has_receipts is not None:
            raise business_rule(
                "BATCH_HAS_RECEIPTS", "Remove the receipts before changing the batch date"
            )
    if week != batch.week_ending_date or batch_type != batch.batch_type:
        await _check_date(session, week, batch_type, batch.id)
    batch.week_ending_date = week
    batch.batch_type = batch_type
    if "description" in changes:
        batch.description = changes["description"]


def _require_editable(batch: CollectionBatch) -> None:
    if batch.status not in EDITABLE:
        raise conflict("BATCH_NOT_EDITABLE", "Only a draft or rejected batch can be changed")


async def _require_open(session: AsyncSession, batch: CollectionBatch) -> None:
    await ensure_open(session, batch_dates=[batch.week_ending_date])


# --- The grid --------------------------------------------------------------------------


@dataclass
class _Row:
    source: GridRow
    number: int  # 1-based
    receipt: Receipt | None
    receipt_no: str | None
    member_id: int | None
    household_id: int | None
    giver_name: str
    amounts: dict[int, Decimal]


async def _next_receipt_no(session: AsyncSession) -> str:
    sequence = (
        await session.execute(
            select(NumberSequence)
            .where(NumberSequence.code == "RECEIPT", NumberSequence.year == 0)
            .with_for_update()
        )
    ).scalar_one()
    value = sequence.next_value
    sequence.next_value = value + 1
    return f"{sequence.prefix}{str(value).zfill(sequence.pad_length)}"


async def _check_givers(session: AsyncSession, rows: list[_Row], *, historical: bool) -> None:
    member_ids = {r.source.member_id for r in rows if r.source.giver_type == GiverType.MEMBER}
    household_ids = {
        r.source.household_id for r in rows if r.source.giver_type == GiverType.HOUSEHOLD
    }
    members = {
        m.id: m
        for m in (
            await session.execute(
                select(Member).where(
                    Member.id.in_({i for i in member_ids if i}), Member.deleted_at.is_(None)
                )
            )
        ).scalars()
    }
    households = {
        h.id: h
        for h in (
            await session.execute(
                select(Household).where(Household.id.in_({i for i in household_ids if i}))
            )
        ).scalars()
    }
    for row in rows:
        src = row.source
        previous = row.receipt
        if src.giver_type == GiverType.MEMBER:
            member = members.get(src.member_id or 0)
            if member is None:
                raise row_error("GIVER_REQUIRED", "Choose the member", row.number)
            changed = previous is None or previous.member_id != member.id
            if changed and not historical and member.membership_status in UNAVAILABLE:
                raise row_error(
                    "MEMBER_NOT_ELIGIBLE",
                    "This member is transferred out, deceased or removed",
                    row.number,
                )
            row.member_id, row.giver_name = member.id, full_name(member)
        elif src.giver_type == GiverType.HOUSEHOLD:
            household = households.get(src.household_id or 0)
            if household is None:
                raise row_error("GIVER_REQUIRED", "Choose the household", row.number)
            row.household_id, row.giver_name = household.id, household.name
        elif src.giver_type == GiverType.VISITOR:
            if not src.giver_name:
                raise row_error("GIVER_NAME_REQUIRED", "Type the visitor's name", row.number)
            row.giver_name = src.giver_name
        else:
            row.giver_name = src.giver_name or ANONYMOUS_NAME


async def _check_numbers(session: AsyncSession, batch: CollectionBatch, rows: list[_Row]) -> None:
    seen: dict[str, int] = {}
    for row in rows:
        if row.receipt_no is None:
            continue
        if row.receipt_no in seen:
            raise row_error(
                "RECEIPT_NO_DUPLICATE",
                "The same receipt number is on two rows",
                row.number,
                f"also row {seen[row.receipt_no]}",
            )
        seen[row.receipt_no] = row.number
    if not seen:
        return
    taken = await session.execute(
        select(Receipt.receipt_no, Receipt.batch_id).where(
            Receipt.receipt_no.in_(list(seen)), Receipt.batch_id != batch.id
        )
    )
    for number, other_batch in taken:
        raise row_error(
            "RECEIPT_NO_TAKEN",
            "This receipt number is already used",
            seen[number],
            f"batch {other_batch}",
        )


async def save_grid(
    session: AsyncSession,
    batch: CollectionBatch,
    grid: Sequence[GridRow],
    user_id: int,
    *,
    historical: bool = False,
) -> None:
    """`historical`: an imported past week, whose givers may since have left or died."""
    _require_editable(batch)
    await _require_open(session, batch)
    existing = {
        r.id: r
        for r in (
            await session.execute(select(Receipt).where(Receipt.batch_id == batch.id))
        ).scalars()
    }
    rows: list[_Row] = []
    for index, src in enumerate(grid, start=1):
        receipt = None
        if src.id is not None:
            receipt = existing.get(src.id)
            if receipt is None:
                raise row_error("RECEIPT_NOT_IN_BATCH", "This row is not in the batch", index)
        amounts = {cid: amount for cid, amount in src.lines.items() if amount > 0}
        if not amounts:
            raise row_error("ROW_EMPTY", "Enter at least one amount", index)
        number = (src.receipt_no or "").strip() or None
        if number is None and receipt is not None:
            number = receipt.receipt_no  # a saved row keeps its number
        rows.append(_Row(src, index, receipt, number, None, None, "", amounts))

    await _check_givers(session, rows, historical=historical)
    await _check_numbers(session, batch, rows)

    # Split every line with the rules of the batch date (BR-CFG-04).
    category_ids = {cid for row in rows for cid in row.amounts}
    rules = await repository.rules_in_effect(session, category_ids, batch.week_ending_date)
    splits: list[dict[int, list[Allocation]]] = []
    for row in rows:
        split: dict[int, list[Allocation]] = {}
        for category_id, amount in row.amounts.items():
            try:
                split[category_id] = allocate(amount, rules.get(category_id, []))
            except AllocationError as err:
                raise business_rule(
                    err.code,
                    "This amount cannot be split",
                    str(err),
                    extra={"row": row.number, "category_id": category_id},
                ) from err
        splits.append(split)

    # Apply: removed rows go (DRAFT/REJECTED only, so no posted figure changes) ...
    kept = {row.receipt.id for row in rows if row.receipt is not None}
    for receipt_id, receipt in existing.items():
        if receipt_id not in kept:
            await session.delete(receipt)
    if existing:
        await session.execute(
            delete(ReceiptLine).where(ReceiptLine.receipt_id.in_(list(existing)))
        )  # allocations go with their lines (ON DELETE CASCADE)
    # ... numbers moving between saved rows first take a placeholder (the column is unique).
    for row in rows:
        if row.receipt is not None and row.receipt.receipt_no != row.receipt_no:
            row.receipt.receipt_no = f"~{row.receipt.id}"
    try:
        await session.flush()
        for row, split in zip(rows, splits, strict=True):
            totals = receipt_totals(a for allocs in split.values() for a in allocs)
            receipt = row.receipt or Receipt(batch_id=batch.id, created_by=user_id)
            receipt.receipt_no = row.receipt_no or await _next_receipt_no(session)
            receipt.line_no = row.number
            receipt.giver_type = row.source.giver_type
            receipt.member_id = row.member_id
            receipt.household_id = row.household_id
            receipt.giver_name = row.giver_name
            receipt.payment_method = row.source.payment_method
            receipt.payment_ref = row.source.payment_ref
            receipt.total_amount = totals.total
            receipt.conference_total = totals.conference
            receipt.local_total = totals.local
            if row.receipt is not None:
                receipt.updated_by = user_id
            else:
                session.add(receipt)
            await session.flush()
            for category_id, allocations in split.items():
                line = ReceiptLine(
                    receipt_id=receipt.id,
                    income_category_id=category_id,
                    amount=row.amounts[category_id],
                )
                session.add(line)
                await session.flush()
                session.add_all(
                    ReceiptAllocation(
                        receipt_line_id=line.id,
                        fund_account_id=a.fund_account_id,
                        allocation_rule_id=a.rule_id,
                        amount=a.amount,
                    )
                    for a in allocations
                )
        await session.flush()
    except IntegrityError as exc:
        # Another batch took a number between the check and the save.
        raise conflict("RECEIPT_NO_TAKEN", "A receipt number is already used") from exc


async def set_cash_count(session: AsyncSession, batch: CollectionBatch, body: CashCount) -> None:
    if batch.status not in COUNTABLE:
        raise conflict("BATCH_NOT_EDITABLE", "The cash count is fixed once the batch is verified")
    await _require_open(session, batch)
    details = {k: v for k, v in (body.count_details or {}).items() if v > 0}
    if body.count_details is not None:
        counted = sum((Decimal(k) * v for k, v in details.items()), ZERO)
        if body.cash_counted is not None and body.cash_counted != counted:
            raise business_rule("CASH_COUNT_MISMATCH", "The total does not match the denominations")
        batch.count_details, batch.cash_counted = details, counted
    else:
        batch.count_details, batch.cash_counted = None, body.cash_counted


# --- Workflow --------------------------------------------------------------------------


async def submit(session: AsyncSession, batch: CollectionBatch) -> None:
    _require_editable(batch)
    await _require_open(session, batch)
    has_receipts = await session.scalar(
        select(Receipt.id).where(Receipt.batch_id == batch.id).limit(1)
    )
    if has_receipts is None:
        raise business_rule("BATCH_EMPTY", "Enter receipts before submitting")
    batch.status = BatchStatus.SUBMITTED
    batch.submitted_at = utcnow()
    batch.rejection_reason = None


def _require_checker(batch: CollectionBatch, user_id: int) -> None:
    if batch.status != BatchStatus.SUBMITTED:
        raise conflict("BATCH_NOT_SUBMITTED", "Only a submitted batch can be verified")
    if user_id == batch.prepared_by:
        raise business_rule(
            "PREPARER_CANNOT_VERIFY", "Someone other than the preparer must check this batch"
        )


async def verify(
    session: AsyncSession, batch: CollectionBatch, user_id: int, note: str | None
) -> None:
    _require_checker(batch, user_id)
    await _require_open(session, batch)
    if batch.cash_counted is None:
        raise business_rule("CASH_NOT_COUNTED", "Record the counted cash first")
    [totals] = (await _totals(session, [batch])).values()
    if totals.difference and not (note and note.strip()):
        raise business_rule(
            "CASH_DIFFERENCE_NEEDS_NOTE",
            "The counted cash differs from the cash receipts: explain the difference",
            str(totals.difference),
        )
    batch.status = BatchStatus.VERIFIED
    batch.verified_by = user_id
    batch.verified_at = utcnow()


async def reject(session: AsyncSession, batch: CollectionBatch, user_id: int, reason: str) -> None:
    _require_checker(batch, user_id)
    await _require_open(session, batch)
    batch.status = BatchStatus.REJECTED
    batch.rejection_reason = reason


async def post(session: AsyncSession, batch: CollectionBatch, user_id: int) -> None:
    if batch.status != BatchStatus.VERIFIED:
        raise conflict("BATCH_NOT_VERIFIED", "Only a verified batch can be posted")
    await _require_open(session, batch)
    batch.status = BatchStatus.POSTED
    batch.posted_by = user_id
    batch.posted_at = utcnow()


async def void_receipt(
    session: AsyncSession, receipt_id: int, user_id: int, reason: str
) -> Receipt:
    receipt = (
        await session.execute(select(Receipt).where(Receipt.id == receipt_id).with_for_update())
    ).scalar_one_or_none()
    if receipt is None:
        raise not_found("RECEIPT_NOT_FOUND", "Receipt not found")
    batch = await require_batch(session, receipt.batch_id)
    if batch.status != BatchStatus.POSTED:
        raise conflict("RECEIPT_NOT_POSTED", "Change a receipt in its batch until it is posted")
    if receipt.status == RecordStatus.VOID:
        raise conflict("RECEIPT_ALREADY_VOID", "This receipt is already void")
    await _require_open(session, batch)
    receipt.status = RecordStatus.VOID
    receipt.void_reason = reason
    receipt.voided_by = user_id
    receipt.voided_at = utcnow()
    receipt.updated_by = user_id
    return receipt


# --- Lookups ---------------------------------------------------------------------------


async def search_givers(session: AsyncSession, q: str) -> list[Giver]:
    """Members who may give (BRL-09) and active households, for the grid's type-ahead."""
    q = q.strip()
    if len(q) < 2:
        return []
    members = await session.execute(
        select(Member)
        .where(
            Member.deleted_at.is_(None),
            Member.membership_status.not_in(UNAVAILABLE),
            *search_conditions(q),
        )
        .order_by(Member.first_name, Member.last_name)
        .limit(10)
    )
    households = await session.execute(
        select(Household)
        .where(Household.is_active.is_(True), Household.name.like(f"%{like_escape(q)}%"))
        .order_by(Household.name)
        .limit(5)
    )
    return [
        Giver(giver_type="MEMBER", id=m.id, name=full_name(m), detail=m.member_no)
        for m in members.scalars()
    ] + [
        Giver(giver_type="HOUSEHOLD", id=h.id, name=h.name, detail=h.address)
        for h in households.scalars()
    ]


async def number_owner(session: AsyncSession, number: str) -> int | None:
    return await session.scalar(
        select(Receipt.batch_id).where(Receipt.receipt_no == number.strip())
    )


async def number_gaps(session: AsyncSession, from_no: int, to_no: int) -> NumberGaps:
    """Numbers from the receipt books (digits only) not yet used, voids counting as used."""
    numbers = (
        await session.execute(
            select(Receipt.receipt_no).where(Receipt.receipt_no.regexp_match("^[0-9]{1,9}$"))
        )
    ).scalars()
    used = {n for n in (int(x) for x in numbers) if from_no <= n <= to_no}
    return NumberGaps(
        from_no=from_no,
        to_no=to_no,
        used=len(used),
        missing=[n for n in range(from_no, to_no + 1) if n not in used],
    )
