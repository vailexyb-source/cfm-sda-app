"""/fund-accounts, /income-categories, split-rule proposals and /bank-accounts
(BR-CFG-01 to BR-CFG-04).

Categories and fund accounts are read by anyone signed in: receipt entry and reports
need their names. Changes need finance.config. A split change is a proposal that
someone with finance.config_approve (the pastor) approves (Security §4.2). Nothing here
is deleted: records are deactivated, proposals keep their outcome.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.clock import church_today
from app.core.errors import business_rule, conflict, not_found
from app.modules.auth.dependencies import (
    ContextDep,
    PrincipalDep,
    SessionDep,
    require,
    require_any,
)
from app.modules.departments.models import Department
from app.modules.finance_config import service
from app.modules.finance_config.models import (
    AllocationRule,
    AllocationRuleProposal,
    BankAccount,
    FundAccount,
    FundType,
    IncomeCategory,
    ProposalStatus,
)
from app.modules.finance_config.schemas import (
    BankAccountCreate,
    BankAccountOut,
    BankAccountUpdate,
    CategoryRules,
    FundAccountCreate,
    FundAccountOut,
    FundAccountUpdate,
    IncomeCategoryCreate,
    IncomeCategoryOut,
    IncomeCategoryUpdate,
    ProposalCreate,
    ProposalDecision,
    ProposalOut,
    ProposalRejection,
)
from app.modules.users.repository import Principal

router = APIRouter(tags=["finance-config"])

Configure = Annotated[Principal, Depends(require("finance.config"))]
Approve = Annotated[Principal, Depends(require("finance.config_approve"))]
SeeProposals = Annotated[
    Principal, Depends(require_any("finance.config", "finance.config_approve"))
]
SeeBankAccounts = Annotated[Principal, Depends(require_any("finance.config", "banking.manage"))]


def _apply(record: object, changes: dict[str, Any], clearable: tuple[str, ...] = ()) -> None:
    """PATCH semantics: a null clears a field only where clearing is allowed."""
    for field, value in changes.items():
        if value is None and field not in clearable:
            continue
        setattr(record, field, value)


# --- Fund accounts ---------------------------------------------------------------------


async def _check_department(session: AsyncSession, fund: FundAccount) -> None:
    if fund.department_id is None:
        return
    if fund.fund_type != FundType.LOCAL:
        raise business_rule(
            "DEPARTMENT_ON_CONFERENCE_FUND", "Only a local fund can belong to a department"
        )
    if await session.get(Department, fund.department_id) is None:
        raise business_rule("DEPARTMENT_NOT_FOUND", "Department does not exist")


@router.get("/fund-accounts")
async def list_fund_accounts(
    session: SessionDep, _: PrincipalDep, include_inactive: bool = False
) -> list[FundAccountOut]:
    query = select(FundAccount).order_by(
        FundAccount.fund_type, FundAccount.display_order, FundAccount.code
    )
    if not include_inactive:
        query = query.where(FundAccount.is_active.is_(True))
    return [FundAccountOut.model_validate(f) for f in (await session.execute(query)).scalars()]


@router.post("/fund-accounts", status_code=201)
async def create_fund_account(
    body: FundAccountCreate, session: SessionDep, ctx: ContextDep, actor: Configure
) -> FundAccountOut:
    fund = FundAccount(**body.model_dump())
    await _check_department(session, fund)
    session.add(fund)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("FUND_CODE_TAKEN", "A fund account with this code exists") from exc
    await session.refresh(fund)
    out = FundAccountOut.model_validate(fund)
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="fund_account",
        entity_id=fund.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json"),
    )
    await session.commit()
    return out


@router.patch("/fund-accounts/{fund_id}")
async def update_fund_account(
    fund_id: int, body: FundAccountUpdate, session: SessionDep, ctx: ContextDep, actor: Configure
) -> FundAccountOut:
    fund = await session.get(FundAccount, fund_id)
    if fund is None:
        raise not_found("FUND_NOT_FOUND", "Fund account not found")
    before = FundAccountOut.model_validate(fund).model_dump(mode="json")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("is_active") is False and fund.is_active:
        # A fund in a current or future split would leave receipts with nowhere to go.
        in_use = await session.scalar(
            select(AllocationRule.id)
            .where(
                AllocationRule.fund_account_id == fund.id,
                (AllocationRule.effective_to.is_(None))
                | (AllocationRule.effective_to >= church_today()),
            )
            .limit(1)
        )
        if in_use is not None:
            raise business_rule(
                "FUND_IN_USE", "Change the splits that use this fund before retiring it"
            )
    _apply(fund, changes, clearable=("department_id",))
    await _check_department(session, fund)
    out = FundAccountOut.model_validate(fund)
    audit.record(
        session,
        ctx,
        action="UPDATE",
        entity_type="fund_account",
        entity_id=fund.id,
        user_id=actor.user_id,
        before=before,
        after=out.model_dump(mode="json"),
    )
    await session.commit()
    return out


# --- Income categories -----------------------------------------------------------------


@router.get("/income-categories")
async def list_income_categories(
    session: SessionDep, _: PrincipalDep, include_inactive: bool = False
) -> list[IncomeCategoryOut]:
    query = select(IncomeCategory).order_by(
        IncomeCategory.grid_group, IncomeCategory.display_order, IncomeCategory.code
    )
    if not include_inactive:
        query = query.where(IncomeCategory.is_active.is_(True))
    return await service.category_outs(session, list((await session.execute(query)).scalars()))


@router.post("/income-categories", status_code=201)
async def create_income_category(
    body: IncomeCategoryCreate, session: SessionDep, ctx: ContextDep, actor: Configure
) -> IncomeCategoryOut:
    category = IncomeCategory(**body.model_dump())
    session.add(category)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("CATEGORY_CODE_TAKEN", "An income category with this code exists") from exc
    await session.refresh(category)
    [out] = await service.category_outs(session, [category])
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="income_category",
        entity_id=category.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json", exclude={"current_rules", "pending_proposal_id"}),
    )
    await session.commit()
    return out


@router.patch("/income-categories/{category_id}")
async def update_income_category(
    category_id: int,
    body: IncomeCategoryUpdate,
    session: SessionDep,
    ctx: ContextDep,
    actor: Configure,
) -> IncomeCategoryOut:
    category = await service.require_category(session, category_id)
    skip = {"current_rules", "pending_proposal_id"}
    [before] = await service.category_outs(session, [category])
    _apply(category, body.model_dump(exclude_unset=True))
    [out] = await service.category_outs(session, [category])
    audit.record(
        session,
        ctx,
        action="UPDATE",
        entity_type="income_category",
        entity_id=category.id,
        user_id=actor.user_id,
        before=before.model_dump(mode="json", exclude=skip),
        after=out.model_dump(mode="json", exclude=skip),
    )
    await session.commit()
    return out


@router.get("/income-categories/{category_id}/allocation-rules")
async def category_rules(category_id: int, session: SessionDep, _: PrincipalDep) -> CategoryRules:
    """The category's split history (newest first) and its proposals (newest first)."""
    category = await service.require_category(session, category_id)
    [out] = await service.category_outs(session, [category])
    history = await service.rules_of(session, [category.id])
    proposals = (
        await session.execute(
            select(AllocationRuleProposal)
            .where(AllocationRuleProposal.income_category_id == category.id)
            .order_by(AllocationRuleProposal.id.desc())
            .limit(50)
        )
    ).scalars()
    return CategoryRules(
        category=out,
        rules=history.get(category.id, []),
        proposals=await service.proposal_outs(session, list(proposals)),
    )


