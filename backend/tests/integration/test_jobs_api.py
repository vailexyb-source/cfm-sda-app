"""Scheduled jobs and notifications (step 24, G8, BR-AST-03 by email)."""

import uuid
from datetime import date, datetime, time, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core import mailer
from app.core.clock import church_today, church_zone
from app.core.database import get_sessionmaker
from app.jobs import asset_expiry, scheduler
from app.modules.notifications.models import JobRun, JobStatus
from tests.integration.conftest import MakeUser, bearer, login
from tests.integration.test_assets_api import department_id, new_asset
from tests.integration.test_members_api import as_user, new_member

pytestmark = pytest.mark.integration

API = "/api/v1"
TODAY = church_today()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


async def run_alerts(monkeypatch: pytest.MonkeyPatch, outbox: list[tuple[str, str, str]]) -> str:
    async def send(to: str, subject: str, body: str) -> bool:
        outbox.append((to, subject, body))
        return True

    monkeypatch.setattr(mailer, "configured", lambda settings=None: True)
    monkeypatch.setattr(mailer, "send", send)
    async with get_sessionmaker()() as session:
        return await asset_expiry.run(session, TODAY)


async def titles(client: AsyncClient, headers: dict[str, str], tag: str) -> list[str]:
    found = await client.get(f"{API}/notifications", params={"limit": 100}, headers=headers)
    assert found.status_code == 200, found.text
    return [n["title"] for n in found.json()["items"] if tag in n["title"]]


async def test_expiry_alerts_reach_the_right_people_once(
    client: AsyncClient, make_user: MakeUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    email = f"hazina-{uuid.uuid4().hex[:6]}@example.org"
    manager_user = await make_user("TREASURER", mfa=True, email=email)
    manager = bearer(await login(client, manager_user))
    clerk = await as_user(client, make_user, "CLERK")
    kwaya = await department_id(client, manager, "KWAYA")
    leader = await as_user(client, make_user, ("DEPT_LEADER", kwaya))
    keeper = await new_member(client, clerk)
    custodian = bearer(
        await login(client, await make_user("ASSET_CUSTODIAN", member_id=keeper["id"]))
    )
    deacon = await as_user(client, make_user, "HEAD_DEACON")

    choir = await new_asset(
        client,
        manager,
        department_id=kwaya,
        custodian_member_id=keeper["id"],
        expiry_date=day(5),
        expiry_type="INSURANCE",
    )
    lapsed = await new_asset(client, manager, expiry_date=day(-2), expiry_type="LICENSE")
    later = await new_asset(client, manager, expiry_date=day(400), expiry_type="WARRANTY")

    outbox: list[tuple[str, str, str]] = []
    detail = await run_alerts(monkeypatch, outbox)
    assert "announced" in detail

    tag, gone = choir["asset_tag"], lapsed["asset_tag"]
    assert await titles(client, manager, tag) == [
        f"Bima ya {choir['name']} ({tag}) inaisha {date.fromisoformat(day(5)):%d/%m/%Y}"
    ]
    assert len(await titles(client, manager, gone)) == 1
    assert "imekwisha tangu" in (await titles(client, manager, gone))[0]
    assert await titles(client, manager, later["asset_tag"]) == []  # outside the window
    assert len(await titles(client, leader, tag)) == 1  # their department
    assert await titles(client, leader, gone) == []
    assert len(await titles(client, custodian, tag)) == 1  # in their care
    unread = (await client.get(f"{API}/notifications", headers=deacon)).json()["unread"]
    assert unread == 0

    mine = [m for m in outbox if m[0] == email]
    assert len(mine) == 1  # one message a day, listing everything
    _, subject, body = mine[0]
    assert "zinahitaji kuangaliwa" in subject or "inahitaji kuangaliwa" in subject
    assert tag in body and gone in body and f"/assets/{choir['id']}" in body

    # The next day's run announces nothing new for these assets.
    outbox.clear()
    await run_alerts(monkeypatch, outbox)
    assert len(await titles(client, manager, tag)) == 1
    assert not [m for m in outbox if m[0] == email and tag in m[2]]

    # Once the insurance lapses it is announced again, as expired.
    changed = await client.patch(
        f"{API}/assets/{choir['id']}", json={"expiry_date": day(-1)}, headers=manager
    )
    assert changed.status_code == 200, changed.text
    await run_alerts(monkeypatch, outbox)
    now = await titles(client, manager, tag)
    assert len(now) == 2 and "imekwisha tangu" in now[0]


async def test_notifications_are_read_by_their_owner_only(
    client: AsyncClient, make_user: MakeUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = await as_user(client, make_user, "TREASURER", mfa=True)
    other = await as_user(client, make_user, "TREASURER", mfa=True)
    made = await new_asset(client, manager, expiry_date=day(3), expiry_type="LICENSE")
    await run_alerts(monkeypatch, [])

    listed = (await client.get(f"{API}/notifications", headers=manager)).json()
    note = next(n for n in listed["items"] if made["asset_tag"] in n["title"])
    assert note["read_at"] is None and note["link"] == f"/assets/{made['id']}"
    assert listed["unread"] >= 1

    refused = await client.post(f"{API}/notifications/{note['id']}/read", headers=other)
    assert (refused.status_code, refused.json()["code"]) == (404, "NOTIFICATION_NOT_FOUND")
    read = await client.post(f"{API}/notifications/{note['id']}/read", headers=manager)
    assert read.status_code == 200 and read.json()["read_at"] is not None
    unread = await client.get(f"{API}/notifications", params={"unread_only": True}, headers=manager)
    assert note["id"] not in [n["id"] for n in unread.json()["items"]]

    assert (await client.post(f"{API}/notifications/read-all", headers=manager)).status_code == 204
    assert (await client.get(f"{API}/notifications", headers=manager)).json()["unread"] == 0


async def test_each_job_runs_once_a_day_and_failures_are_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    suffix = uuid.uuid4().hex[:8]

    async def fine(session: Any, today: date) -> str:
        calls.append("fine")
        return "all good"

    async def broken(session: Any, today: date) -> str:
        raise RuntimeError("mail server down")

    monkeypatch.setattr(
        scheduler,
        "JOBS",
        (
            scheduler.Job(f"t-fine-{suffix}", time(6, 0), fine),
            scheduler.Job(f"t-broken-{suffix}", time(6, 0), broken),
            scheduler.Job(f"t-late-{suffix}", time(23, 0), fine),
        ),
    )
    morning = datetime.combine(TODAY, time(7, 0), church_zone())
    assert await scheduler.run_due(morning) == [f"t-fine-{suffix}", f"t-broken-{suffix}"]
    assert calls == ["fine"]
    # Already run today: nothing again, even after a restart.
    assert await scheduler.run_due(morning + timedelta(minutes=5)) == []

    async with get_sessionmaker()() as session:
        runs = {
            r.job: r
            for r in (
                await session.execute(select(JobRun).where(JobRun.job.like(f"t-%-{suffix}")))
            ).scalars()
        }
    assert runs[f"t-fine-{suffix}"].status == JobStatus.OK
    assert runs[f"t-fine-{suffix}"].detail == "all good"
    assert runs[f"t-broken-{suffix}"].status == JobStatus.FAILED
    assert runs[f"t-broken-{suffix}"].detail == "RuntimeError: mail server down"
    assert runs[f"t-fine-{suffix}"].finished_at is not None
    assert f"t-late-{suffix}" not in runs  # its time has not come
