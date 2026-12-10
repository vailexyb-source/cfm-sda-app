"""Membership transfers in and out (BR-TRF-01..07).

Out: an active member asks to move (REQUESTED); the board approves it and the letter gets
its number (BOARD_APPROVED); the clerk sends the letter (LETTER_SENT); the receiving
church confirms (COMPLETED) and only then does the member become Transferred Out
(BR-TRF-03). In: someone arrives with or awaiting their letter (REQUESTED, as a
non-member); when the board votes them in (COMPLETED) they become an active member who
joined by transfer (BR-TRF-05). A board may reject a request; the member may withdraw
it (cancel) before it completes. Each step's date is not in the future and not before
the step before it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.audit import RequestContext
from app.core.errors import business_rule, conflict, not_found
from app.core.numbers import next_number
from app.modules.church.models import Church
from app.modules.church.schemas import ChurchOut
from app.modules.members import service as members
from app.modules.members.models import JoinMethod, Member, MembershipStatus
from app.modules.members.repository import full_name
from app.modules.transfers.models import (
    OPEN_STATUSES,
    Direction,
    MembershipTransfer,
    TransferStatus,
)
from app.modules.transfers.schemas import (
    Closing,
    Completion,
    LetterSent,
    TransferAction,
    TransferApproval,
    TransferInCreate,
    TransferOut,
    TransferOutCreate,
)
from app.modules.users.models import User
from app.modules.users.repository import Principal

MANAGE = "transfers.manage"
# Who may arrive by transfer: someone not (or no longer) a member here.
MAY_TRANSFER_IN = (
    MembershipStatus.NON_MEMBER,
    MembershipStatus.INACTIVE,
    MembershipStatus.TRANSFERRED_OUT,
)
LETTER_STATUSES = (
    TransferStatus.BOARD_APPROVED,
    TransferStatus.LETTER_SENT,
    TransferStatus.COMPLETED,
)


# --- Checks ----------------------------------------------------------------------------


def _not_future(day: date, today: date, what: str) -> None:
    if day > today:
        raise business_rule(
            f"{what}_IN_FUTURE", f"The {what.lower().replace('_', ' ')} is in the future"
        )


def _not_before(day: date, earlier: date | None, what: str) -> None:
    if earlier is not None and day < earlier:
        raise business_rule(
            f"{what}_TOO_EARLY",
            f"The {what.lower().replace('_', ' ')} is before the step before it",
        )


def _require_status(transfer: MembershipTransfer, *statuses: TransferStatus) -> None:
    if transfer.status not in statuses:
        raise conflict("TRANSFER_WRONG_STATUS", "The transfer is not at the step for this")


async def _church(session: AsyncSession, church_id: int) -> Church:
    church = await session.get(Church, church_id)
    if church is None:
        raise business_rule("CHURCH_NOT_FOUND", "The other church does not exist")
    return church


async def require_transfer(
    session: AsyncSession, transfer_id: int, *, lock: bool = False
) -> MembershipTransfer:
    query = select(MembershipTransfer).where(MembershipTransfer.id == transfer_id)
    if lock:
        query = query.with_for_update()
    transfer = (await session.execute(query)).scalar_one_or_none()
    if transfer is None:
        raise not_found("TRANSFER_NOT_FOUND", "Transfer not found")
    return transfer


async def _no_open_transfer(session: AsyncSession, member_id: int) -> None:
    if await session.scalar(
        select(MembershipTransfer.id).where(
            MembershipTransfer.member_id == member_id,
            MembershipTransfer.status.in_(OPEN_STATUSES),
        )
    ):
        raise conflict("TRANSFER_OPEN", "The member already has a transfer in progress")


async def _flush_new(session: AsyncSession, transfer: MembershipTransfer) -> None:
    session.add(transfer)
    try:
        await session.flush()
    except IntegrityError as exc:  # a parallel request opened one first
        await session.rollback()
        raise conflict("TRANSFER_OPEN", "The member already has a transfer in progress") from exc
    await session.refresh(transfer)


# --- Steps -----------------------------------------------------------------------------


async def create_out(
    session: AsyncSession, data: TransferOutCreate, actor_id: int, today: date
) -> MembershipTransfer:
    member = await members.require_member(session, data.member_id)
    if member.membership_status != MembershipStatus.ACTIVE:
        raise business_rule("TRANSFER_MEMBER_NOT_ACTIVE", "Only an active member transfers out")
    await _church(session, data.other_church_id)
    _not_future(data.request_date, today, "REQUEST_DATE")
    await _no_open_transfer(session, member.id)
    transfer = MembershipTransfer(
        direction=Direction.OUT, **data.model_dump(), created_by=actor_id, updated_by=actor_id
    )
    await _flush_new(session, transfer)
    return transfer


async def create_in(
    session: AsyncSession,
    ctx: RequestContext,
    actor: Principal,
    data: TransferInCreate,
    today: date,
) -> MembershipTransfer:
    await _church(session, data.other_church_id)
    _not_future(data.request_date, today, "REQUEST_DATE")
    if data.new_member is not None:
        person = data.new_member.model_copy(
            update={
                "membership_status": MembershipStatus.NON_MEMBER,
                "previous_church_id": data.other_church_id,
                "join_method": None,
                "join_date": None,
            }
        )
        member = await members.register(session, ctx, actor, person, today)
    else:
        member = await members.require_member(session, data.member_id or 0)
        if member.membership_status == MembershipStatus.ACTIVE:
            raise business_rule("MEMBER_ALREADY_ACTIVE", "The person is already a member here")
        if member.membership_status not in MAY_TRANSFER_IN:
            raise business_rule(
                "MEMBER_CANNOT_TRANSFER_IN", "This record cannot be received by transfer"
            )
        await _no_open_transfer(session, member.id)
    values = data.model_dump(exclude={"member_id", "new_member"})
    transfer = MembershipTransfer(
        direction=Direction.IN,
        member_id=member.id,
        **values,
        created_by=actor.user_id,
        updated_by=actor.user_id,
    )
    await _flush_new(session, transfer)
    return transfer


async def approve(
    session: AsyncSession,
    transfer: MembershipTransfer,
    data: TransferApproval,
    actor_id: int,
    today: date,
) -> None:
    if transfer.direction != Direction.OUT:
        raise conflict("TRANSFER_WRONG_STATUS", "A transfer in is completed, not approved")
    _require_status(transfer, TransferStatus.REQUESTED)
    _not_future(data.board_vote_date, today, "BOARD_VOTE_DATE")
    _not_before(data.board_vote_date, transfer.request_date, "BOARD_VOTE_DATE")
    year = data.board_vote_date.year
    transfer.letter_no = await next_number(session, "TRANSFER_LETTER", year, f"BU-{year}-")
    transfer.board_vote_date = data.board_vote_date
    transfer.board_minute_ref = data.board_minute_ref
    transfer.status = TransferStatus.BOARD_APPROVED
    transfer.updated_by = actor_id


async def send_letter(
    session: AsyncSession,
    transfer: MembershipTransfer,
    data: LetterSent,
    actor_id: int,
    today: date,
) -> None:
    _require_status(transfer, TransferStatus.BOARD_APPROVED)
    _not_future(data.letter_date, today, "LETTER_DATE")
    _not_before(data.letter_date, transfer.board_vote_date, "LETTER_DATE")
    transfer.letter_date = data.letter_date
    transfer.status = TransferStatus.LETTER_SENT
    transfer.updated_by = actor_id


async def complete(
    session: AsyncSession,
    ctx: RequestContext,
    transfer: MembershipTransfer,
    data: Completion,
    actor_id: int,
    today: date,
) -> None:
    """OUT: the member becomes Transferred Out (BR-TRF-03). IN: the member becomes
    active, joined by transfer from the other church (BR-TRF-05)."""
    member = await members.require_member(session, transfer.member_id)
    church = await _church(session, transfer.other_church_id)
    _not_future(data.completed_date, today, "COMPLETED_DATE")
    before = {
        "membership_status": member.membership_status.value,
        "join_method": member.join_method.value if member.join_method else None,
        "join_date": member.join_date.isoformat() if member.join_date else None,
        "previous_church_id": member.previous_church_id,
    }
    if transfer.direction == Direction.OUT:
        _require_status(transfer, TransferStatus.LETTER_SENT)
        _not_before(data.completed_date, transfer.letter_date, "COMPLETED_DATE")
        if member.membership_status != MembershipStatus.ACTIVE:
            raise business_rule(
                "TRANSFER_MEMBER_NOT_ACTIVE",
                "The member is no longer active: withdraw the transfer instead",
            )
        reason = f"Transferred to {church.name}"
        new_status = MembershipStatus.TRANSFERRED_OUT
    else:
        _require_status(transfer, TransferStatus.REQUESTED)
        _not_before(data.completed_date, transfer.request_date, "COMPLETED_DATE")
        if data.letter_date is not None:
            _not_future(data.letter_date, today, "LETTER_DATE")
        if member.membership_status not in MAY_TRANSFER_IN:
            raise business_rule(
                "MEMBER_CANNOT_TRANSFER_IN", "This record cannot be received by transfer"
            )
        transfer.letter_no = data.letter_no
        transfer.letter_date = data.letter_date
        transfer.board_vote_date = data.completed_date
        member.join_method = JoinMethod.TRANSFER_IN
        member.join_date = data.completed_date
        member.previous_church_id = church.id
        reason = f"Received by transfer from {church.name}"
        new_status = MembershipStatus.ACTIVE
    if data.board_minute_ref:
        transfer.board_minute_ref = data.board_minute_ref
    posts = await members.apply_status(
        session,
        member,
        new_status,
        data.completed_date,
        reason,
        transfer.board_minute_ref,
        actor_id,
    )
    transfer.completed_date = data.completed_date
    transfer.status = TransferStatus.COMPLETED
    transfer.updated_by = actor_id
    # The member's own history (BR-MEM-03) shows the change too.
    audit.record(
        session,
        ctx,
        action="STATUS_CHANGE",
        entity_type="member",
        entity_id=member.id,
        user_id=actor_id,
        before=before,
        after={
            "membership_status": new_status.value,
            "join_method": member.join_method.value if member.join_method else None,
            "join_date": member.join_date.isoformat() if member.join_date else None,
            "previous_church_id": member.previous_church_id,
            "effective_date": data.completed_date.isoformat(),
            "reason": reason,
            "transfer_id": transfer.id,
            "leadership_posts_ended": posts,
        },
    )


def close(
    transfer: MembershipTransfer, status: TransferStatus, data: Closing, actor_id: int
) -> None:
    """REJECTED (by the board, at the request) or CANCELLED (withdrawn, any open step)."""
    if status == TransferStatus.REJECTED:
        _require_status(transfer, TransferStatus.REQUESTED)
    else:
        _require_status(transfer, *OPEN_STATUSES)
    transfer.status = status
    transfer.close_reason = data.reason
    if data.board_minute_ref:
        transfer.board_minute_ref = data.board_minute_ref
    transfer.updated_by = actor_id


# --- Output ----------------------------------------------------------------------------


def allowed(principal: Principal, t: MembershipTransfer) -> list[TransferAction]:
    out: list[TransferAction] = []
    if principal.has(MANAGE):
        if t.direction == Direction.OUT:
            steps: dict[TransferStatus, list[TransferAction]] = {
                TransferStatus.REQUESTED: ["approve", "reject", "cancel"],
                TransferStatus.BOARD_APPROVED: ["send_letter", "cancel"],
                TransferStatus.LETTER_SENT: ["complete", "cancel"],
            }
        else:
            steps = {TransferStatus.REQUESTED: ["complete", "reject", "cancel"]}
        out += steps.get(t.status, [])
        if t.direction == Direction.OUT and t.status in LETTER_STATUSES:
            out.append("letter")
    return out


@dataclass(frozen=True)
class TransferFilter:
    direction: Direction | None = None
    statuses: Sequence[TransferStatus] = ()
    member_id: int | None = None
    transfer_id: int | None = None


async def outs(
    session: AsyncSession, principal: Principal, where: TransferFilter
) -> list[TransferOut]:
    query = (
        select(MembershipTransfer, Member, Church, User.full_name)
        .join(Member, Member.id == MembershipTransfer.member_id)
        .join(Church, Church.id == MembershipTransfer.other_church_id)
        .outerjoin(User, User.id == MembershipTransfer.created_by)
        .order_by(MembershipTransfer.request_date.desc(), MembershipTransfer.id.desc())
        .limit(500)
    )
    if where.transfer_id is not None:
        query = query.where(MembershipTransfer.id == where.transfer_id)
    if where.direction is not None:
        query = query.where(MembershipTransfer.direction == where.direction)
    if where.statuses:
        query = query.where(MembershipTransfer.status.in_(where.statuses))
    if where.member_id is not None:
        query = query.where(MembershipTransfer.member_id == where.member_id)
    return [
        TransferOut(
            id=t.id,
            direction=t.direction,
            status=t.status,
            member_id=m.id,
            member_no=m.member_no,
            member_name=full_name(m),
            member_status=m.membership_status,
            other_church=ChurchOut.model_validate(c),
            request_date=t.request_date,
            reason=t.reason,
            board_vote_date=t.board_vote_date,
            board_minute_ref=t.board_minute_ref,
            letter_no=t.letter_no,
            letter_date=t.letter_date,
            completed_date=t.completed_date,
            close_reason=t.close_reason,
            notes=t.notes,
            created_at=t.created_at,
            created_by_name=creator,
            allowed=allowed(principal, t),
        )
        for t, m, c, creator in (await session.execute(query)).all()
    ]


async def one(session: AsyncSession, principal: Principal, transfer_id: int) -> TransferOut:
    found = await outs(session, principal, TransferFilter(transfer_id=transfer_id))
    if not found:
        raise not_found("TRANSFER_NOT_FOUND", "Transfer not found")
    return found[0]
