"""Hazina workbook import: stage, review, commit (BR-ADM-04, Database Design §9).

1. **Stage**: the workbook is read (`workbook.py`) and kept with a suggested giver for
   each distinct name (`matching.py`). Nothing is in the books yet.
2. **Review**: the treasurer confirms or corrects each week's date, leaves out weeks,
   and confirms who each name is. Problems are worked out afresh on every read, because
   they depend on what is in the database now (receipt numbers used since, closed months).
3. **Commit**: each week becomes an IMPORT batch in DRAFT, saved through the ordinary
   receipt grid, so the splits are those in effect on the week's date and every receipt
   rule applies. The batches then go through submit → verify (someone else) → post like
   any other week: an import is checked by a second person too (P11).
"""

import hashlib
from collections import Counter, defaultdict
from collections.abc import Iterable
from decimal import Decimal

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import church_today
from app.core.errors import ApiError, business_rule, conflict, not_found
from app.core.security import utcnow
from app.modules.finance_config.models import IncomeCategory
from app.modules.imports import matching
from app.modules.imports.models import ImportJob, ImportStatus
from app.modules.imports.schemas import (
    CategoryName,
    CategoryTotal,
    Choice,
    GiverOut,
    ImportChanges,
    ImportDetail,
    ImportOut,
    Problem,
    Staged,
    StagedGiver,
    StagedRow,
    StagedWeek,
    Suggestion,
    WeekOut,
)
from app.modules.imports.workbook import Workbook
from app.modules.members.models import Household, Member
from app.modules.members.repository import full_name
from app.modules.periods.guard import batch_month
from app.modules.periods.models import FiscalPeriod, PeriodStatus
from app.modules.receipts import repository as receipts_repository
from app.modules.receipts import service as receipts
from app.modules.receipts.models import (
    BatchType,
    CollectionBatch,
    GiverType,
    Receipt,
)
from app.modules.receipts.schemas import BatchCreate, GridRow
from app.modules.users.models import User

ZERO = Decimal("0.00")
KIND = "HAZINA"
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _staged(job: ImportJob) -> Staged:
    if job.content is None:
        raise conflict("IMPORT_FINISHED", "This import is already committed or discarded")
    return Staged.model_validate(job.content)


def _keep(job: ImportJob, staged: Staged) -> None:
    job.content = staged.model_dump(mode="json")
    included = [w for w in staged.weeks if w.include]
    rows = [r for w in included for r in w.rows if r.amounts]
    job.weeks = len(included)
    job.receipts = len(rows)
    job.total = sum((a for r in rows for a in r.amounts.values()), ZERO)


async def require_job(session: AsyncSession, job_id: int, *, lock: bool = False) -> ImportJob:
    query = select(ImportJob).where(ImportJob.id == job_id)
    if lock:
        query = query.with_for_update()
    job = (await session.execute(query)).scalar_one_or_none()
    if job is None:
        raise not_found("IMPORT_NOT_FOUND", "Import not found")
    return job


def _require_staged(job: ImportJob) -> None:
    if job.status != ImportStatus.STAGED:
        raise conflict("IMPORT_FINISHED", "This import is already committed or discarded")


# --- Stage -----------------------------------------------------------------------------


async def _people(
    session: AsyncSession,
) -> tuple[list[matching.Person], list[matching.Household]]:
    """Everyone who ever gave: transferred-out and deceased members too (history)."""
    members = await session.execute(
        select(
            Member.id, Member.first_name, Member.middle_name, Member.last_name, Member.member_no
        ).where(Member.deleted_at.is_(None))
    )
    households = await session.execute(select(Household.id, Household.name, Household.address))
    return (
        [matching.person(*row) for row in members],
        [matching.household(*row) for row in households],
    )


