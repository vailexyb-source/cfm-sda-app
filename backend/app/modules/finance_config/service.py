"""Finance configuration rules: split-rule proposals and their approval (BR-CFG-02/04).

A split change never rewrites history. A proposal's start date must come after every
existing rule's start for the category, and after the week of every batch that already
holds the category, so no stored allocation (Database Design §1 rule 2) can disagree
with the rule in effect on its date. Approval closes the open rules the day before and
inserts the new ones; it repeats every check, since receipts may have been entered
while the proposal waited.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import church_today
from app.core.errors import business_rule, conflict, not_found
from app.core.security import utcnow
from app.modules.finance_config.models import (
    AllocationRule,
    AllocationRuleProposal,
    AllocationRuleProposalLine,
    FundAccount,
    IncomeCategory,
    ProposalStatus,
)
from app.modules.finance_config.schemas import (
    IncomeCategoryOut,
    ProposalCreate,
    ProposalLineIn,
    ProposalLineOut,
    ProposalOut,
    RuleOut,
)
from app.modules.receipts.allocation import AllocationError, Rule, schedule_problems
from app.modules.receipts.allocation import validate_rule_set as check_rule_set
from app.modules.receipts.models import CollectionBatch, Receipt, ReceiptLine
from app.modules.users.models import User

# --- Reading ---------------------------------------------------------------------------


def _rule_out(rule: AllocationRule, fund: FundAccount) -> RuleOut:
    return RuleOut(
        id=rule.id,
        fund_account_id=fund.id,
        fund_code=fund.code,
        fund_name_sw=fund.name_sw,
        fund_name_en=fund.name_en,
        fund_type=fund.fund_type,
        percentage=rule.percentage,
        receives_remainder=rule.receives_remainder,
        effective_from=rule.effective_from,
        effective_to=rule.effective_to,
    )


async def rules_of(
    session: AsyncSession, category_ids: Sequence[int], on: date | None = None
) -> dict[int, list[RuleOut]]:
    """Each category's rules: those in effect on ``on``, or all of them (newest first)."""
    if not category_ids:
        return {}
    query = (
        select(AllocationRule, FundAccount)
        .join(FundAccount, FundAccount.id == AllocationRule.fund_account_id)
        .where(AllocationRule.income_category_id.in_(category_ids))
    )
    if on is not None:
        query = query.where(
            AllocationRule.effective_from <= on,
            (AllocationRule.effective_to.is_(None)) | (AllocationRule.effective_to >= on),
        )
    query = query.order_by(
        AllocationRule.effective_from.desc(),
        AllocationRule.receives_remainder,
        AllocationRule.percentage.desc(),
        AllocationRule.id,
    )
    rules: dict[int, list[RuleOut]] = defaultdict(list)
    for rule, fund in await session.execute(query):
        rules[rule.income_category_id].append(_rule_out(rule, fund))
    return rules


async def category_outs(
    session: AsyncSession, categories: Sequence[IncomeCategory]
) -> list[IncomeCategoryOut]:
    ids = [c.id for c in categories]
    current = await rules_of(session, ids, church_today())
    pending: dict[int, int] = {}
    if ids:
        rows = await session.execute(
            select(AllocationRuleProposal.income_category_id, AllocationRuleProposal.id).where(
                AllocationRuleProposal.income_category_id.in_(ids),
                AllocationRuleProposal.status == ProposalStatus.PENDING,
            )
        )
        pending = {category_id: proposal_id for category_id, proposal_id in rows}
    return [
        IncomeCategoryOut(
            id=c.id,
            code=c.code,
            name_sw=c.name_sw,
            name_en=c.name_en,
            grid_group=c.grid_group,
            display_order=c.display_order,
            is_active=c.is_active,
            current_rules=current.get(c.id, []),
            pending_proposal_id=pending.get(c.id),
        )
        for c in categories
    ]


