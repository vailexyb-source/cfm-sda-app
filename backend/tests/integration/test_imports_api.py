"""Importing Hazina workbooks (step 29, BR-ADM-04, Database Design §9).

The workbooks are built by tests/hazina.py with made-up givers; members and households
are new for each run, and receipt numbers are random, so runs do not collide.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from tests.hazina import Giver, WeekBlock, hazina
from tests.integration.conftest import MakeUser
from tests.integration.test_members_api import new_member, unique
from tests.integration.test_receipts_api import Headers, as_user, number, past_saturday

pytestmark = pytest.mark.integration

API = "/api/v1"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def upload(client: AsyncClient, headers: Headers, data: bytes) -> Any:
    return await client.post(
        f"{API}/imports/hazina",
        params={"file_name": "HAZINA majaribio.xlsx"},
        content=data,
        headers={**headers, "content-type": XLSX},
    )


def codes(problems: list[dict[str, Any]], *, blocking: bool) -> set[str]:
    return {p["code"] for p in problems if p["blocking"] is blocking}


async def test_a_workbook_is_reviewed_then_imported_as_draft_batches(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    checker = await as_user(client, make_user, "TREASURER")
    clerk = await as_user(client, make_user, "CLERK")
    exact = await new_member(client, clerk)
    misspelt = await new_member(client, clerk)
    family = await client.post(
        f"{API}/households", json={"name": f"Familia ya {unique('Mfano')}"}, headers=clerk
    )
    assert family.status_code == 201, family.text
    household = family.json()

    sabbath = past_saturday()
    tuesday = past_saturday() + timedelta(days=3)
    numbers = [number() for _ in range(5)]
    exact_name = f"{exact['first_name']} {exact['last_name']}".upper()
    typo_name = f"{misspelt['first_name']} {misspelt['last_name'][:-1]}"
    data = hazina(
        (
            "JANUARY",
            [
                WeekBlock(
                    sabbath,
                    [
                        Giver("SHEMASI MKUU", numbers[0], {"SADAKA_PAMOJA": 10000}),
                        Giver(exact_name, numbers[1], {"ZAKA": 5000, "MAJENGO": 2000}),
                        Giver(typo_name, numbers[2], {"ZAKA": 3000}),
                        Giver(household["name"].upper(), numbers[3], {"KWAYA": 1500}),
                    ],
                    typed_totals={"ZAKA": 9000},  # P4: the workbook says 9000, rows say 8000
                ),
                WeekBlock(
                    tuesday.strftime("%d/%m/%Y"),
                    [Giver("Mgeni Majaribio", numbers[4], {"ZAKA": 700})],
                ),
                WeekBlock(
                    date.today() + timedelta(days=30),
                    [Giver("Mgeni Mwingine", None, {"ZAKA": 100})],
                ),
            ],
        )
    )

    staged = await upload(client, treasurer, data)
    assert staged.status_code == 201, staged.text
    job = staged.json()
    assert (job["status"], job["weeks"], job["receipts"]) == ("STAGED", 3, 6)
    assert Decimal(job["total"]) == Decimal("22300.00")
    first, second, future = job["weeks_detail"]
    assert (first["week_date"], first["receipts"]) == (sabbath.isoformat(), 4)
    assert second["date_text"] == tuesday.strftime("%d/%m/%Y")
    zaka = next(t for t in first["totals"] if t["code"] == "ZAKA")
    assert (Decimal(zaka["imported"]), Decimal(zaka["workbook"])) == (Decimal(8000), Decimal(9000))

    givers = {g["name"]: g for g in job["givers"]}
    assert givers["SHEMASI MKUU"]["choice"]["giver_type"] == "ANONYMOUS"
    assert givers[exact_name]["choice"] == {
        "giver_type": "MEMBER",
        "member_id": exact["id"],
        "household_id": None,
    }
    assert givers[exact_name]["automatic"] is True
    assert givers[household["name"].upper()]["choice"]["household_id"] == household["id"]
    typo = givers[typo_name]
    assert typo["choice"]["giver_type"] == "VISITOR"  # a near match is only suggested
    assert misspelt["id"] in [s["id"] for s in typo["suggestions"] if s["giver_type"] == "MEMBER"]

    problems = job["problems"]
    assert codes(problems, blocking=True) == {"BATCH_DATE_IN_FUTURE"}
    assert {"NOT_A_SABBATH", "TOTALS_DIFFER"} <= codes(problems, blocking=False)

    refused = await client.post(f"{API}/imports/{job['id']}/commit", headers=treasurer)
    assert refused.status_code == 422, refused.text
    assert refused.json()["code"] == "IMPORT_HAS_PROBLEMS"

    nobody = await client.patch(
        f"{API}/imports/{job['id']}",
        json={
            "givers": [
                {"key": typo["key"], "choice": {"giver_type": "MEMBER", "member_id": 999999999}}
            ]
        },
        headers=treasurer,
    )
    assert nobody.status_code == 422, nobody.text
    assert nobody.json()["code"] == "GIVER_REQUIRED"
    searched = await new_member(client, clerk)  # found by searching, not suggested
    picked = await client.patch(
        f"{API}/imports/{job['id']}",
        json={
            "givers": [
                {
                    "key": givers["Mgeni Majaribio"]["key"],
                    "choice": {"giver_type": "MEMBER", "member_id": searched["id"]},
                }
            ]
        },
        headers=treasurer,
    )
    assert picked.status_code == 200, picked.text
    [visitor] = [g for g in picked.json()["givers"] if g["name"] == "Mgeni Majaribio"]
    assert visitor["suggestions"][-1]["id"] == searched["id"]
    assert visitor["automatic"] is False
    changed = await client.patch(
        f"{API}/imports/{job['id']}",
        json={
            "weeks": [{"key": future["key"], "include": False}],
            "givers": [
                {
                    "key": typo["key"],
                    "choice": {"giver_type": "MEMBER", "member_id": misspelt["id"]},
                }
            ],
        },
        headers=treasurer,
    )
    assert changed.status_code == 200, changed.text
    reviewed = changed.json()
    assert codes(reviewed["problems"], blocking=True) == set()
    assert (reviewed["weeks"], reviewed["receipts"]) == (2, 5)

    committed = await client.post(f"{API}/imports/{job['id']}/commit", headers=treasurer)
    assert committed.status_code == 200, committed.text
    done = committed.json()
    assert done["status"] == "COMMITTED" and len(done["batch_ids"]) == 2
    assert done["weeks_detail"] == [] and done["givers"] == []  # the read workbook is cleared

    batch = (await client.get(f"{API}/batches/{done['batch_ids'][0]}", headers=treasurer)).json()
    assert (batch["batch_type"], batch["status"]) == ("IMPORT", "DRAFT")
    assert batch["week_ending_date"] == sabbath.isoformat()
    assert Decimal(batch["cash_counted"]) == Decimal("21500.00")
    receipts = {r["receipt_no"]: r for r in batch["receipts"]}
    assert receipts[numbers[0]]["giver_type"] == "ANONYMOUS"
    assert receipts[numbers[0]]["giver_name"] == "SHEMASI MKUU"
    assert Decimal(receipts[numbers[0]]["conference_total"]) == Decimal("5800.00")  # 58%
    assert receipts[numbers[1]]["member_id"] == exact["id"]
    assert receipts[numbers[2]]["member_id"] == misspelt["id"]
    assert receipts[numbers[3]]["household_id"] == household["id"]
    second_batch = (
        await client.get(f"{API}/batches/{done['batch_ids'][1]}", headers=treasurer)
    ).json()
    assert second_batch["week_ending_date"] == tuesday.isoformat()
    assert second_batch["receipts"][0]["member_id"] == searched["id"]

    # An import is checked by a second person like any other week.
    for step, who in (("submit", treasurer), ("verify", checker), ("post", checker)):
        moved = await client.post(f"{API}/batches/{batch['id']}/{step}", json={}, headers=who)
        assert moved.status_code == 200, moved.text

    # The same workbook again: its receipt numbers are in the books now.
    again = await upload(client, treasurer, data)
    assert again.status_code == 201, again.text
    repeat = again.json()
    assert "RECEIPT_NO_TAKEN" in codes(repeat["problems"], blocking=True)
    assert "ALREADY_IMPORTED" in codes(repeat["problems"], blocking=False)
    dropped = await client.post(f"{API}/imports/{repeat['id']}/discard", headers=treasurer)
    assert dropped.status_code == 200, dropped.text
    assert dropped.json()["status"] == "DISCARDED"
    late = await client.post(f"{API}/imports/{repeat['id']}/commit", headers=treasurer)
    assert late.status_code == 409, late.text

    listed = (await client.get(f"{API}/imports", headers=treasurer)).json()["items"]
    assert {job["id"], repeat["id"]} <= {i["id"] for i in listed}


async def test_only_those_who_see_giving_may_import(
    client: AsyncClient, make_user: MakeUser
) -> None:
    data = hazina(("JANUARY", [WeekBlock(past_saturday(), [Giver("A B", number(), {"ZAKA": 1})])]))
    for role in ("ADMIN", "CLERK", "PASTOR"):  # ADMIN may import but not see giving
        headers = await as_user(client, make_user, role)
        response = await upload(client, headers, data)
        assert response.status_code == 403, (role, response.text)
        assert (await client.get(f"{API}/imports", headers=headers)).status_code == 403


async def test_a_file_that_is_not_a_workbook_is_refused(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    response = await upload(client, treasurer, b"jina,zaka\nAsha,1000\n")
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "IMPORT_NOT_XLSX"
    unknown = await client.patch(f"{API}/imports/999999999", json={"weeks": []}, headers=treasurer)
    assert unknown.status_code == 404
