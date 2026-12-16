"""Printed lists (BR-RPT-09..11): leadership, membership and assets, in Kiswahili.

Each builder returns one `ListReport`: the screen shows it, and `render` prints the same
body as PDF or Excel. The lists read what the screens read, within the same limits (an
asset reader sees only the assets in their scope).
"""

from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exports import day_month_year
from app.modules.assets import service as assets
from app.modules.assets.models import AssetCategory, AssetStatus, DisposalStatus
from app.modules.baptisms.models import BaptismEvent, BaptismRecord
from app.modules.church.models import Church, ChurchProfile
from app.modules.departments.models import Department
from app.modules.leadership import service as leadership
from app.modules.leadership.models import AppointmentStatus, LeadershipTerm, TermStatus
from app.modules.members.models import (
    Gender,
    JoinMethod,
    Member,
    MembershipStatus,
    MemberStatusHistory,
)
from app.modules.members.repository import age_band, age_on, full_name
from app.modules.members.schemas import AGE_BANDS
from app.modules.reports.schemas import (
    Cell,
    ColumnKind,
    ListReport,
    ReportColumn,
    ReportTable,
    Signer,
)
from app.modules.transfers.models import Direction, MembershipTransfer, TransferStatus
from app.modules.users.repository import Principal

MembershipType = Literal["register", "stats", "transfers", "baptisms", "deaths"]
AssetReportType = Literal["register", "expiring", "disposed"]

STATUS_SW = {
    MembershipStatus.ACTIVE: "Hai",
    MembershipStatus.NON_MEMBER: "Si mshiriki",
    MembershipStatus.INACTIVE: "Hahudhurii",
    MembershipStatus.TRANSFERRED_OUT: "Amehamia kanisa lingine",
    MembershipStatus.DECEASED: "Amefariki",
    MembershipStatus.REMOVED: "Ameondolewa",
}
GENDER_SW = {Gender.M: "Me", Gender.F: "Ke"}
JOIN_SW = {
    JoinMethod.BAPTISM: "Ubatizo",
    JoinMethod.PROFESSION_OF_FAITH: "Ukiri wa imani",
    JoinMethod.TRANSFER_IN: "Uhamisho",
    JoinMethod.OTHER: "Njia nyingine",
}
BAND_SW = {
    "0-12": "Miaka 0-12",
    "13-18": "Miaka 13-18",
    "19-35": "Miaka 19-35",
    "36-59": "Miaka 36-59",
    "60+": "Miaka 60 na zaidi",
    "UNKNOWN": "Umri haujulikani",
}
APPOINTMENT_SW = {
    AppointmentStatus.ACTIVE: "Anahudumu",
    AppointmentStatus.RESIGNED: "Amejiuzulu",
    AppointmentStatus.REPLACED: "Amebadilishwa",
    AppointmentStatus.ENDED: "Muda umeisha",
}
TERM_SW = {
    TermStatus.DRAFT: "Rasimu",
    TermStatus.CURRENT: "Wa sasa",
    TermStatus.CLOSED: "Umefungwa",
}
ASSET_STATUS_SW = {
    AssetStatus.ACTIVE: "Inatumika",
    AssetStatus.UNDER_REPAIR: "Matengenezoni",
    AssetStatus.LOST: "Imepotea",
    AssetStatus.PENDING_DISPOSAL: "Inasubiri kuondolewa",
    AssetStatus.DISPOSED: "Imeondolewa",
}
CONDITION_SW = {
    "NEW": "Mpya",
    "GOOD": "Nzuri",
    "FAIR": "Wastani",
    "POOR": "Mbaya",
    "DAMAGED": "Imeharibika",
}
EXPIRY_SW = {
    "WARRANTY": "Dhamana",
    "INSURANCE": "Bima",
    "LICENSE": "Leseni",
    "REGISTRATION": "Usajili",
    "CERTIFICATE": "Cheti",
    "OTHER": "Nyingine",
}
DISPOSAL_SW = {
    "SALE": "Kuuza",
    "DONATION": "Kutoa msaada",
    "SCRAP": "Chakavu",
    "WRITE_OFF": "Kufuta kwenye vitabu",
    "THEFT_LOSS": "Wizi au kupotea",
    "TRADE_IN": "Kubadilishana",
}
# Leaving active membership, counted in the statistics by the status-history date.
LEAVING = (
    MembershipStatus.TRANSFERRED_OUT,
    MembershipStatus.DECEASED,
    MembershipStatus.REMOVED,
    MembershipStatus.INACTIVE,
)
LEAVING_SW = {
    MembershipStatus.TRANSFERRED_OUT: "Wamehamia makanisa mengine",
    MembershipStatus.DECEASED: "Wamefariki",
    MembershipStatus.REMOVED: "Wameondolewa",
    MembershipStatus.INACTIVE: "Wameacha kuhudhuria",
}


