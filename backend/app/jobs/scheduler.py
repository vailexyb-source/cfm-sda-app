"""The scheduler: daily jobs at fixed church times (System Design §3.4).

Every minute it checks which jobs are due: a job is due once its time of day has passed
and it has not run that church day. It claims the day by adding a `job_runs` row (unique
per job and day), so a job runs at most once a day even if the service restarts or a
second scheduler is started by mistake; after downtime it catches up at once.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, time

import structlog
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import church_zone
from app.core.database import get_sessionmaker
from app.core.security import utcnow
from app.jobs import asset_expiry, cleanup
from app.modules.notifications.models import JobRun, JobStatus

log = structlog.get_logger()
POLL_SECONDS = 60


@dataclass(frozen=True)
class Job:
    name: str
    at: time  # church time
    run: Callable[[AsyncSession, date], Awaitable[str]]


JOBS = (
    Job("token-cleanup", time(3, 30), cleanup.run),
    Job("asset-expiry", time(6, 0), asset_expiry.run),
)


def by_name(name: str) -> Job:
    for job in JOBS:
        if job.name == name:
            return job
    raise KeyError(name)


async def _claim(job: Job, day: date) -> int | None:
    """The new run's id, or None when this job already ran (or is running) today."""
    async with get_sessionmaker()() as session:
        run = JobRun(job=job.name, run_date=day, status=JobStatus.RUNNING)
        session.add(run)
        try:
            await session.commit()
        except IntegrityError:
            return None
        return run.id


async def _finish(run_id: int, status: JobStatus, detail: str) -> None:
    async with get_sessionmaker()() as session:
        run = await session.get(JobRun, run_id)
        if run is not None:
            run.status, run.detail, run.finished_at = status, detail[:1000], utcnow()
            await session.commit()


async def execute(job: Job, day: date) -> str:
    """Runs the job once in its own session (also used by `python -m app.jobs run`)."""
    async with get_sessionmaker()() as session:
        return await job.run(session, day)


async def run_due(now: datetime) -> list[str]:
    """Runs every job whose time has passed today and that has not run today."""
    day = now.date()
    ran: list[str] = []
    for job in JOBS:
        if now.time() < job.at or await _ran(job, day):
            continue
        run_id = await _claim(job, day)
        if run_id is None:
            continue
        log.info("job_started", job=job.name)
        try:
            detail = await execute(job, day)
        except Exception as exc:  # a failing job must not stop the scheduler
            log.exception("job_failed", job=job.name)
            await _finish(run_id, JobStatus.FAILED, f"{type(exc).__name__}: {exc}")
        else:
            log.info("job_finished", job=job.name, detail=detail)
            await _finish(run_id, JobStatus.OK, detail)
        ran.append(job.name)
    return ran


async def _ran(job: Job, day: date) -> bool:
    async with get_sessionmaker()() as session:
        found = await session.scalar(
            select(JobRun.id).where(JobRun.job == job.name, JobRun.run_date == day)
        )
        return found is not None


async def forever() -> None:
    log.info("scheduler_started", jobs=[f"{j.name}@{j.at:%H:%M}" for j in JOBS])
    while True:
        try:
            await run_due(datetime.now(church_zone()))
        except Exception:  # e.g. the database restarting: try again next minute
            log.exception("scheduler_check_failed")
        await asyncio.sleep(POLL_SECONDS)