async def stage(
    session: AsyncSession, book: Workbook, *, file_name: str, digest: str, user_id: int
) -> ImportJob:
    people, households = await _people(session)
    givers: dict[str, StagedGiver] = {}
    weeks: list[StagedWeek] = []
    for week in book.weeks:
        rows: list[StagedRow] = []
        for row in week.rows:
            key = matching.normalize(row.name)
            if key not in givers:
                found = matching.match(row.name, people, households)
                givers[key] = StagedGiver(
                    key=key,
                    name=row.name or "",
                    suggestions=[
                        Suggestion(
                            giver_type="MEMBER" if c.giver_type == "MEMBER" else "HOUSEHOLD",
                            id=c.id,
                            name=c.name,
                            detail=c.detail,
                            score=c.score,
                        )
                        for c in found.candidates
                    ],
                    choice=Choice(
                        giver_type=GiverType(found.giver_type),
                        member_id=found.member_id,
                        household_id=found.household_id,
                    ),
                    automatic=found.giver_type in ("MEMBER", "HOUSEHOLD"),
                )
            rows.append(
                StagedRow(
                    row=row.row,
                    name=row.name,
                    receipt_no=row.receipt_no,
                    amounts=row.amounts,
                    notes=row.notes,
                    giver_key=key,
                )
            )
        weeks.append(
            StagedWeek(
                key=f"{week.sheet}!{week.row}",
                sheet=week.sheet,
                row=week.row,
                date_text=week.date_text,
                detected_date=week.week_date,
                week_date=week.week_date,
                columns=week.columns,
                rows=rows,
                workbook_totals=week.workbook_totals,
                notes=week.notes,
            )
        )
    job = ImportJob(kind=KIND, file_name=file_name[:255], file_sha256=digest, created_by=user_id)
    _keep(job, Staged(weeks=weeks, givers=list(givers.values()), empty_weeks=book.empty_weeks))
    session.add(job)
    await session.flush()
    await session.refresh(job)
    return job


# --- Review ----------------------------------------------------------------------------


async def _chosen(session: AsyncSession, choice: Choice) -> Suggestion | None:
    """The member or household chosen, as a suggestion, so the screen can name it."""
    if choice.giver_type == GiverType.MEMBER and choice.member_id:
        member = await session.scalar(
            select(Member).where(Member.id == choice.member_id, Member.deleted_at.is_(None))
        )
        if member is not None:
            return Suggestion(
                giver_type="MEMBER",
                id=member.id,
                name=full_name(member),
                detail=member.member_no,
                score=0,
            )
    elif choice.giver_type == GiverType.HOUSEHOLD and choice.household_id:
        home = await session.get(Household, choice.household_id)
        if home is not None:
            return Suggestion(
                giver_type="HOUSEHOLD", id=home.id, name=home.name, detail=home.address, score=0
            )
    else:
        return None
    raise business_rule("GIVER_REQUIRED", "Choose the member or household")


async def apply_changes(session: AsyncSession, job: ImportJob, changes: ImportChanges) -> None:
    _require_staged(job)
    staged = _staged(job)
    weeks = {w.key: w for w in staged.weeks}
    givers = {g.key: g for g in staged.givers}
    for change in changes.weeks:
        week = weeks.get(change.key)
        if week is None:
            raise business_rule("IMPORT_WEEK_UNKNOWN", "This week is not in the import", change.key)
        if change.include is not None:
            week.include = change.include
        if change.week_date is not None:
            week.week_date = change.week_date
    for giver_change in changes.givers:
        giver = givers.get(giver_change.key)
        if giver is None:
            raise business_rule(
                "IMPORT_GIVER_UNKNOWN", "This name is not in the import", giver_change.key
            )
        choice = giver_change.choice
        giver.choice = Choice(
            giver_type=choice.giver_type,
            member_id=choice.member_id if choice.giver_type == GiverType.MEMBER else None,
            household_id=choice.household_id if choice.giver_type == GiverType.HOUSEHOLD else None,
        )
        chosen = await _chosen(session, giver.choice)
        listed = {(s.giver_type, s.id) for s in giver.suggestions}
        if chosen is not None and (chosen.giver_type, chosen.id) not in listed:
            giver.suggestions.append(chosen)  # found by searching: keep it in the list
        giver.automatic = False
    _keep(job, staged)


async def _categories(session: AsyncSession) -> dict[str, IncomeCategory]:
    rows = await session.execute(select(IncomeCategory))
    return {c.code: c for c in rows.scalars()}