def col(label: str, kind: ColumnKind = "text") -> ReportColumn:
    return ReportColumn(label=label, kind=kind)


NO = col("Na.", "number")


def period_text(date_from: date, date_to: date) -> str:
    return f"{day_month_year(date_from)} hadi {day_month_year(date_to)}"


async def _church_name(session: AsyncSession) -> str:
    profile = await session.get(ChurchProfile, 1)
    if profile is None:
        raise RuntimeError("church_profile row 1 is missing (seeded by migration 0004)")
    return profile.name


async def _holder(session: AsyncSession, code: str) -> str | None:
    names = await leadership.current_office_holders(session, code)
    return ", ".join(names) if names else None


async def _report(
    session: AsyncSession,
    today: date,
    *,
    report: str,
    title: str,
    period: str | None,
    tables: list[ReportTable],
    notes: list[str] | None = None,
    signers: list[tuple[str, str | None]],
) -> ListReport:
    return ListReport(
        report=report,
        title=title,
        church_name=await _church_name(session),
        period=period,
        notes=notes or [],
        tables=tables,
        signers=[
            Signer(role=role, name=await _holder(session, code) if code else None)
            for role, code in signers
        ],
        generated_on=today,
    )


CLERK_AND_PASTOR = [("Karani", "CLERK"), ("Mchungaji", None)]


# --- Leadership list (BR-RPT-10) ------------------------------------------------------


async def leadership_list(
    session: AsyncSession, principal: Principal, term: LeadershipTerm, today: date
) -> ListReport:
    """Who leads in a term: the church officers, then each department. A closed term shows
    who served to its end; those who stepped down or were replaced are listed apart."""
    appointments = await leadership.appointment_outs(
        session, principal, leadership.HistoryFilter(term_id=term.id)
    )
    serving = (AppointmentStatus.ACTIVE, AppointmentStatus.ENDED)
    groups: dict[str, list[list[Cell]]] = {}
    changes: list[list[Cell]] = []
    for a in appointments:
        if a.status in serving:
            group = a.department_name_sw or "MAAFISA WA KANISA"
            groups.setdefault(group, []).append([a.title_sw, a.member_name, a.start_date])
        else:
            group = a.department_name_sw or "Kanisa"
            reason = APPOINTMENT_SW[a.status] + (f": {a.end_reason}" if a.end_reason else "")
            changes.append(
                [f"{a.title_sw} ({group})", a.member_name, a.start_date, a.end_date, reason]
            )
    columns = [NO, col("Nafasi"), col("Jina"), col("Kuanzia", "date")]
    tables = [
        ReportTable(
            title=name, columns=columns, rows=[[i, *r] for i, r in enumerate(rows, start=1)]
        )
        for name, rows in groups.items()
    ]
    if changes:
        tables.append(
            ReportTable(
                title="MABADILIKO NDANI YA MUHULA",
                columns=[
                    NO,
                    col("Nafasi"),
                    col("Jina"),
                    col("Kuanzia", "date"),
                    col("Hadi", "date"),
                    col("Sababu"),
                ],
                rows=[[i, *r] for i, r in enumerate(changes, start=1)],
            )
        )
    notes = [f"Muhula wa {term.term_year}: {TERM_SW[term.status]}"]
    if term.board_minute_ref:
        notes.append(f"Kumbukumbu ya bodi: {term.board_minute_ref}")
    if not appointments:
        notes.append("Hakuna kiongozi aliyeteuliwa katika muhula huu.")
    return await _report(
        session,
        today,
        report=f"leadership-{term.term_year}",
        title=f"ORODHA YA VIONGOZI WA KANISA {term.term_year}",
        period=period_text(term.start_date, term.end_date),
        tables=tables,
        notes=notes,
        signers=CLERK_AND_PASTOR,
    )


# --- Membership (BR-RPT-09) ------------------------------------------------------------


