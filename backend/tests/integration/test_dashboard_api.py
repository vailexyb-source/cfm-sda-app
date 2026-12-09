"""Dashboard (step 17, BR-RPT-12): figures compared before and after, the shared test
database keeps everything."""

import random
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.clock import church_today, week_ending
from tests.integration.conftest import MakeUser
from tests.integration.test_banking_api import checked_batch
from tests.integration.test_receipts_api import API, Headers, as_user

pytestmark = pytest.mark.integration

D = Decimal


async def board(client: AsyncClient, headers: Headers) -> dict[str, Any]:
    got = await client.get(f"{API}/dashboard", headers=headers)
    assert got.status_code == 200, got.text
    return dict(got.json())


def todo(body: dict[str, Any]) -> dict[str, int]:
    return {x["key"]: x["count"] for x in body["todo"]}


async def test_money_and_trend(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    pastor = await as_user(client, make_user, "PASTOR")
    # A Sabbath of the last few months: in the 12-month trend.
    today = church_today()
    sabbath = week_ending(today) - timedelta(weeks=random.randint(5, 30))  # noqa: S311
    before = await board(client, pastor)
    money = before["money"]
    assert [p["period"] for p in money["periods"]] == ["week", "month", "year"]
    week = money["periods"][0]
    assert week["last"] == week_ending(today).isoformat()
    trend = money["trend"]
    assert len(trend) == 12
    assert (trend[-1]["year"], trend[-1]["month"]) == (today.year, today.month)
    assert D(money["periods"][1]["local"]) == D(trend[-1]["local"])

    await checked_batch(client, deacon, treasurer, sabbath, "10000")  # 5,800 / 4,200
    after = (await board(client, pastor))["money"]["trend"]
    i = next(
        n for n, m in enumerate(trend) if (m["year"], m["month"]) == (sabbath.year, sabbath.month)
    )
    assert D(after[i]["conference"]) - D(trend[i]["conference"]) == D(5800)
    assert D(after[i]["local"]) - D(trend[i]["local"]) == D(4200)


async def test_todo_by_permission(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    saturday = week_ending(church_today()) - timedelta(weeks=random.randint(40, 300))  # noqa: S311
    before = todo(await board(client, treasurer))
    await checked_batch(client, deacon, treasurer, saturday, "100", post=False)
    after = todo(await board(client, treasurer))
    assert after["batches_post"] - before["batches_post"] == 1
    assert "vouchers_post" in after
    assert "split_proposals" not in after  # the treasurer proposes, the pastor decides

    pastor = todo(await board(client, await as_user(client, make_user, "PASTOR")))
    assert {"requests", "vouchers_approve", "budgets_approve"} <= set(pastor)
    assert "batches_post" not in pastor


async def test_who_sees_what(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await board(client, await as_user(client, make_user, "CLERK"))
    assert clerk["money"] is None
    assert clerk["membership"]["active"] >= 0
    leader = await board(client, await as_user(client, make_user, ("DEPT_LEADER", 6)))
    assert (leader["money"], leader["membership"]) == (None, None)
    assert [x["key"] for x in leader["todo"]] == ["requests"]
    assert (await client.get(f"{API}/dashboard")).status_code == 401
