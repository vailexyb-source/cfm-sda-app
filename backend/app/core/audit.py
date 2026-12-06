"""Audit log writer (Security §7.1, BR-ADM-03).

Rows are written in the caller's transaction, so an audited change and its audit entry
commit or roll back together. Secrets never reach before/after data.
"""

import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import AuditLog

REDACTED_KEYS = frozenset(
    {"password", "password_hash", "mfa_secret_enc", "token", "token_hash", "otp", "secret"}
)


@dataclass(frozen=True)
class RequestContext:
    ip_address: str | None = None
    user_agent: str | None = None
    request_id: str | None = None

    @classmethod
    def from_request(cls, request: Request) -> "RequestContext":
        user_agent = request.headers.get("user-agent")
        return cls(
            ip_address=request.client.host if request.client else None,
            user_agent=user_agent[:255] if user_agent else None,
            request_id=getattr(request.state, "request_id", None),
        )


def new_request_id() -> str:
    return str(uuid.uuid4())


def _redact(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    return {k: ("[redacted]" if k in REDACTED_KEYS else v) for k, v in data.items()}


def record(
    session: AsyncSession,
    ctx: RequestContext,
    *,
    action: str,
    entity_type: str,
    entity_id: object | None = None,
    user_id: int | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=None if entity_id is None else str(entity_id),
            before_data=_redact(before),
            after_data=_redact(after),
            ip_address=ctx.ip_address,
            user_agent=ctx.user_agent,
            request_id=ctx.request_id,
        )
    )