async def membership(
    session: AsyncSession,
    kind: MembershipType,
    date_from: date,
    date_to: date,
    status: MembershipStatus,
    today: date,
) -> ListReport:
    if kind == "register":
        return await _register(session, status, today)
    if kind == "stats":
        return await _stats(session, date_from, date_to, today)
    if kind == "transfers":
        return await _transfers(session, date_from, date_to, today)
    if kind == "baptisms":
        return await _baptisms(session, date_from, date_to, today)
    return await _deaths(session, date_from, date_to, today)


async def _register(session: AsyncSession, status: MembershipStatus, today: date) -> ListReport:
    members = (
        await session.execute(
            select(Member)
            .where(Member.deleted_at.is_(None), Member.membership_status == status)
            .order_by(Member.last_name, Member.first_name, Member.member_no)
        )
    ).scalars()
    rows: list[list[Cell]] = []
    genders: Counter[Gender] = Counter()
    for i, m in enumerate(members, start=1):
        genders[m.gender] += 1
        rows.append(
            [
                i,
                m.member_no,
                full_name(m),
                GENDER_SW[m.gender],
                age_on(m.date_of_birth, today),
                m.phone,
                JOIN_SW[m.join_method] if m.join_method else None,
                m.join_date,
                m.baptism_date,
            ]
        )
    return await _report(
        session,
        today,
        report=f"membership-register-{status.value.lower()}",
        title="DAFTARI LA WASHIRIKI",
        period=None,
        notes=[
            f"Hali: {STATUS_SW[status]} · hadi {day_month_year(today)}",
            f"Jumla: {len(rows)} (wanaume {genders[Gender.M]}, wanawake {genders[Gender.F]})",
        ],
        tables=[
            ReportTable(
                columns=[
                    NO,
                    col("Namba"),
                    col("Jina"),
                    col("Jinsia"),
                    col("Umri", "number"),
                    col("Simu"),
                    col("Alivyojiunga"),
                    col("Tarehe ya kujiunga", "date"),
                    col("Tarehe ya ubatizo", "date"),
                ],
                rows=rows,
            )
        ],
        signers=CLERK_AND_PASTOR,
    )


async def _stats(session: AsyncSession, date_from: date, date_to: date, today: date) -> ListReport:
    members = list(
        (await session.execute(select(Member).where(Member.deleted_at.is_(None)))).scalars()
    )
    by_status = Counter(m.membership_status for m in members)
    status_rows: list[list[Cell]] = [[STATUS_SW[s], by_status[s]] for s in MembershipStatus]

    # Active members by age band (age at the end of the period) and gender.
    on = min(date_to, today)
    bands: Counter[tuple[str, Gender]] = Counter()
    for m in members:
        if m.membership_status == MembershipStatus.ACTIVE:
            bands[(age_band(m.date_of_birth, on), m.gender)] += 1
    band_rows: list[list[Cell]] = []
    for band in (*AGE_BANDS, "UNKNOWN"):
        men, women = bands[(band, Gender.M)], bands[(band, Gender.F)]
        band_rows.append([BAND_SW[band], men, women, men + women])
    total_men = sum(n for (_, g), n in bands.items() if g == Gender.M)
    total_women = sum(n for (_, g), n in bands.items() if g == Gender.F)

    # Joined in the period, by how; left active membership in the period, by why.
    joined = Counter(
        m.join_method
        for m in members
        if m.join_method and m.join_date and date_from <= m.join_date <= date_to
    )
    left = Counter(
        (
            await session.execute(
                select(MemberStatusHistory.to_status).where(
                    MemberStatusHistory.from_status == MembershipStatus.ACTIVE.value,
                    MemberStatusHistory.to_status.in_([s.value for s in LEAVING]),
                    MemberStatusHistory.effective_date.between(date_from, date_to),
                )
            )
        ).scalars()
    )
    joined_total = sum(joined.values())
    left_total = sum(left.values())
    change_rows: list[list[Cell]] = []
    for j in JoinMethod:
        change_rows.append([f"Wameingia kwa {JOIN_SW[j].lower()}", joined[j]])
    change_rows.append(["Jumla walioingia", joined_total])
    for s in LEAVING:
        change_rows.append([LEAVING_SW[s], left[s.value]])
    change_rows.append(["Jumla walioondoka", left_total])
    change_rows.append(["Badiliko (walioingia - walioondoka)", joined_total - left_total])
    return await _report(
        session,
        today,
        report=f"membership-stats-{date_from.isoformat()}-{date_to.isoformat()}",
        title="TAKWIMU ZA WASHIRIKI",
        period=period_text(date_from, date_to),
        notes=[f"Idadi za sasa hadi {day_month_year(today)}; umri hadi {day_month_year(on)}."],
        tables=[
            ReportTable(
                title="WASHIRIKI KWA HALI",
                columns=[col("Hali"), col("Idadi", "number")],
                rows=status_rows,
                total=["JUMLA", len(members)],
            ),
            ReportTable(
                title="WASHIRIKI HAI KWA UMRI NA JINSIA",
                columns=[
                    col("Umri"),
                    col("Wanaume", "number"),
                    col("Wanawake", "number"),
                    col("Jumla", "number"),
                ],
                rows=band_rows,
                total=["JUMLA", total_men, total_women, total_men + total_women],
            ),
            ReportTable(
                title="MABADILIKO KATIKA KIPINDI",
                columns=[col("Maelezo"), col("Idadi", "number")],
                rows=change_rows,
            ),
        ],
        signers=CLERK_AND_PASTOR,
    )