async def proposal_outs(
    session: AsyncSession, proposals: Sequence[AllocationRuleProposal]
) -> list[ProposalOut]:
    if not proposals:
        return []
    ids = [p.id for p in proposals]
    category_ids = sorted({p.income_category_id for p in proposals})
    categories = {
        c.id: c
        for c in (
            await session.execute(select(IncomeCategory).where(IncomeCategory.id.in_(category_ids)))
        ).scalars()
    }
    user_ids = {p.proposed_by for p in proposals}
    user_ids |= {p.decided_by for p in proposals if p.decided_by is not None}
    names: dict[int, str] = {
        user_id: name
        for user_id, name in await session.execute(
            select(User.id, User.full_name).where(User.id.in_(user_ids))
        )
    }
    lines: dict[int, list[ProposalLineOut]] = defaultdict(list)
    rows = await session.execute(
        select(AllocationRuleProposalLine, FundAccount)
        .join(FundAccount, FundAccount.id == AllocationRuleProposalLine.fund_account_id)
        .where(AllocationRuleProposalLine.proposal_id.in_(ids))
        .order_by(
            AllocationRuleProposalLine.receives_remainder,
            AllocationRuleProposalLine.percentage.desc(),
            AllocationRuleProposalLine.id,
        )
    )
    for line, fund in rows:
        lines[line.proposal_id].append(
            ProposalLineOut(
                fund_account_id=fund.id,
                fund_code=fund.code,
                fund_name_sw=fund.name_sw,
                fund_name_en=fund.name_en,
                fund_type=fund.fund_type,
                percentage=line.percentage,
                receives_remainder=line.receives_remainder,
            )
        )
    current = await rules_of(session, category_ids, church_today())
    out: list[ProposalOut] = []
    for p in proposals:
        category = categories[p.income_category_id]
        out.append(
            ProposalOut(
                id=p.id,
                income_category_id=category.id,
                category_code=category.code,
                category_name_sw=category.name_sw,
                category_name_en=category.name_en,
                effective_from=p.effective_from,
                reason=p.reason,
                status=p.status,
                proposed_by=p.proposed_by,
                proposed_by_name=names.get(p.proposed_by, ""),
                created_at=p.created_at,
                decided_by_name=names.get(p.decided_by) if p.decided_by else None,
                decided_at=p.decided_at,
                decision_note=p.decision_note,
                lines=lines[p.id],
                current_rules=current.get(category.id, []),
            )
        )
    return out


# --- Checks ----------------------------------------------------------------------------


async def require_category(
    session: AsyncSession, category_id: int, *, lock: bool = False
) -> IncomeCategory:
    query = select(IncomeCategory).where(IncomeCategory.id == category_id)
    if lock:
        query = query.with_for_update()  # serialises proposals and approvals per category
    category = (await session.execute(query)).scalar_one_or_none()
    if category is None:
        raise not_found("CATEGORY_NOT_FOUND", "Income category not found")
    return category


async def _check_proposal(
    session: AsyncSession,
    category: IncomeCategory,
    effective_from: date,
    lines: Sequence[ProposalLineIn],
) -> None:
    if not category.is_active:
        raise business_rule("CATEGORY_INACTIVE", "The income category is not in use")

    fund_ids = [line.fund_account_id for line in lines]
    funds = {
        f.id: f
        for f in (
            await session.execute(select(FundAccount).where(FundAccount.id.in_(fund_ids)))
        ).scalars()
    }
    for fund_id in fund_ids:
        fund = funds.get(fund_id)
        if fund is None:
            raise business_rule("FUND_NOT_FOUND", f"Fund account {fund_id} does not exist")
        if not fund.is_active:
            raise business_rule("FUND_INACTIVE", f"Fund account {fund.code} is not in use")
    try:
        check_rule_set(
            [
                Rule(
                    id=index,
                    fund_account_id=line.fund_account_id,
                    fund_type=funds[line.fund_account_id].fund_type,
                    percentage=line.percentage,
                    receives_remainder=line.receives_remainder,
                    effective_from=effective_from,
                    effective_to=None,
                )
                for index, line in enumerate(lines)
            ]
        )
    except AllocationError as err:
        raise business_rule(err.code, "The split is not valid", str(err)) from err

    latest_rule = await session.scalar(
        select(func.max(AllocationRule.effective_from)).where(
            AllocationRule.income_category_id == category.id
        )
    )
    if latest_rule is not None and effective_from <= latest_rule:
        raise business_rule(
            "EFFECTIVE_FROM_NOT_AFTER_CURRENT",
            "The new split must start after the latest split's start date",
            f"latest split starts {latest_rule.isoformat()}",
        )
    latest_batch = await session.scalar(
        select(func.max(CollectionBatch.week_ending_date))
        .join(Receipt, Receipt.batch_id == CollectionBatch.id)
        .join(ReceiptLine, ReceiptLine.receipt_id == Receipt.id)
        .where(ReceiptLine.income_category_id == category.id)
    )
    if latest_batch is not None and effective_from <= latest_batch:
        raise business_rule(
            "EFFECTIVE_FROM_BEFORE_RECEIPTS",
            "Receipts for this category exist on or after that date; history cannot change",
            f"latest receipts are for the week ending {latest_batch.isoformat()}",
        )


# --- Proposals -------------------------------------------------------------------------


