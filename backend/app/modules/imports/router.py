"""/imports: bring the old Hazina workbooks in (BR-ADM-04, Database Design §9).

Needs imports.run for the whole church **and** giving.read: the preview shows each
giver's amounts, which only those who may see individual giving may see. In practice,
the Treasurer. The workbook is sent as the request body (not a form), at most 20 MB.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.core import audit
from app.core.errors import ApiError, business_rule, forbidden
from app.modules.auth.dependencies import ContextDep, PrincipalDep, SessionDep
from app.modules.imports import service
from app.modules.imports.models import ImportJob
from app.modules.imports.schemas import ImportChanges, ImportDetail, ImportOut, ImportPage
from app.modules.imports.workbook import MAX_FILE_BYTES, WorkbookError, read_workbook
from app.modules.receipts.models import BatchType
from app.modules.users.repository import Principal

router = APIRouter(prefix="/imports", tags=["imports"])


async def _importer(principal: PrincipalDep) -> Principal:
    for permission in ("imports.run", "giving.read"):
        if not principal.has(permission) or principal.department_scope(permission) is not None:
            raise forbidden()
    return principal


Importer = Annotated[Principal, Depends(_importer)]

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _summary(out: ImportOut) -> dict[str, object]:
    """What the audit log keeps: counts, never names or amounts per giver."""
    return out.model_dump(mode="json", exclude={"created_by_name", "created_at"})


async def _body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_FILE_BYTES:
        raise business_rule("IMPORT_FILE_TOO_LARGE", "The file is larger than 20 MB")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_FILE_BYTES:
            raise business_rule("IMPORT_FILE_TOO_LARGE", "The file is larger than 20 MB")
    return bytes(data)


@router.get("")
async def list_imports(session: SessionDep, _: Importer) -> ImportPage:
    jobs = (
        await session.execute(select(ImportJob).order_by(ImportJob.id.desc()).limit(50))
    ).scalars()
    return ImportPage(items=await service.outs(session, list(jobs)))


@router.post(
    "/hazina",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {XLSX: {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def upload_hazina(
    request: Request,
    session: SessionDep,
    ctx: ContextDep,
    actor: Importer,
    file_name: Annotated[str, Query(min_length=1, max_length=255)],
) -> ImportDetail:
    """Reads the workbook and keeps it for review; nothing is in the books yet."""
    data = await _body(request)
    try:
        book = await run_in_threadpool(read_workbook, data)
    except WorkbookError as err:
        raise business_rule(err.code, str(err)) from err
    job = await service.stage(
        session, book, file_name=file_name, digest=service.sha256(data), user_id=actor.user_id
    )
    out = await service.detail(session, job)
    audit.record(
        session,
        ctx,
        action="UPLOAD",
        entity_type="import_job",
        entity_id=job.id,
        user_id=actor.user_id,
        after=_summary(out) | {"file_sha256": job.file_sha256},
    )
    await session.commit()
    return out


@router.get("/{import_id}")
async def get_import(import_id: int, session: SessionDep, _: Importer) -> ImportDetail:
    return await service.detail(session, await service.require_job(session, import_id))


@router.patch("/{import_id}")
async def change_import(
    import_id: int, body: ImportChanges, session: SessionDep, ctx: ContextDep, actor: Importer
) -> ImportDetail:
    """Week dates, weeks left out, and who each name is."""
    job = await service.require_job(session, import_id, lock=True)
    await service.apply_changes(session, job, body)
    await session.flush()
    out = await service.detail(session, job)
    audit.record(
        session,
        ctx,
        action="UPDATE",
        entity_type="import_job",
        entity_id=job.id,
        user_id=actor.user_id,
        after=body.model_dump(mode="json", exclude_defaults=True),
    )
    await session.commit()
    return out


@router.post("/{import_id}/commit")
async def commit_import(
    import_id: int, session: SessionDep, ctx: ContextDep, actor: Importer
) -> ImportDetail:
    """Each week becomes a draft IMPORT batch, to be submitted, verified and posted."""
    job = await service.require_job(session, import_id, lock=True)
    try:
        batches = await service.commit(session, job, actor.user_id)
    except ApiError:
        await session.rollback()
        raise
    for batch in batches:
        audit.record(
            session,
            ctx,
            action="CREATE",
            entity_type="collection_batch",
            entity_id=batch.id,
            user_id=actor.user_id,
            after={
                "week_ending_date": batch.week_ending_date.isoformat(),
                "batch_type": BatchType.IMPORT.value,
                "description": batch.description,
                "import_id": job.id,
            },
        )
    out = await service.detail(session, job)
    audit.record(
        session,
        ctx,
        action="IMPORT",
        entity_type="import_job",
        entity_id=job.id,
        user_id=actor.user_id,
        after=_summary(out),
    )
    await session.commit()
    return out


@router.post("/{import_id}/discard")
async def discard_import(
    import_id: int, session: SessionDep, ctx: ContextDep, actor: Importer
) -> ImportDetail:
    """Drops the read workbook; nothing was in the books."""
    job = await service.require_job(session, import_id, lock=True)
    service.discard(job, actor.user_id)
    await session.flush()
    out = await service.detail(session, job)
    audit.record(
        session,
        ctx,
        action="CANCEL",
        entity_type="import_job",
        entity_id=job.id,
        user_id=actor.user_id,
        after=_summary(out),
    )
    await session.commit()
    return out
