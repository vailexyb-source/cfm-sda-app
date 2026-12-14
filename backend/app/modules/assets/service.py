"""Assets (BR-AST-01..08, BRL-10, BRL-11).

Who sees what (Security §4): readers of the whole register see every asset; a
department-scoped reader sees their departments' assets; a custodian sees the assets in
their care (their user account is linked to the member who keeps them). The treasurer
and administrator (assets.manage) register and edit; a custodian
(assets.update_custody) updates condition and location of what they keep. Every change
of condition, location, custodian, status or expiry is kept as an event (BR-AST-04).

Disposal (BR-AST-05): the manager asks (asset PENDING_DISPOSAL); the Pastor or Head
Elder approves with the board minute, or rejects with a comment (asset back to its
status before); the manager completes it (asset DISPOSED: never edited again, BRL-10) or
withdraws it before then.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, false, or_, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.clock import church_zone
from app.core.errors import business_rule, conflict, forbidden, not_found
from app.core.numbers import next_number
from app.modules.assets.models import (
    OPEN_DISPOSAL,
    Asset,
    AssetCategory,
    AssetDisposal,
    AssetEvent,
    AssetStatus,
    DisposalMethod,
    DisposalStatus,
    EventType,
)
from app.modules.assets.schemas import (
    AssetAction,
    AssetCreate,
    AssetEventOut,
    AssetList,
    AssetListItem,
    AssetOut,
    AssetUpdate,
    CategoryCreate,
    CategoryUpdate,
    DepartmentRef,
    DisposalAction,
    DisposalClosing,
    DisposalCompletion,
    DisposalCreate,
    DisposalDecision,
    DisposalOut,
    Ref,
)
from app.modules.church.models import ChurchProfile
from app.modules.departments.models import Department
from app.modules.members.models import Member, MembershipStatus
from app.modules.members.repository import full_name
from app.modules.users.models import User
from app.modules.users.repository import Principal

READ = "assets.read"
MANAGE = "assets.manage"
CUSTODY = "assets.update_custody"
APPROVE = "assets.dispose_approve"
CUSTODIAN_ROLE = "ASSET_CUSTODIAN"
HAND_STATUSES = (AssetStatus.ACTIVE, AssetStatus.UNDER_REPAIR, AssetStatus.LOST)
# Who can be given an asset to keep: someone in the church now.
MAY_KEEP = (MembershipStatus.ACTIVE, MembershipStatus.NON_MEMBER)
CUSTODY_FIELDS = frozenset({"condition", "location", "note"})


# --- Who sees what ---------------------------------------------------------------------


@dataclass(frozen=True)
class Scope:
    everything: bool = False
    departments: frozenset[int] = frozenset()
    custodian_member_id: int | None = None

    def where(self) -> ColumnElement[bool]:
        if self.everything:
            return true()
        parts: list[ColumnElement[bool]] = []
        if self.departments:
            parts.append(Asset.department_id.in_(self.departments))
        if self.custodian_member_id is not None:
            parts.append(Asset.custodian_member_id == self.custodian_member_id)
        return or_(*parts) if parts else false()

    def sees(self, asset: Asset) -> bool:
        return (
            self.everything
            or (asset.department_id is not None and asset.department_id in self.departments)
            or (
                self.custodian_member_id is not None
                and asset.custodian_member_id == self.custodian_member_id
            )
        )


def read_scope(principal: Principal) -> Scope:
    grants = principal.granted_by.get(READ, set())
    if not grants:
        raise forbidden()
    everything = False
    departments: set[int] = set()
    custodian: int | None = None
    for grant in grants:
        if grant.role_code == CUSTODIAN_ROLE:
            custodian = principal.user.member_id
        elif grant.department_id is None:
            everything = True
        else:
            departments.add(grant.department_id)
    return Scope(everything, frozenset(departments), custodian)


def keeps(principal: Principal, asset: Asset) -> bool:
    """The user looks after this asset and may update its condition and location."""
    member_id = principal.user.member_id
    return (
        principal.has(CUSTODY) and member_id is not None and asset.custodian_member_id == member_id
    )


# --- Categories ------------------------------------------------------------------------


async def create_category(session: AsyncSession, data: CategoryCreate) -> AssetCategory:
    category = AssetCategory(code=data.code, name=data.name)
    session.add(category)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("ASSET_CATEGORY_CODE_TAKEN", "Another category has this code") from exc
    await session.refresh(category)
    return category


async def update_category(
    session: AsyncSession, category_id: int, data: CategoryUpdate
) -> AssetCategory:
    category = await session.get(AssetCategory, category_id)
    if category is None:
        raise not_found("ASSET_CATEGORY_NOT_FOUND", "Asset category not found")
    if data.name is not None:
        category.name = data.name
    if data.is_active is not None:
        category.is_active = data.is_active
    return category


# --- Assets ----------------------------------------------------------------------------


def snapshot(a: Asset) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for column in Asset.__table__.columns:
        if column.key in {"id", "created_at", "updated_at", "created_by", "updated_by"}:
            continue
        value = getattr(a, column.key)
        if isinstance(value, date):
            value = value.isoformat()
        elif isinstance(value, Decimal):
            value = str(value)
        elif hasattr(value, "value"):
            value = value.value
        data[column.key] = value
    return data


async def require_asset(session: AsyncSession, asset_id: int, *, lock: bool = False) -> Asset:
    query = select(Asset).where(Asset.id == asset_id)
    if lock:
        query = query.with_for_update()
    asset = (await session.execute(query)).scalar_one_or_none()
    if asset is None:
        raise not_found("ASSET_NOT_FOUND", "Asset not found")
    return asset


async def _custodian(session: AsyncSession, member_id: int | None) -> Member | None:
    if member_id is None:
        return None
    member = await session.get(Member, member_id)
    if member is None or member.deleted_at is not None:
        raise business_rule("MEMBER_NOT_FOUND", "The custodian is not on the register")
    if member.membership_status not in MAY_KEEP:
        raise business_rule("CUSTODIAN_NOT_IN_CHURCH", "The custodian is no longer here")
    return member


async def _check(session: AsyncSession, asset: Asset, today: date) -> None:
    if asset.acquisition_date is not None and asset.acquisition_date > today:
        raise business_rule("ACQUISITION_DATE_IN_FUTURE", "The acquisition date is ahead")
    if (asset.expiry_date is None) != (asset.expiry_type is None):
        raise business_rule(
            "EXPIRY_TYPE_REQUIRED", "Give the expiry date and what expires together"
        )
    if asset.department_id is not None and (
        await session.get(Department, asset.department_id) is None
    ):
        raise business_rule("DEPARTMENT_NOT_FOUND", "Department not found")


async def create_asset(
    session: AsyncSession, data: AssetCreate, actor_id: int, today: date
) -> Asset:
    """BR-AST-01: the tag is <church prefix>-<category code>-NNNN."""
    category = await session.get(AssetCategory, data.category_id)
    if category is None or not category.is_active:
        raise business_rule("ASSET_CATEGORY_NOT_FOUND", "Choose an asset category in use")
    await _custodian(session, data.custodian_member_id)
    asset = Asset(**data.model_dump(), created_by=actor_id, updated_by=actor_id)
    await _check(session, asset, today)
    profile = await session.get(ChurchProfile, 1)
    prefix = profile.member_no_prefix if profile else "MKG"
    asset.asset_tag = await next_number(
        session, f"ASSET_{category.code}", 0, f"{prefix}-{category.code}-"
    )
    session.add(asset)
    await session.flush()
    session.add(
        AssetEvent(
            asset_id=asset.id,
            event_type=EventType.CREATED,
            new_value=asset.asset_tag,
            event_date=today,
            created_by=actor_id,
        )
    )
    await session.refresh(asset)
    return asset


def _shown(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    return str(getattr(value, "value", value))


async def update_asset(
    session: AsyncSession,
    principal: Principal,
    asset: Asset,
    data: AssetUpdate,
    today: date,
) -> None:
    """BR-AST-04. The note goes with the history entries; alone it is a NOTE entry."""
    if asset.status == AssetStatus.DISPOSED:
        raise conflict("ASSET_DISPOSED", "A disposed asset is not changed any more")
    changes = data.model_dump(exclude_unset=True)
    may_change_all = principal.has(MANAGE)
    if not may_change_all and not (keeps(principal, asset) and set(changes) <= CUSTODY_FIELDS):
        raise forbidden()
    note = changes.pop("note", None)
    if changes.get("status") is not None and asset.status == AssetStatus.PENDING_DISPOSAL:
        raise conflict("ASSET_PENDING_DISPOSAL", "Decide or withdraw the disposal first")
    for required in ("name", "quantity", "acquisition_method", "condition", "status"):
        if changes.get(required, 0) is None:
            changes.pop(required)
    if "custodian_member_id" in changes and changes["custodian_member_id"] != (
        asset.custodian_member_id
    ):
        await _custodian(session, changes["custodian_member_id"])
    before = {k: getattr(asset, k) for k in changes}
    old_custodian = asset.custodian_member_id
    old_expiry = (asset.expiry_date, asset.expiry_type)
    for key, value in changes.items():
        setattr(asset, key, value)
    await _check(session, asset, today)
    asset.updated_by = principal.user_id

    events: list[tuple[EventType, str | None, str | None]] = []
    for key, kind in (
        ("condition", EventType.CONDITION),
        ("location", EventType.LOCATION),
        ("status", EventType.STATUS),
    ):
        if key in changes and before[key] != changes[key]:
            events.append((kind, _shown(before[key]), _shown(changes[key])))
    if asset.custodian_member_id != old_custodian:
        names = await _names(session, [old_custodian, asset.custodian_member_id])
        events.append(
            (
                EventType.CUSTODIAN,
                names.get(old_custodian) if old_custodian else None,
                names.get(asset.custodian_member_id) if asset.custodian_member_id else None,
            )
        )
    new_expiry = (asset.expiry_date, asset.expiry_type)
    if new_expiry != old_expiry:
        events.append(
            (
                EventType.EXPIRY_RENEWED,
                " ".join(filter(None, map(_shown, old_expiry))) or None,
                " ".join(filter(None, map(_shown, new_expiry))) or None,
            )
        )
    if not events and note:
        events.append((EventType.NOTE, None, None))
    for kind, old, new in events:
        session.add(
            AssetEvent(
                asset_id=asset.id,
                event_type=kind,
                old_value=old,
                new_value=new,
                note=note,
                event_date=today,
                created_by=principal.user_id,
            )
        )


async def _names(session: AsyncSession, member_ids: Sequence[int | None]) -> dict[int, str]:
    ids = [i for i in member_ids if i is not None]
    if not ids:
        return {}
    rows = await session.execute(select(Member).where(Member.id.in_(ids)))
    return {m.id: full_name(m) for m in rows.scalars()}


# --- Disposals -------------------------------------------------------------------------


async def require_disposal(session: AsyncSession, disposal_id: int) -> tuple[AssetDisposal, Asset]:
    disposal = await session.get(AssetDisposal, disposal_id)
    if disposal is None:
        raise not_found("DISPOSAL_NOT_FOUND", "Disposal not found")
    asset = await require_asset(session, disposal.asset_id, lock=True)
    await session.refresh(disposal, with_for_update=True)
    return disposal, asset


def _require(disposal: AssetDisposal, *statuses: DisposalStatus) -> None:
    if disposal.status not in statuses:
        raise conflict("DISPOSAL_WRONG_STATUS", "The disposal is not at the step for this")


def _status_event(
    session: AsyncSession,
    asset: Asset,
    new: AssetStatus,
    day: date,
    actor_id: int,
    note: str | None,
) -> None:
    session.add(
        AssetEvent(
            asset_id=asset.id,
            event_type=EventType.STATUS,
            old_value=asset.status.value,
            new_value=new.value,
            note=note,
            event_date=day,
            created_by=actor_id,
        )
    )
    asset.status = new
    asset.updated_by = actor_id


async def request_disposal(
    session: AsyncSession, asset: Asset, data: DisposalCreate, actor_id: int, today: date
) -> AssetDisposal:
    if asset.status == AssetStatus.DISPOSED:
        raise conflict("ASSET_DISPOSED", "This asset is already disposed of")
    if asset.status == AssetStatus.PENDING_DISPOSAL:
        raise conflict("ASSET_DISPOSAL_OPEN", "A disposal of this asset is in progress")
    disposal = AssetDisposal(
        asset_id=asset.id,
        **data.model_dump(),
        asset_status_before=asset.status,
        requested_by=actor_id,
    )
    session.add(disposal)
    try:
        await session.flush()
    except IntegrityError as exc:  # a parallel request opened one first
        await session.rollback()
        raise conflict("ASSET_DISPOSAL_OPEN", "A disposal of this asset is in progress") from exc
    _status_event(session, asset, AssetStatus.PENDING_DISPOSAL, today, actor_id, data.reason)
    await session.refresh(disposal)
    return disposal


def decide(
    session: AsyncSession,
    disposal: AssetDisposal,
    asset: Asset,
    approve: bool,
    data: DisposalDecision,
    actor_id: int,
    now: datetime,
    today: date,
) -> None:
    _require(disposal, DisposalStatus.REQUESTED)
    if disposal.requested_by == actor_id:
        raise business_rule("DISPOSAL_SELF_APPROVAL", "Someone else decides your request")
    if approve and not data.board_minute_ref:
        raise business_rule("DISPOSAL_MINUTE_REQUIRED", "Give the board minute")
    if not approve and not data.comment:
        raise business_rule("DISPOSAL_COMMENT_REQUIRED", "Say why it is rejected")
    disposal.status = DisposalStatus.APPROVED if approve else DisposalStatus.REJECTED
    disposal.decided_by = actor_id
    disposal.decided_at = now
    disposal.decision_comment = data.comment
    disposal.board_minute_ref = data.board_minute_ref
    if not approve:
        _status_event(session, asset, disposal.asset_status_before, today, actor_id, data.comment)


def complete(
    session: AsyncSession,
    disposal: AssetDisposal,
    asset: Asset,
    data: DisposalCompletion,
    actor_id: int,
    now: datetime,
    today: date,
) -> None:
    _require(disposal, DisposalStatus.APPROVED)
    if data.disposal_date > today:
        raise business_rule("DISPOSAL_DATE_IN_FUTURE", "The disposal date is ahead")
    approved_on = (
        disposal.decided_at.replace(tzinfo=UTC).astimezone(church_zone()).date()
        if disposal.decided_at
        else None
    )
    if approved_on is not None and data.disposal_date < approved_on:
        raise business_rule("DISPOSAL_DATE_TOO_EARLY", "The disposal is before its approval")
    if disposal.method == DisposalMethod.SALE and data.actual_proceeds is None:
        raise business_rule("DISPOSAL_PROCEEDS_REQUIRED", "Give what the sale brought")
    disposal.disposal_date = data.disposal_date
    disposal.actual_proceeds = data.actual_proceeds
    disposal.buyer_recipient = data.buyer_recipient
    disposal.status = DisposalStatus.COMPLETED
    disposal.closed_by = actor_id
    disposal.closed_at = now
    _status_event(session, asset, AssetStatus.DISPOSED, data.disposal_date, actor_id, None)


def cancel(
    session: AsyncSession,
    disposal: AssetDisposal,
    asset: Asset,
    data: DisposalClosing,
    actor_id: int,
    now: datetime,
    today: date,
) -> None:
    _require(disposal, *OPEN_DISPOSAL)
    disposal.status = DisposalStatus.CANCELLED
    disposal.cancel_reason = data.reason
    disposal.closed_by = actor_id
    disposal.closed_at = now
    _status_event(session, asset, disposal.asset_status_before, today, actor_id, data.reason)


# --- Output ----------------------------------------------------------------------------


async def alert_days(session: AsyncSession) -> int:
    profile = await session.get(ChurchProfile, 1)
    return profile.expiry_alert_days if profile else 30


def asset_allowed(principal: Principal, a: Asset) -> list[AssetAction]:
    if a.status == AssetStatus.DISPOSED:
        return []
    out: list[AssetAction] = []
    if principal.has(MANAGE):
        out.append("edit")
        if a.status in HAND_STATUSES:
            out.append("dispose")
    elif keeps(principal, a):
        out.append("edit_custody")
    return out


def disposal_allowed(principal: Principal, d: AssetDisposal) -> list[DisposalAction]:
    out: list[DisposalAction] = []
    if (
        d.status == DisposalStatus.REQUESTED
        and principal.has(APPROVE)
        and d.requested_by != principal.user_id
    ):
        out += ["approve", "reject"]
    if principal.has(MANAGE):
        if d.status == DisposalStatus.APPROVED:
            out.append("complete")
        if d.status in OPEN_DISPOSAL:
            out.append("cancel")
    return out


@dataclass(frozen=True)
class AssetFilter:
    q: str | None = None
    category_id: int | None = None
    department_id: int | None = None
    statuses: Sequence[AssetStatus] = ()
    expiring_within_days: int | None = None
    asset_id: int | None = None


async def _items(
    session: AsyncSession, scope: Scope, where: AssetFilter, today: date
) -> list[tuple[Asset, AssetListItem]]:
    query = (
        select(Asset, AssetCategory, Department, Member)
        .join(AssetCategory, AssetCategory.id == Asset.category_id)
        .outerjoin(Department, Department.id == Asset.department_id)
        .outerjoin(Member, Member.id == Asset.custodian_member_id)
        .where(scope.where())
        .order_by(Asset.asset_tag)
        .limit(2000)
    )
    if where.asset_id is not None:
        query = query.where(Asset.id == where.asset_id)
    if where.q:
        like = f"%{where.q.strip()}%"
        query = query.where(
            or_(Asset.name.like(like), Asset.asset_tag.like(like), Asset.serial_no.like(like))
        )
    if where.category_id is not None:
        query = query.where(Asset.category_id == where.category_id)
    if where.department_id is not None:
        query = query.where(Asset.department_id == where.department_id)
    if where.statuses:
        query = query.where(Asset.status.in_(where.statuses))
    if where.expiring_within_days is not None:
        # BRL-11: no expiry date, no alert. Expired ones are included (flagged).
        limit = date.fromordinal(today.toordinal() + where.expiring_within_days)
        query = query.where(
            Asset.expiry_date.is_not(None),
            Asset.expiry_date <= limit,
            Asset.status != AssetStatus.DISPOSED,
        )
    out: list[tuple[Asset, AssetListItem]] = []
    for a, c, d, m in (await session.execute(query)).all():
        out.append(
            (
                a,
                AssetListItem(
                    id=a.id,
                    asset_tag=a.asset_tag,
                    name=a.name,
                    category=Ref(id=c.id, name=c.name),
                    department=(
                        DepartmentRef(id=d.id, name_sw=d.name_sw, name_en=d.name_en) if d else None
                    ),
                    location=a.location,
                    quantity=a.quantity,
                    cost=a.cost,
                    custodian=Ref(id=m.id, name=full_name(m)) if m else None,
                    condition=a.condition,
                    status=a.status,
                    expiry_date=a.expiry_date,
                    expiry_type=a.expiry_type,
                    expires_in_days=(a.expiry_date - today).days if a.expiry_date else None,
                ),
            )
        )
    return out


async def register(
    session: AsyncSession, principal: Principal, where: AssetFilter, today: date
) -> AssetList:
    items = [item for _, item in await _items(session, read_scope(principal), where, today)]
    return AssetList(
        items=items,
        total_cost=sum((i.cost or Decimal(0) for i in items), Decimal(0)),
        expiry_alert_days=await alert_days(session),
    )


@dataclass(frozen=True)
class DisposalFilter:
    asset_id: int | None = None
    statuses: Sequence[DisposalStatus] = ()
    date_from: date | None = None
    date_to: date | None = None
    disposal_id: int | None = None


async def disposals(
    session: AsyncSession, principal: Principal, where: DisposalFilter
) -> list[DisposalOut]:
    """Newest first (at most 500). Dates are the disposal dates (completed ones)."""
    requester = aliased(User)
    decider = aliased(User)
    query = (
        select(AssetDisposal, Asset, requester.full_name, decider.full_name)
        .join(Asset, Asset.id == AssetDisposal.asset_id)
        .outerjoin(requester, requester.id == AssetDisposal.requested_by)
        .outerjoin(decider, decider.id == AssetDisposal.decided_by)
        .where(read_scope(principal).where())
        .order_by(AssetDisposal.requested_at.desc(), AssetDisposal.id.desc())
        .limit(500)
    )
    if where.asset_id is not None:
        query = query.where(AssetDisposal.asset_id == where.asset_id)
    if where.disposal_id is not None:
        query = query.where(AssetDisposal.id == where.disposal_id)
    if where.statuses:
        query = query.where(AssetDisposal.status.in_(where.statuses))
    if where.date_from is not None:
        query = query.where(AssetDisposal.disposal_date >= where.date_from)
    if where.date_to is not None:
        query = query.where(AssetDisposal.disposal_date <= where.date_to)
    return [
        DisposalOut(
            id=d.id,
            asset_id=a.id,
            asset_tag=a.asset_tag,
            asset_name=a.name,
            method=d.method,
            reason=d.reason,
            expected_proceeds=d.expected_proceeds,
            status=d.status,
            requested_by_name=asked,
            requested_at=d.requested_at,
            decided_by_name=decided,
            decided_at=d.decided_at,
            decision_comment=d.decision_comment,
            board_minute_ref=d.board_minute_ref,
            disposal_date=d.disposal_date,
            actual_proceeds=d.actual_proceeds,
            buyer_recipient=d.buyer_recipient,
            cancel_reason=d.cancel_reason,
            closed_at=d.closed_at,
            allowed=disposal_allowed(principal, d),
        )
        for d, a, asked, decided in (await session.execute(query)).all()
    ]


async def one_disposal(
    session: AsyncSession, principal: Principal, disposal_id: int
) -> DisposalOut:
    found = await disposals(session, principal, DisposalFilter(disposal_id=disposal_id))
    if not found:
        raise not_found("DISPOSAL_NOT_FOUND", "Disposal not found")
    return found[0]


async def one(session: AsyncSession, principal: Principal, asset_id: int, today: date) -> AssetOut:
    found = await _items(session, read_scope(principal), AssetFilter(asset_id=asset_id), today)
    if not found:
        raise not_found("ASSET_NOT_FOUND", "Asset not found")
    asset, item = found[0]
    creator = await session.get(User, asset.created_by) if asset.created_by else None
    rows = await session.execute(
        select(AssetEvent, User.full_name)
        .outerjoin(User, User.id == AssetEvent.created_by)
        .where(AssetEvent.asset_id == asset.id)
        .order_by(AssetEvent.event_date.desc(), AssetEvent.id.desc())
    )
    return AssetOut(
        **item.model_dump(),
        description=asset.description,
        serial_no=asset.serial_no,
        acquisition_date=asset.acquisition_date,
        acquisition_method=asset.acquisition_method,
        supplier_or_donor=asset.supplier_or_donor,
        created_at=asset.created_at,
        created_by_name=creator.full_name if creator else None,
        events=[
            AssetEventOut(
                id=e.id,
                event_type=e.event_type,
                old_value=e.old_value,
                new_value=e.new_value,
                note=e.note,
                event_date=e.event_date,
                created_by_name=name,
                created_at=e.created_at,
            )
            for e, name in rows.all()
        ],
        disposals=await disposals(session, principal, DisposalFilter(asset_id=asset.id)),
        allowed=asset_allowed(principal, asset),
        expiry_alert_days=await alert_days(session),
    )