# --- Split-rule proposals --------------------------------------------------------------


def _audit_proposal(
    session: AsyncSession,
    ctx: ContextDep,
    action: str,
    out: ProposalOut,
    actor: Principal,
) -> None:
    audit.record(
        session,
        ctx,
        action=action,
        entity_type="allocation_rule_proposal",
        entity_id=out.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json", exclude={"current_rules"}),
    )


@router.post("/income-categories/{category_id}/allocation-rule-proposals", status_code=201)
async def propose_split(
    category_id: int, body: ProposalCreate, session: SessionDep, ctx: ContextDep, actor: Configure
) -> ProposalOut:
    proposal = await service.propose(session, category_id, body, actor.user_id)
    [out] = await service.proposal_outs(session, [proposal])
    _audit_proposal(session, ctx, "CREATE", out, actor)
    await session.commit()
    return out


@router.get("/allocation-rule-proposals")
async def list_proposals(
    session: SessionDep, _: SeeProposals, status: ProposalStatus | None = ProposalStatus.PENDING
) -> list[ProposalOut]:
    """Pending proposals by default: the pastor's to-do list."""
    query = select(AllocationRuleProposal).order_by(AllocationRuleProposal.id.desc()).limit(200)
    if status is not None:
        query = query.where(AllocationRuleProposal.status == status)
    return await service.proposal_outs(session, list((await session.execute(query)).scalars()))