async def propose(
    session: AsyncSession, category_id: int, body: ProposalCreate, proposed_by: int
) -> AllocationRuleProposal:
    category = await require_category(session, category_id, lock=True)
    pending = await session.scalar(
        select(AllocationRuleProposal.id).where(
            AllocationRuleProposal.income_category_id == category.id,
            AllocationRuleProposal.status == ProposalStatus.PENDING,
        )
    )
    if pending is not None:
        raise conflict("PROPOSAL_PENDING", "This category already has a split awaiting approval")
    await _check_proposal(session, category, body.effective_from, body.lines)
    proposal = AllocationRuleProposal(
        income_category_id=category.id,
        effective_from=body.effective_from,
        reason=body.reason,
        proposed_by=proposed_by,
    )
    session.add(proposal)
    await session.flush()
    session.add_all(
        AllocationRuleProposalLine(
            proposal_id=proposal.id,
            fund_account_id=line.fund_account_id,
            percentage=line.percentage,
            receives_remainder=line.receives_remainder,
        )
        for line in body.lines
    )
    await session.flush()
    await session.refresh(proposal)
    return proposal


async def require_pending(session: AsyncSession, proposal_id: int) -> AllocationRuleProposal:
    proposal = (
        await session.execute(
            select(AllocationRuleProposal)
            .where(AllocationRuleProposal.id == proposal_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if proposal is None:
        raise not_found("PROPOSAL_NOT_FOUND", "Split proposal not found")
    if proposal.status != ProposalStatus.PENDING:
        raise conflict("PROPOSAL_NOT_PENDING", "This proposal has already been decided")
    return proposal


async def approve(
    session: AsyncSession, proposal: AllocationRuleProposal, approver: int, note: str | None
) -> list[AllocationRule]:
    """Applies the proposal. Returns the new rules."""
    if approver == proposal.proposed_by:
        raise business_rule("PROPOSER_CANNOT_DECIDE", "Someone else must approve this change")
    category = await require_category(session, proposal.income_category_id, lock=True)
    line_rows = (
        await session.execute(
            select(AllocationRuleProposalLine).where(
                AllocationRuleProposalLine.proposal_id == proposal.id
            )
        )
    ).scalars()
    lines = [
        ProposalLineIn(
            fund_account_id=line.fund_account_id,
            percentage=line.percentage,
            receives_remainder=line.receives_remainder,
        )
        for line in line_rows
    ]
    await _check_proposal(session, category, proposal.effective_from, lines)

    # Every existing rule starts before the new date (checked above), so the open ones end
    # the day before it.
    day_before = proposal.effective_from - timedelta(days=1)
    open_rules = (
        await session.execute(
            select(AllocationRule).where(
                AllocationRule.income_category_id == category.id,
                AllocationRule.effective_to.is_(None),
            )
        )
    ).scalars()
    for rule in open_rules:
        rule.effective_to = day_before
    new_rules = [
        AllocationRule(
            income_category_id=category.id,
            fund_account_id=line.fund_account_id,
            percentage=line.percentage,
            receives_remainder=line.receives_remainder,
            effective_from=proposal.effective_from,
            created_by=approver,
        )
        for line in lines
    ]
    session.add_all(new_rules)
    proposal.status = ProposalStatus.APPROVED
    proposal.decided_by = approver
    proposal.decided_at = utcnow()
    proposal.decision_note = note
    await session.flush()

    # Safety net over the whole history (the engine refuses to split on a broken day).
    fund_types = {
        fund_id: fund_type
        for fund_id, fund_type in await session.execute(
            select(FundAccount.id, FundAccount.fund_type)
        )
    }
    history = (
        await session.execute(
            select(AllocationRule).where(AllocationRule.income_category_id == category.id)
        )
    ).scalars()
    problems = schedule_problems(
        [
            Rule(
                id=r.id,
                fund_account_id=r.fund_account_id,
                fund_type=fund_types[r.fund_account_id],
                percentage=r.percentage,
                receives_remainder=r.receives_remainder,
                effective_from=r.effective_from,
                effective_to=r.effective_to,
            )
            for r in history
        ]
    )
    if problems:
        day, code = problems[0]
        raise business_rule(code, "The split history would be invalid", day.isoformat())
    return new_rules


def decide(
    proposal: AllocationRuleProposal,
    status: ProposalStatus,
    user_id: int,
    note: str | None,
) -> None:
    """Reject (by the approver) or cancel (by the treasurer's side)."""
    if status == ProposalStatus.REJECTED:
        if user_id == proposal.proposed_by:
            raise business_rule("PROPOSER_CANNOT_DECIDE", "Cancel your own proposal instead")
        proposal.decided_by = user_id
    proposal.status = status
    proposal.decided_at = utcnow()
    proposal.decision_note = note