def _week_totals(week: StagedWeek) -> list[CategoryTotal]:
    imported: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for row in week.rows:
        for code, amount in row.amounts.items():
            imported[code] += amount
    codes = list(dict.fromkeys([*week.columns.values(), *imported, *week.workbook_totals]))
    out = []
    for code in codes:
        mine = imported.get(code, ZERO)
        theirs = week.workbook_totals.get(code)
        if mine == ZERO and not theirs:
            continue
        out.append(
            CategoryTotal(
                code=code, imported=mine, workbook=theirs, difference=mine - (theirs or ZERO)
            )
        )
    return out


async def _taken_numbers(session: AsyncSession, numbers: Iterable[str]) -> set[str]:
    wanted = sorted(set(numbers))
    taken: set[str] = set()
    for start in range(0, len(wanted), 500):
        rows = await session.execute(
            select(Receipt.receipt_no).where(Receipt.receipt_no.in_(wanted[start : start + 500]))
        )
        taken.update(rows.scalars())
    return taken


async def find_problems(
    session: AsyncSession, staged: Staged, categories: dict[str, IncomeCategory]
) -> list[Problem]:
    problems: list[Problem] = []

    def add(
        code: str, message: str, *, blocking: bool, week: str | None = None, row: int | None = None
    ) -> None:
        problems.append(Problem(code=code, message=message, week=week, row=row, blocking=blocking))

    included = [w for w in staged.weeks if w.include]
    if not included:
        add("NOTHING_TO_IMPORT", "Every week is left out", blocking=True)
    givers = {g.key: g for g in staged.givers}
    today = church_today()

    # Dates, closed months, splits.
    dated = [w for w in included if w.week_date is not None]
    months = {batch_month(w.week_date) for w in dated if w.week_date is not None}
    closed: set[tuple[int, int]] = set()
    if months:
        rows = await session.execute(
            select(FiscalPeriod.year, FiscalPeriod.month).where(
                tuple_(FiscalPeriod.year, FiscalPeriod.month).in_(sorted(months)),
                FiscalPeriod.status == PeriodStatus.CLOSED,
            )
        )
        closed = {(y, m) for y, m in rows}
    imported_dates = set()
    if dated:
        rows = await session.execute(
            select(CollectionBatch.week_ending_date).where(
                CollectionBatch.batch_type == BatchType.IMPORT,
                CollectionBatch.week_ending_date.in_({w.week_date for w in dated}),
            )
        )
        imported_dates = set(rows.scalars())
    for week in included:
        where = f"{week.sheet}, row {week.row}"
        day = week.week_date
        if day is None:
            add(
                "WEEK_DATE_MISSING", f"{where}: enter the week's date", blocking=True, week=week.key
            )
        else:
            if day > today:
                add(
                    "BATCH_DATE_IN_FUTURE",
                    f"{where}: {day} is in the future",
                    blocking=True,
                    week=week.key,
                )
            if batch_month(day) in closed:
                add(
                    "PERIOD_CLOSED",
                    f"{where}: the month of {day} is closed",
                    blocking=True,
                    week=week.key,
                )
            if day.weekday() != 5:
                add(
                    "NOT_A_SABBATH",
                    f"{where}: {day} is a {WEEKDAYS[day.weekday()]}, not a Sabbath; check the date",
                    blocking=False,
                    week=week.key,
                )
            if day in imported_dates:
                add(
                    "ALREADY_IMPORTED",
                    f"{where}: an imported batch for {day} already exists",
                    blocking=False,
                    week=week.key,
                )
            codes = {c for r in week.rows for c in r.amounts}
            known = {categories[c].id: c for c in codes if c in categories}
            rules = await receipts_repository.rules_in_effect(session, list(known), day)
            for category_id, code in known.items():
                if not rules.get(category_id):
                    add(
                        "NO_SPLIT_RULE",
                        f"{where}: {code} has no split rule on {day}",
                        blocking=True,
                        week=week.key,
                    )
        for code in sorted({c for r in week.rows for c in r.amounts} - set(categories)):
            add(
                "CATEGORY_UNKNOWN",
                f"{where}: income category {code} does not exist",
                blocking=True,
                week=week.key,
            )
        for note in week.notes:
            add("COLUMN_NOTE", f"{where}: {note}", blocking=False, week=week.key)
        for total in _week_totals(week):
            if total.workbook is not None and total.difference:
                add(
                    "TOTALS_DIFFER",
                    f"{where}: {total.code} rows add up to {total.imported},"
                    f" the workbook total says {total.workbook}",
                    blocking=False,
                    week=week.key,
                )
        for row in week.rows:
            for note in row.notes:
                add(
                    "ROW_NOTE",
                    f"{week.sheet} row {row.row}: {note}",
                    blocking=False,
                    week=week.key,
                    row=row.row,
                )

    # Receipt numbers: once each, and not already in the books.
    numbered = [(w, r) for w in included for r in w.rows if r.amounts and r.receipt_no]
    counts = Counter(r.receipt_no or "" for _, r in numbered)
    taken = await _taken_numbers(session, counts)
    reported: set[str] = set()
    for week, row in numbered:
        number = row.receipt_no or ""
        if number in taken:
            add(
                "RECEIPT_NO_TAKEN",
                f"{week.sheet} row {row.row}: receipt {number} is already in the books",
                blocking=True,
                week=week.key,
                row=row.row,
            )
        elif counts[number] > 1 and number not in reported:
            reported.add(number)
            add(
                "RECEIPT_NO_DUPLICATE",
                f"{week.sheet} row {row.row}: receipt {number} is on {counts[number]} rows",
                blocking=True,
                week=week.key,
                row=row.row,
            )

    # Givers.
    used = {r.giver_key for w in included for r in w.rows if r.amounts}
    member_ids = {g.choice.member_id for g in staged.givers if g.key in used and g.choice.member_id}
    household_ids = {
        g.choice.household_id for g in staged.givers if g.key in used and g.choice.household_id
    }
    found_members = (
        set(
            (
                await session.execute(
                    select(Member.id).where(Member.id.in_(member_ids), Member.deleted_at.is_(None))
                )
            ).scalars()
        )
        if member_ids
        else set()
    )
    found_households = (
        set(
            (
                await session.execute(select(Household.id).where(Household.id.in_(household_ids)))
            ).scalars()
        )
        if household_ids
        else set()
    )
    for key in sorted(used):
        giver = givers[key]
        label = giver.name or "(no name)"
        choice = giver.choice
        if choice.giver_type == GiverType.MEMBER and choice.member_id not in found_members:
            add("GIVER_REQUIRED", f"{label}: choose the member", blocking=True)
        elif (
            choice.giver_type == GiverType.HOUSEHOLD and choice.household_id not in found_households
        ):
            add("GIVER_REQUIRED", f"{label}: choose the household", blocking=True)
        elif choice.giver_type == GiverType.VISITOR and not giver.name:
            add(
                "GIVER_NAME_REQUIRED",
                "A row without a name can only be a loose offering",
                blocking=True,
            )
    return problems


