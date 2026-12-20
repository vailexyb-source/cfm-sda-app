"""/transfers: membership transfers in and out (BR-TRF-01..07).

The clerk (transfers.manage) records and moves them on. Whole-church member readers
(pastor, elders, auditor) read them too: a transfer is part of a member's record.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.core import audit
from app.core.clock import church_today
from app.core.errors import conflict, forbidden, not_found
from app.core.exports import PDF, attachment, html_to_pdf, render_html
from app.modules.auth.dependencies import ContextDep, PrincipalDep, SessionDep, require
from app.modules.church.models import Church, ChurchProfile
from app.modules.leadership.service import current_office_holders
from app.modules.members.models import Gender, MaritalStatus
from app.modules.members.repository import full_name
from app.modules.members.service import require_member
from app.modules.transfers import service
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
    TransferApproval,
    TransferInCreate,
    TransferOut,
    TransferOutCreate,
)
from app.modules.transfers.service import TransferFilter
from app.modules.users.repository import Principal

router = APIRouter(prefix="/transfers", tags=["transfers"])


async def _reader(principal: PrincipalDep) -> Principal:
    whole_church_reader = (
        principal.has("members.read") and principal.department_scope("members.read") is None
    )
    if not (principal.has(service.MANAGE) or whole_church_reader):
        raise forbidden()
    return principal


Read = Annotated[Principal, Depends(_reader)]
Manage = Annotated[Principal, Depends(require(service.MANAGE))]

GENDER_SW = {Gender.M: "Me", Gender.F: "Ke"}
MARITAL_SW = {
    MaritalStatus.SINGLE: "Hajaoa/Hajaolewa",
    MaritalStatus.MARRIED: "Ameoa/Ameolewa",
    MaritalStatus.WIDOWED: "Mjane/Mgane",
    MaritalStatus.DIVORCED: "Ameachika",
    MaritalStatus.SEPARATED: "Wametengana",
}


async def _done(
    session: SessionDep,
    ctx: ContextDep,
    actor: Principal,
    transfer: MembershipTransfer,
    action: str,
) -> TransferOut:
    await session.flush()
    out = await service.one(session, actor, transfer.id)
    audit.record(
        session,
        ctx,
        action=action,
        entity_type="membership_transfer",
        entity_id=transfer.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json", exclude={"allowed", "created_at"}),
    )
    await session.commit()
    return out


@router.get("")
async def list_transfers(
    session: SessionDep,
    actor: Read,
    direction: Direction | None = None,
    status: Annotated[list[TransferStatus] | None, Query()] = None,
    open_only: bool = False,
    member_id: int | None = None,
) -> list[TransferOut]:
    """Newest request first (at most 500). open_only: those still in progress."""
    statuses = list(OPEN_STATUSES) if open_only else (status or [])
    return await service.outs(
        session,
        actor,
        TransferFilter(direction=direction, statuses=statuses, member_id=member_id),
    )


@router.get("/{transfer_id}")
async def get_transfer(transfer_id: int, session: SessionDep, actor: Read) -> TransferOut:
    return await service.one(session, actor, transfer_id)


@router.post("/out", status_code=201)
async def create_transfer_out(
    body: TransferOutCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TransferOut:
    transfer = await service.create_out(session, body, actor.user_id, church_today())
    return await _done(session, ctx, actor, transfer, "CREATE")


@router.post("/in", status_code=201)
async def create_transfer_in(
    body: TransferInCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TransferOut:
    """A new person is registered as a non-member until the board votes them in."""
    transfer = await service.create_in(session, ctx, actor, body, church_today())
    return await _done(session, ctx, actor, transfer, "CREATE")


@router.post("/{transfer_id}/approve")
async def approve_transfer(
    transfer_id: int, body: TransferApproval, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TransferOut:
    """OUT: the board approved it; the letter gets its number (BU-<year>-0001)."""
    transfer = await service.require_transfer(session, transfer_id, lock=True)
    await service.approve(session, transfer, body, actor.user_id, church_today())
    return await _done(session, ctx, actor, transfer, "APPROVE")


@router.post("/{transfer_id}/send-letter")
async def send_letter(
    transfer_id: int, body: LetterSent, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TransferOut:
    transfer = await service.require_transfer(session, transfer_id, lock=True)
    await service.send_letter(session, transfer, body, actor.user_id, church_today())
    return await _done(session, ctx, actor, transfer, "UPDATE")


@router.post("/{transfer_id}/complete")
async def complete_transfer(
    transfer_id: int, body: Completion, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TransferOut:
    """OUT: the receiving church confirmed; the member becomes Transferred Out.
    IN: the board voted them in; they become an active member joined by transfer."""
    transfer = await service.require_transfer(session, transfer_id, lock=True)
    await service.complete(session, ctx, transfer, body, actor.user_id, church_today())
    return await _done(session, ctx, actor, transfer, "COMPLETE")


@router.post("/{transfer_id}/reject")
async def reject_transfer(
    transfer_id: int, body: Closing, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TransferOut:
    transfer = await service.require_transfer(session, transfer_id, lock=True)
    service.close(transfer, TransferStatus.REJECTED, body, actor.user_id)
    return await _done(session, ctx, actor, transfer, "REJECT")


@router.post("/{transfer_id}/cancel")
async def cancel_transfer(
    transfer_id: int, body: Closing, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TransferOut:
    transfer = await service.require_transfer(session, transfer_id, lock=True)
    service.close(transfer, TransferStatus.CANCELLED, body, actor.user_id)
    return await _done(session, ctx, actor, transfer, "CANCEL")


@router.get(
    "/{transfer_id}/letter.pdf",
    response_class=Response,
    responses={200: {"content": {PDF: {}}, "description": "Barua ya Uhamisho"}},
)
async def transfer_letter(
    transfer_id: int, session: SessionDep, ctx: ContextDep, actor: Manage
) -> Response:
    """BR-TRF-04: the transfer letter, from board approval on."""
    transfer = await service.require_transfer(session, transfer_id)
    if transfer.direction != Direction.OUT or transfer.status not in service.LETTER_STATUSES:
        raise conflict("TRANSFER_NO_LETTER", "The letter exists once the board has approved")
    member = await require_member(session, transfer.member_id)
    church = await session.get(Church, transfer.other_church_id)
    profile = await session.get(ChurchProfile, 1)
    if church is None or profile is None:
        raise not_found("CHURCH_NOT_FOUND", "Church details missing")
    clerks = await current_office_holders(session, "CLERK")
    html = render_html(
        "letters/transfer.html",
        transfer=transfer,
        member=member,
        member_name=full_name(member),
        gender=GENDER_SW[member.gender],
        marital=MARITAL_SW.get(member.marital_status) if member.marital_status else None,
        church=church,
        profile=profile,
        clerk=clerks[0] if clerks else None,
        pastor=profile.pastor_name,
        letter_date=transfer.letter_date or church_today(),
    )
    content = html_to_pdf(html)
    audit.record(
        session,
        ctx,
        action="EXPORT",
        entity_type="membership_transfer",
        entity_id=transfer.id,
        user_id=actor.user_id,
        after={"document": "transfer-letter", "letter_no": transfer.letter_no},
    )
    await session.commit()
    return attachment(content, PDF, f"barua-ya-uhamisho-{transfer.letter_no}.pdf")