async def _transfers(
    session: AsyncSession, date_from: date, date_to: date, today: date
) -> ListReport:
    """Transfers completed in the period, out then in (BR-TRF)."""
    found = (
        await session.execute(
            select(MembershipTransfer, Member, Church)
            .join(Member, Member.id == MembershipTransfer.member_id)
            .join(Church, Church.id == MembershipTransfer.other_church_id)
            .where(
                MembershipTransfer.status == TransferStatus.COMPLETED,
                MembershipTransfer.completed_date.between(date_from, date_to),
            )
            .order_by(MembershipTransfer.completed_date, MembershipTransfer.id)
        )
    ).all()
    tables = []
    for direction, title, church in (
        (Direction.OUT, "WALIOHAMIA MAKANISA MENGINE", "Kanisa analokwenda"),
        (Direction.IN, "WALIOHAMIA KWETU", "Kanisa alilotoka"),
    ):
        rows: list[list[Cell]] = [
            [
                m.member_no,
                full_name(m),
                c.name + (f" ({c.district_name})" if c.district_name else ""),
                t.request_date,
                t.board_minute_ref,
                t.letter_no,
                t.completed_date,
            ]
            for t, m, c in found
            if t.direction == direction
        ]
        tables.append(
            ReportTable(
                title=title,
                columns=[
                    NO,
                    col("Namba"),
                    col("Jina"),
                    col(church),
                    col("Ombi", "date"),
                    col("Kumb. ya bodi"),
                    col("Barua Na."),
                    col("Imekamilika", "date"),
                ],
                rows=[[i, *r] for i, r in enumerate(rows, start=1)],
                total=["JUMLA", len(rows), None, None, None, None, None, None],
            )
        )
    return await _report(
        session,
        today,
        report=f"membership-transfers-{date_from.isoformat()}-{date_to.isoformat()}",
        title="TAARIFA YA UHAMISHO WA WASHIRIKI",
        period=period_text(date_from, date_to),
        notes=["Uhamisho uliokamilika katika kipindi."],
        tables=tables,
        signers=CLERK_AND_PASTOR,
    )


async def _baptisms(
    session: AsyncSession, date_from: date, date_to: date, today: date
) -> ListReport:
    """The people baptized in the period, by date (BR-BAP-05)."""
    found = (
        await session.execute(
            select(BaptismRecord, BaptismEvent, Member)
            .join(BaptismEvent, BaptismEvent.id == BaptismRecord.baptism_event_id)
            .join(Member, Member.id == BaptismRecord.member_id)
            .where(BaptismEvent.event_date.between(date_from, date_to))
            .order_by(BaptismEvent.event_date, BaptismRecord.certificate_no)
        )
    ).all()
    genders = Counter(m.gender for _, _, m in found)
    events = len({e.id for _, e, _ in found})
    rows: list[list[Cell]] = [
        [
            i,
            e.event_date,
            m.member_no,
            full_name(m),
            GENDER_SW[m.gender],
            age_on(m.date_of_birth, e.event_date),
            e.location,
            e.officiating_pastor,
            r.certificate_no,
        ]
        for i, (r, e, m) in enumerate(found, start=1)
    ]
    return await _report(
        session,
        today,
        report=f"membership-baptisms-{date_from.isoformat()}-{date_to.isoformat()}",
        title="TAARIFA YA UBATIZO",
        period=period_text(date_from, date_to),
        notes=[
            f"Waliobatizwa: {len(rows)} (wanaume {genders[Gender.M]}, wanawake"
            f" {genders[Gender.F]}) katika ubatizo {events}."
        ],
        tables=[
            ReportTable(
                columns=[
                    NO,
                    col("Tarehe", "date"),
                    col("Namba"),
                    col("Jina"),
                    col("Jinsia"),
                    col("Umri", "number"),
                    col("Mahali"),
                    col("Mchungaji"),
                    col("Cheti Na."),
                ],
                rows=rows,
            )
        ],
        signers=CLERK_AND_PASTOR,
    )


