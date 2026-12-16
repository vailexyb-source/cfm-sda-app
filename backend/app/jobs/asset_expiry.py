"""Asset expiry alerts (BR-AST-03, System Design §3.4): daily, 06:00.

An asset that is not disposed and whose expiry date falls within the church's alert
days is announced once as EXPIRING, and once more as EXPIRED when the date has passed.
A new expiry date (a renewed insurance) starts over. Each announcement becomes an
in-app notification for:

- asset managers (`assets.manage`),
- whoever reads the assets of the asset's department (the department leader),
- the custodian, when their user account is linked to the member keeping it,

each in their own language. When email is set up, every recipient with an email address
gets one message a day listing what concerns them.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import mailer
from app.core.config import get_settings
from app.core.exports import day_month_year
from app.core.security import utcnow
from app.modules.assets.models import Asset, AssetStatus
from app.modules.assets.service import CUSTODIAN_ROLE, MANAGE, READ, alert_days
from app.modules.notifications.models import (
    AssetExpiryNotice,
    ExpiryStage,
    Notification,
    NotificationType,
)
from app.modules.users.models import Language, Permission, Role, RolePermission, User, UserRole

log = structlog.get_logger()

WHAT = {
    "sw": {
        "WARRANTY": "Dhamana",
        "INSURANCE": "Bima",
        "LICENSE": "Leseni",
        "REGISTRATION": "Usajili",
        "CERTIFICATE": "Cheti",
        "OTHER": "Muda wa matumizi",
    },
    "en": {
        "WARRANTY": "Warranty",
        "INSURANCE": "Insurance",
        "LICENSE": "Licence",
        "REGISTRATION": "Registration",
        "CERTIFICATE": "Certificate",
        "OTHER": "Validity",
    },
}


def title(lang: str, stage: ExpiryStage, asset: Asset) -> str:
    what = WHAT[lang].get(asset.expiry_type.value if asset.expiry_type else "OTHER", "")
    day = day_month_year(asset.expiry_date) if asset.expiry_date else ""
    name = f"{asset.name} ({asset.asset_tag})"
    if lang == "sw":
        if stage == ExpiryStage.EXPIRED:
            return f"{what} ya {name} imekwisha tangu {day}"
        return f"{what} ya {name} inaisha {day}"
    if stage == ExpiryStage.EXPIRED:
        return f"{what} for {name} expired on {day}"
    return f"{what} for {name} expires on {day}"


def subject(lang: str, count: int) -> str:
    if lang == "sw":
        if count == 1:
            return "Mali 1 inahitaji kuangaliwa"
        return f"Mali {count} zinahitaji kuangaliwa"
    return "1 asset needs attention" if count == 1 else f"{count} assets need attention"


def email_body(lang: str, user: User, lines: list[tuple[str, str]]) -> str:
    base = get_settings().app_base_url.rstrip("/")
    items = "\n".join(f"- {text}\n  {base}{link}" for text, link in lines)
    if lang == "sw":
        return (
            f"Habari {user.full_name},\n\n"
            "Mali zifuatazo zinahitaji kuangaliwa (bima, leseni, dhamana au usajili):\n\n"
            f"{items}\n\n"
            "Ujumbe huu umetumwa na mfumo wa fedha na kumbukumbu za kanisa.\n"
        )
    return (
        f"Hello {user.full_name},\n\n"
        "These assets need attention (insurance, licence, warranty or registration):\n\n"
        f"{items}\n\n"
        "This message was sent by the church's finance and records system.\n"
    )


@dataclass
class Readers:
    """Who hears about which asset, from the users' role grants."""

    managers: set[int] = field(default_factory=set)
    by_department: dict[int, set[int]] = field(default_factory=lambda: defaultdict(set))
    custodians: dict[int, int] = field(default_factory=dict)  # member id -> user id
    users: dict[int, User] = field(default_factory=dict)

    def of(self, asset: Asset) -> set[int]:
        out = set(self.managers)
        if asset.department_id is not None:
            out |= self.by_department.get(asset.department_id, set())
        if asset.custodian_member_id is not None:
            keeper = self.custodians.get(asset.custodian_member_id)
            if keeper is not None:
                out.add(keeper)
        return out


async def readers(session: AsyncSession) -> Readers:
    rows = await session.execute(
        select(User, Role.code, UserRole.department_id, Permission.code)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .join(RolePermission, RolePermission.role_id == Role.id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .where(User.is_active.is_(True), Permission.code.in_([MANAGE, READ]))
    )
    found = Readers()
    for user, role, department_id, permission in rows.all():
        found.users[user.id] = user
        if permission == MANAGE:
            found.managers.add(user.id)
        elif role == CUSTODIAN_ROLE:
            if user.member_id is not None:
                found.custodians[user.member_id] = user.id
        elif department_id is not None:
            found.by_department[department_id].add(user.id)
        else:  # whole-register readers (pastor, elders) see the dashboard; no alert
            pass
    return found


async def run(session: AsyncSession, today: date) -> str:
    alert = await alert_days(session)
    assets = (
        await session.execute(
            select(Asset)
            .where(
                Asset.expiry_date.is_not(None),
                Asset.expiry_date <= today + timedelta(days=alert),
                Asset.status != AssetStatus.DISPOSED,
            )
            .order_by(Asset.expiry_date, Asset.asset_tag)
        )
    ).scalars()
    sent = {
        (n.asset_id, n.expiry_date, n.stage)
        for n in (await session.execute(select(AssetExpiryNotice))).scalars()
    }
    who = await readers(session)
    mail: dict[int, list[tuple[str, str, Notification]]] = defaultdict(list)
    announced = 0
    for asset in assets:
        if asset.expiry_date is None:  # filtered above; keeps the type checker sure
            continue
        stage = ExpiryStage.EXPIRED if asset.expiry_date < today else ExpiryStage.EXPIRING
        if (asset.id, asset.expiry_date, stage) in sent:
            continue
        recipients = who.of(asset)
        link = f"/assets/{asset.id}"
        for user_id in sorted(recipients):
            lang = who.users[user_id].preferred_language.value
            text = title(lang, stage, asset)
            note = Notification(
                user_id=user_id,
                type=(
                    NotificationType.ASSET_EXPIRED
                    if stage == ExpiryStage.EXPIRED
                    else NotificationType.ASSET_EXPIRING
                ).value,
                title=text,
                link=link,
            )
            session.add(note)
            mail[user_id].append((text, link, note))
        session.add(
            AssetExpiryNotice(
                asset_id=asset.id,
                expiry_date=asset.expiry_date,
                stage=stage,
                recipients=len(recipients),
            )
        )
        announced += 1
    await session.flush()

    emailed = 0
    if mailer.configured():
        for user_id, lines in mail.items():
            user = who.users[user_id]
            if not user.email:
                continue
            lang = user.preferred_language.value if user.preferred_language else Language.SW
            if await mailer.send(
                user.email,
                subject(lang, len(lines)),
                email_body(lang, user, [(t, link) for t, link, _ in lines]),
            ):
                emailed += 1
                for _, _, note in lines:
                    note.emailed_at = utcnow()
    await session.commit()
    detail = f"{announced} announced to {len(mail)} users; {emailed} emailed"
    if not mailer.configured():
        detail += " (email not set up)"
    log.info("asset_expiry_alerts", announced=announced, users=len(mail), emailed=emailed)
    return detail