@router.get("/allocation-rule-proposals/{proposal_id}")
async def get_proposal(proposal_id: int, session: SessionDep, _: SeeProposals) -> ProposalOut:
    proposal = await session.get(AllocationRuleProposal, proposal_id)
    if proposal is None:
        raise not_found("PROPOSAL_NOT_FOUND", "Split proposal not found")
    [out] = await service.proposal_outs(session, [proposal])
    return out


@router.post("/allocation-rule-proposals/{proposal_id}/approve")
async def approve_proposal(
    proposal_id: int,
    body: ProposalDecision,
    session: SessionDep,
    ctx: ContextDep,
    actor: Approve,
) -> ProposalOut:
    proposal = await service.require_pending(session, proposal_id)
    await service.approve(session, proposal, actor.user_id, body.note)
    [out] = await service.proposal_outs(session, [proposal])
    _audit_proposal(session, ctx, "APPROVE", out, actor)
    await session.commit()
    return out


@router.post("/allocation-rule-proposals/{proposal_id}/reject")
async def reject_proposal(
    proposal_id: int,
    body: ProposalRejection,
    session: SessionDep,
    ctx: ContextDep,
    actor: Approve,
) -> ProposalOut:
    proposal = await service.require_pending(session, proposal_id)
    service.decide(proposal, ProposalStatus.REJECTED, actor.user_id, body.note)
    await session.flush()
    [out] = await service.proposal_outs(session, [proposal])
    _audit_proposal(session, ctx, "REJECT", out, actor)
    await session.commit()
    return out


@router.post("/allocation-rule-proposals/{proposal_id}/cancel")
async def cancel_proposal(
    proposal_id: int,
    body: ProposalDecision,
    session: SessionDep,
    ctx: ContextDep,
    actor: Configure,
) -> ProposalOut:
    proposal = await service.require_pending(session, proposal_id)
    service.decide(proposal, ProposalStatus.CANCELLED, actor.user_id, body.note)
    await session.flush()
    [out] = await service.proposal_outs(session, [proposal])
    _audit_proposal(session, ctx, "CANCEL", out, actor)
    await session.commit()
    return out


# --- Bank accounts ---------------------------------------------------------------------


@router.get("/bank-accounts")
async def list_bank_accounts(
    session: SessionDep, _: SeeBankAccounts, include_inactive: bool = False
) -> list[BankAccountOut]:
    query = select(BankAccount).order_by(BankAccount.fund_type, BankAccount.name)
    if not include_inactive:
        query = query.where(BankAccount.is_active.is_(True))
    return [BankAccountOut.model_validate(b) for b in (await session.execute(query)).scalars()]


@router.post("/bank-accounts", status_code=201)
async def create_bank_account(
    body: BankAccountCreate, session: SessionDep, ctx: ContextDep, actor: Configure
) -> BankAccountOut:
    account = BankAccount(**body.model_dump())
    session.add(account)
    await session.flush()
    await session.refresh(account)
    out = BankAccountOut.model_validate(account)
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="bank_account",
        entity_id=account.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json"),
    )
    await session.commit()
    return out


@router.patch("/bank-accounts/{account_id}")
async def update_bank_account(
    account_id: int,
    body: BankAccountUpdate,
    session: SessionDep,
    ctx: ContextDep,
    actor: Configure,
) -> BankAccountOut:
    account = await session.get(BankAccount, account_id)
    if account is None:
        raise not_found("BANK_ACCOUNT_NOT_FOUND", "Bank account not found")
    before = BankAccountOut.model_validate(account).model_dump(mode="json")
    _apply(account, body.model_dump(exclude_unset=True), clearable=("account_no_last4",))
    out = BankAccountOut.model_validate(account)
    audit.record(
        session,
        ctx,
        action="UPDATE",
        entity_type="bank_account",
        entity_id=account.id,
        user_id=actor.user_id,
        before=before,
        after=out.model_dump(mode="json"),
    )
    await session.commit()
    return out