async def _deaths(session: AsyncSession, date_from: date, date_to: date, today: date) -> ListReport:
    """Members recorded as deceased with a date in the period."""
    found = (
        await session.execute(
            select(MemberStatusHistory, Member)
            .join(Member, Member.id == MemberStatusHistory.member_id)
            .where(
                MemberStatusHistory.to_status == MembershipStatus.DECEASED.value,
                MemberStatusHistory.effective_date.between(date_from, date_to),
            )
            .order_by(MemberStatusHistory.effective_date, MemberStatusHistory.id)
        )
    ).all()
    rows: list[list[Cell]] = [
        [
            i,
            h.effective_date,
            m.member_no,
            full_name(m),
            GENDER_SW[m.gender],
            age_on(m.date_of_birth, h.effective_date),
            h.reason,
        ]
        for i, (h, m) in enumerate(found, start=1)
    ]
    return await _report(
        session,
        today,
        report=f"membership-deaths-{date_from.isoformat()}-{date_to.isoformat()}",
        title="TAARIFA YA WASHIRIKI WALIOFARIKI",
        period=period_text(date_from, date_to),
        notes=[f"Jumla: {len(rows)}"],
        tables=[
            ReportTable(
                columns=[
                    NO,
                    col("Tarehe", "date"),
                    col("Namba"),
                    col("Jina"),
                    col("Jinsia"),
                    col("Umri", "number"),
                    col("Maelezo"),
                ],
                rows=rows,
            )
        ],
        signers=CLERK_AND_PASTOR,
    )


# --- Assets (BR-RPT-11, BR-AST-07) -----------------------------------------------------

TREASURER_AND_PASTOR = [("Mhazini", "TREASURER"), ("Mchungaji", None)]


async def asset_report(
    session: AsyncSession,
    principal: Principal,
    kind: AssetReportType,
    where: assets.AssetFilter,
    date_from: date,
    date_to: date,
    today: date,
) -> ListReport:
    if kind == "disposed":
        return await _disposed(session, principal, date_from, date_to, today)
    alert = await assets.alert_days(session)
    if kind == "expiring":
        listed = await assets.register(
            session,
            principal,
            assets.AssetFilter(
                category_id=where.category_id,
                department_id=where.department_id,
                expiring_within_days=alert,
            ),
            today,
        )
        items = sorted(listed.items, key=lambda i: (i.expiry_date or today, i.asset_tag))
        rows: list[list[Cell]] = []
        for n, i in enumerate(items, start=1):
            days = i.expires_in_days or 0
            rows.append(
                [
                    n,
                    i.asset_tag,
                    i.name,
                    i.department.name_sw if i.department else None,
                    i.custodian.name if i.custodian else None,
                    EXPIRY_SW.get(i.expiry_type or ""),
                    i.expiry_date,
                    days,
                    "Imekwisha" if days < 0 else "Inaisha",
                ]
            )
        expired = sum(1 for i in items if (i.expires_in_days or 0) < 0)
        return await _report(
            session,
            today,
            report=f"assets-expiring-{today.isoformat()}",
            title="MALI ZINAZOKARIBIA KUISHA MUDA NA ZILIZOKWISHA",
            period=None,
            notes=[
                f"Hadi {day_month_year(today)}; siku za tahadhari: {alert}.",
                f"Zimekwisha: {expired}; zinaisha ndani ya siku {alert}: {len(items) - expired}.",
            ],
            tables=[
                ReportTable(
                    columns=[
                        NO,
                        col("Namba ya mali"),
                        col("Jina"),
                        col("Idara"),
                        col("Mtunzaji"),
                        col("Kinachoisha"),
                        col("Tarehe", "date"),
                        col("Siku zilizobaki", "number"),
                        col("Hali"),
                    ],
                    rows=rows,
                )
            ],
            signers=TREASURER_AND_PASTOR,
        )

    listed = await assets.register(session, principal, where, today)
    rows = [
        [
            n,
            i.asset_tag,
            i.name,
            i.category.name,
            i.department.name_sw if i.department else None,
            i.location,
            i.quantity,
            i.custodian.name if i.custodian else None,
            CONDITION_SW.get(i.condition.value),
            ASSET_STATUS_SW[i.status],
            i.cost,
        ]
        for n, i in enumerate(listed.items, start=1)
    ]
    by_category: dict[str, tuple[int, Decimal]] = {}
    by_department: dict[str, tuple[int, Decimal]] = {}
    for i in listed.items:
        cost = i.cost or Decimal(0)
        for bucket, key in (
            (by_category, i.category.name),
            (by_department, i.department.name_sw if i.department else "Kanisa (bila idara)"),
        ):
            count, value = bucket.get(key, (0, Decimal(0)))
            bucket[key] = (count + 1, value + cost)
    summary_columns = [col("Idadi ya mali", "number"), col("Thamani (TZS)", "money")]
    notes = [f"Hadi {day_month_year(today)}."]
    filters = await _asset_filters(session, where)
    if filters:
        notes.append("Imechujwa: " + "; ".join(filters))
    return await _report(
        session,
        today,
        report=f"assets-register-{today.isoformat()}",
        title="DAFTARI LA MALI ZA KANISA",
        period=None,
        notes=notes,
        tables=[
            ReportTable(
                columns=[
                    NO,
                    col("Namba ya mali"),
                    col("Jina"),
                    col("Kundi"),
                    col("Idara"),
                    col("Mahali"),
                    col("Idadi", "number"),
                    col("Mtunzaji"),
                    col("Hali yake"),
                    col("Hali"),
                    col("Thamani (TZS)", "money"),
                ],
                rows=rows,
                total=[
                    "JUMLA",
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    listed.total_cost,
                ],
            ),
            ReportTable(
                title="MUHTASARI KWA KUNDI",
                columns=[col("Kundi"), *summary_columns],
                rows=[[k, n, v] for k, (n, v) in sorted(by_category.items())],
                total=["JUMLA", len(listed.items), listed.total_cost],
            ),
            ReportTable(
                title="MUHTASARI KWA IDARA",
                columns=[col("Idara"), *summary_columns],
                rows=[[k, n, v] for k, (n, v) in sorted(by_department.items())],
                total=["JUMLA", len(listed.items), listed.total_cost],
            ),
        ],
        signers=TREASURER_AND_PASTOR,
    )