async def _names(session: AsyncSession, ids: Iterable[int]) -> dict[int, str]:
    wanted = set(ids)
    if not wanted:
        return {}
    rows = await session.execute(select(User.id, User.full_name).where(User.id.in_(wanted)))
    return {user_id: name for user_id, name in rows}


async def outs(session: AsyncSession, jobs: list[ImportJob]) -> list[ImportOut]:
    names = await _names(session, [j.created_by for j in jobs])
    return [
        ImportOut(
            id=j.id,
            file_name=j.file_name,
            status=j.status,
            weeks=j.weeks,
            receipts=j.receipts,
            total=j.total,
            batch_ids=j.batch_ids or [],
            created_by_name=names.get(j.created_by, ""),
            created_at=j.created_at,
            finished_at=j.finished_at,
        )
        for j in jobs
    ]


async def detail(session: AsyncSession, job: ImportJob) -> ImportDetail:
    [out] = await outs(session, [job])
    categories = await _categories(session)
    if job.content is None:
        return ImportDetail(
            **out.model_dump(),
            empty_weeks=0,
            categories=[],
            weeks_detail=[],
            givers=[],
            problems=[],
        )
    staged = _staged(job)
    used_by: dict[str, tuple[int, Decimal]] = {}
    for week in staged.weeks:
        if not week.include:
            continue
        for row in week.rows:
            count, total = used_by.get(row.giver_key, (0, ZERO))
            used_by[row.giver_key] = (count + 1, total + sum(row.amounts.values(), ZERO))
    codes = list(dict.fromkeys(c for w in staged.weeks for c in w.columns.values()))
    return ImportDetail(
        **out.model_dump(),
        empty_weeks=staged.empty_weeks,
        categories=[
            CategoryName(code=c, name_sw=categories[c].name_sw, name_en=categories[c].name_en)
            if c in categories
            else CategoryName(code=c, name_sw=c, name_en=c)
            for c in codes
        ],
        weeks_detail=[
            WeekOut(
                key=w.key,
                sheet=w.sheet,
                row=w.row,
                date_text=w.date_text,
                detected_date=w.detected_date,
                week_date=w.week_date,
                include=w.include,
                receipts=sum(1 for r in w.rows if r.amounts),
                total=sum((a for r in w.rows for a in r.amounts.values()), ZERO),
                totals=_week_totals(w),
                rows=w.rows,
                notes=w.notes,
            )
            for w in staged.weeks
        ],
        givers=[
            GiverOut(
                **g.model_dump(),
                rows=used_by.get(g.key, (0, ZERO))[0],
                total=used_by.get(g.key, (0, ZERO))[1],
            )
            for g in staged.givers
        ],
        problems=await find_problems(session, staged, categories),
    )


