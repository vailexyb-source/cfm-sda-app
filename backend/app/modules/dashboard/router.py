"""/dashboard: the home screen's figures for the signed-in user (BR-RPT-12)."""

from fastapi import APIRouter

from app.modules.auth.dependencies import PrincipalDep, SessionDep
from app.modules.dashboard import service
from app.modules.dashboard.schemas import Dashboard

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
async def dashboard(session: SessionDep, actor: PrincipalDep) -> Dashboard:
    """Each part only for those allowed to see it: money for whole-church financial
    report readers, the to-do list by permission, membership with members.read."""
    return await service.dashboard(session, actor)