async def _asset_filters(session: AsyncSession, where: assets.AssetFilter) -> list[str]:
    out: list[str] = []
    if where.category_id is not None:
        category = await session.get(AssetCategory, where.category_id)
        out.append(f"kundi {category.name if category else where.category_id}")
    if where.department_id is not None:
        department = await session.get(Department, where.department_id)
        out.append(f"idara {department.name_sw if department else where.department_id}")
    if where.statuses:
        out.append("hali " + ", ".join(ASSET_STATUS_SW[s] for s in where.statuses))
    return out


async def _disposed(
    session: AsyncSession, principal: Principal, date_from: date, date_to: date, today: date
) -> ListReport:
    found = await assets.disposals(
        session,
        principal,
        assets.DisposalFilter(
            statuses=[DisposalStatus.COMPLETED], date_from=date_from, date_to=date_to
        ),
    )
    found.sort(key=lambda d: (d.disposal_date or today, d.asset_tag))
    rows: list[list[Cell]] = [
        [
            n,
            d.asset_tag,
            d.asset_name,
            DISPOSAL_SW[d.method.value],
            d.disposal_date,
            d.board_minute_ref,
            d.decided_by_name,
            d.buyer_recipient,
            d.actual_proceeds,
        ]
        for n, d in enumerate(found, start=1)
    ]
    proceeds = sum((d.actual_proceeds or Decimal(0) for d in found), Decimal(0))
    return await _report(
        session,
        today,
        report=f"assets-disposed-{date_from.isoformat()}-{date_to.isoformat()}",
        title="MALI ZILIZOONDOLEWA",
        period=period_text(date_from, date_to),
        notes=[f"Jumla: {len(rows)}"],
        tables=[
            ReportTable(
                columns=[
                    NO,
                    col("Namba ya mali"),
                    col("Jina"),
                    col("Njia"),
                    col("Tarehe", "date"),
                    col("Kumb. ya bodi"),
                    col("Ameidhinisha"),
                    col("Mnunuzi / mpokeaji"),
                    col("Mapato (TZS)", "money"),
                ],
                rows=rows,
                total=["JUMLA", None, None, None, None, None, None, None, proceeds],
            )
        ],
        signers=TREASURER_AND_PASTOR,
    )