# --- Commit / discard ------------------------------------------------------------------


def _grid_row(row: StagedRow, choice: Choice, categories: dict[str, IncomeCategory]) -> GridRow:
    return GridRow(
        receipt_no=row.receipt_no,
        giver_type=choice.giver_type,
        member_id=choice.member_id,
        household_id=choice.household_id,
        giver_name=row.name
        if choice.giver_type in (GiverType.VISITOR, GiverType.ANONYMOUS)
        else None,
        lines={categories[code].id: amount for code, amount in row.amounts.items()},
    )


async def commit(session: AsyncSession, job: ImportJob, user_id: int) -> list[CollectionBatch]:
    _require_staged(job)
    staged = _staged(job)
    categories = await _categories(session)
    blocking = [p for p in await find_problems(session, staged, categories) if p.blocking]
    if blocking:
        raise business_rule(
            "IMPORT_HAS_PROBLEMS",
            "Fix the problems listed before importing",
            "; ".join(p.message for p in blocking[:5]),
            extra={"problems": len(blocking)},
        )
    givers = {g.key: g.choice for g in staged.givers}
    batches: list[CollectionBatch] = []
    for week in staged.weeks:
        if not week.include or week.week_date is None:
            continue
        batch = await receipts.create_batch(
            session,
            BatchCreate(
                week_ending_date=week.week_date,
                batch_type=BatchType.IMPORT,
                description=f"Hazina: {job.file_name} · {week.sheet} row {week.row}"[:255],
            ),
            user_id,
        )
        rows = [_grid_row(r, givers[r.giver_key], categories) for r in week.rows if r.amounts]
        try:
            await receipts.save_grid(session, batch, rows, user_id, historical=True)
        except ApiError as err:
            err.detail = f"{week.sheet} row {week.row}: {err.detail or err.title}"
            raise
        # The workbook rows were all cash counted that Sabbath: the count is their total.
        batch.cash_counted = sum((a for r in week.rows for a in r.amounts.values()), ZERO)
        batches.append(batch)
    job.status = ImportStatus.COMMITTED
    job.batch_ids = [b.id for b in batches]
    job.content = None  # the batches hold the receipts now
    job.finished_by = user_id
    job.finished_at = utcnow()
    await session.flush()
    return batches


def discard(job: ImportJob, user_id: int) -> None:
    _require_staged(job)
    job.status = ImportStatus.DISCARDED
    job.content = None
    job.finished_by = user_id
    job.finished_at = utcnow()
