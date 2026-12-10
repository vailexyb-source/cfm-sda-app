"""/departments (BR-DEP-01): read by anyone signed in; maintained by settings.manage.

A new department gets the standard Leader, Assistant and Secretary positions.

Departments are never deleted (they are referenced by funds, budgets and requests);
they are deactivated instead.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core import audit
from app.core.errors import conflict, not_found
from app.core.fields import OptText500, Text100
from app.modules.auth.dependencies import ContextDep, PrincipalDep, SessionDep, require
from app.modules.departments.models import Department
from app.modules.leadership.service import add_department_positions
from app.modules.users.repository import Principal

router = APIRouter(tags=["departments"])

ManageSettings = Annotated[Principal, Depends(require("settings.manage"))]
Name = Text100
Description = OptText500


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name_sw: str
    name_en: str
    description: str | None
    display_order: int
    is_active: bool


class DepartmentCreate(BaseModel):
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,29}$")
    name_sw: Name
    name_en: Name
    description: Description = None
    display_order: int = Field(default=0, ge=0, le=9999)


class DepartmentUpdate(BaseModel):
    """The code is fixed once created: reports and imports refer to it."""

    name_sw: Name | None = None
    name_en: Name | None = None
    description: Description = None
    display_order: int | None = Field(default=None, ge=0, le=9999)
    is_active: bool | None = None


@router.get("/departments")
async def list_departments(
    session: SessionDep, _: PrincipalDep, include_inactive: bool = False
) -> list[DepartmentOut]:
    query = select(Department).order_by(Department.display_order, Department.name_sw)
    if not include_inactive:
        query = query.where(Department.is_active.is_(True))
    return [DepartmentOut.model_validate(d) for d in (await session.execute(query)).scalars()]


@router.post("/departments", status_code=201)
async def create_department(
    body: DepartmentCreate, session: SessionDep, ctx: ContextDep, actor: ManageSettings
) -> DepartmentOut:
    department = Department(**body.model_dump())
    session.add(department)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("DEPARTMENT_CODE_TAKEN", "A department with this code exists") from exc
    add_department_positions(session, department.id)
    await session.flush()
    await session.refresh(department)
    out = DepartmentOut.model_validate(department)
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="department",
        entity_id=department.id,
        user_id=actor.user_id,
        after=out.model_dump(),
    )
    await session.commit()
    return out


@router.patch("/departments/{department_id}")
async def update_department(
    department_id: int,
    body: DepartmentUpdate,
    session: SessionDep,
    ctx: ContextDep,
    actor: ManageSettings,
) -> DepartmentOut:
    department = await session.get(Department, department_id)
    if department is None:
        raise not_found("DEPARTMENT_NOT_FOUND", "Department not found")
    before = DepartmentOut.model_validate(department).model_dump()
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is None and field != "description":
            continue  # only the description can be cleared
        setattr(department, field, value)
    out = DepartmentOut.model_validate(department)
    audit.record(
        session,
        ctx,
        action="UPDATE",
        entity_type="department",
        entity_id=department.id,
        user_id=actor.user_id,
        before=before,
        after=out.model_dump(),
    )
    await session.commit()
    return out
