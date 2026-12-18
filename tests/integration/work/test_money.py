"""v1.17.7: the plan model's push, the area view, cost lines on items, area tags."""

from pathlib import Path
from typing import Any

from httpx import AsyncClient
import pytest

from tests.integration.api._joint import january
from tests.integration.api._tokens import Bearer, create_token
from tests.integration.api.test_uploads import VALID_CSV
from tests.integration.conftest import Couple, upload_csv
from tests.integration.work._work import WorkApi

PUSH = "/api/ext/v1/money/snapshots"


def _push(as_of: str = "2026-12-01", **lines: Any) -> dict[str, Any]:
    return {
        "as_of": as_of,
        "areas": [
            {"area_key": "yard", "name": "Yard", "budget": "10000.00", "committed": "2500.50",
             "forecast": "10700.00", "spent": None},
            {"area_key": "kitchen", "name": "Kitchen", "budget": "50000", "committed": "0",
             "forecast": "48000", "spent": None},
        ],
        "lines": lines.get("lines", []),
    }  # fmt: skip


async def _ownership(work: WorkApi, path: str) -> Any:
    """``/api/v1/ownership{path}`` as Alice."""
    response = await work.client.get(f"/api/v1/ownership{path}", auth=work.auth)
    assert response.status_code == 200, response.text
    return response.json()


async def _pusher(work: WorkApi) -> Bearer:
    """The sync job's token, which pushes the plan model's figures."""
    _, bearer = await create_token(
        work.client, work.auth, name="money", role="sync", expires="365d"
    )
    return bearer


async def test_push_is_stored_and_echoed(work: WorkApi) -> None:
    bearer = await _pusher(work)
    work.client.cookies.clear()
    reply = await work.client.put(PUSH, json=_push(), auth=bearer)
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["as_of"] == "2026-12-01"
    assert body["areas"][0] == {
        "area_key": "yard", "name": "Yard", "budget": "10000.00", "committed": "2500.50",
        "forecast": "10700.00", "spent": None,
    }  # fmt: skip
    kitchen = body["areas"][1]
    assert (kitchen["budget"], kitchen["committed"]) == ("50000.00", "0.00")
    assert body["unmatched"] == []


async def test_push_token_never_reaches_api_v1(work: WorkApi) -> None:
    bearer = await _pusher(work)
    work.client.cookies.clear()
    assert (
        await work.client.get("/api/v1/ownership/areas", auth=bearer)
    ).status_code == 401


async def test_other_tokens_and_a_session_are_refused_on_the_push(
    work: WorkApi,
) -> None:
    _, agent = await create_token(
        work.client,
        work.auth,
        name="agent",
        role="agent-write",
        for_person_id=work.alice_id,
    )
    assert (
        await work.client.put(PUSH, json=_push(), auth=work.auth)
    ).status_code == 401
    work.client.cookies.clear()
    assert (await work.client.put(PUSH, json=_push(), auth=agent)).status_code == 403


async def test_each_dates_snapshot_is_kept_and_the_newest_is_shown(
    work: WorkApi,
) -> None:
    bearer = await _pusher(work)
    await work.client.put(PUSH, json=_push("2026-11-01"), auth=bearer)
    later = _push("2026-12-01")
    later["areas"][0]["forecast"] = "11500.00"
    await work.client.put(PUSH, json=later, auth=bearer)
    view = await _ownership(work, "/areas")
    assert view["as_of"] == "2026-12-01"
    yard = next(a for a in view["areas"] if a["area_key"] == "yard")
    assert (yard["budget"], yard["committed"], yard["forecast"]) == (
        "10000.00",
        "2500.50",
        "11500.00",
    )
    assert not any("capital" in k for a in view["areas"] for k in a)
    from src.application.runner import execute_use_case

    async def count(uow: Any) -> int:
        from sqlalchemy import text

        async with uow:
            rows = await uow._session.execute(
                text("SELECT count(DISTINCT as_of) FROM area_snapshots")
            )
            return int(rows.scalar_one())

    assert await execute_use_case(count) == 2


async def test_a_line_with_no_area_or_two_is_refused(work: WorkApi) -> None:
    bearer = await _pusher(work)
    no_area = _push(lines=[{"line_key": "L1", "area_key": "", "label": "Shed"}])
    two = _push(
        lines=[{"line_key": "L1", "area_key": ["yard", "kitchen"], "label": "Shed"}]
    )
    unknown = _push(lines=[{"line_key": "L1", "area_key": "attic", "label": "Shed"}])
    for body in (no_area, two, unknown):
        response = await work.client.put(PUSH, json=body, auth=bearer)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_lines_resolve_by_ref_or_former_id_and_sum_per_option(
    work: WorkApi,
) -> None:
    project = await work.create("project", "Shed")
    decision = await work.create("decision", "Which base", project)
    gravel = await work.create("option", "Gravel", decision)
    slab = await work.create("option", "Slab", decision)
    gravel_ref = await work.ref(gravel)
    bearer = await _pusher(work)
    lines = [
        {"line_key": "L1", "area_key": "yard", "label": "Gravel", "item_ref": gravel_ref,
         "low": "500", "high": "1000", "forecast": "800"},
        {"line_key": "L2", "area_key": "yard", "label": "Edging", "item_ref": gravel_ref,
         "low": "100", "high": "200", "forecast": "150"},
        {"line_key": "L3", "area_key": "yard", "label": "Slab", "item_ref": "OLD-9",
         "low": "1500", "high": "3000"},
    ]  # fmt: skip
    reply = await work.client.put(PUSH, json=_push(lines=lines), auth=bearer)
    assert reply.json()["unmatched"] == ["L3"]
    view = await _ownership(work, f"/items/{decision}/cost-lines")
    assert view["as_of"] == "2026-12-01"
    [group] = view["groups"]
    assert group["title"] == "Gravel"
    assert [x["line_key"] for x in group["lines"]] == ["L1", "L2"]
    assert (group["low"], group["high"], group["forecast"]) == (
        "600.00",
        "1200.00",
        "950.00",
    )
    # Dropping the option keeps its lines, marked.
    await work.choose(decision, slab)
    after = await _ownership(work, f"/items/{decision}/cost-lines")
    assert after["groups"][0]["dropped"] is True


def test_the_area_view_reads_no_capital_accounts() -> None:
    from src.application.use_cases.money import snapshots

    source = Path(snapshots.__file__).read_text(encoding="utf-8")
    assert "capital" not in source.lower()


async def test_one_area_tag_per_row(client: AsyncClient, couple: Couple) -> None:

    await upload_csv(client, VALID_CSV, couple.alice)
    [grocery] = (await january(client, couple.alice))["transactions"]

    def tag(*tags: str) -> dict[str, Any]:
        return {"transaction_ids": [grocery["id"]], "action": "add", "tags": list(tags)}

    ok = await client.post(
        "/api/v1/transactions/bulk-tags", json=tag("area:yard"), auth=couple.alice
    )
    assert ok.status_code == 200, ok.text
    second = await client.post(
        "/api/v1/transactions/bulk-tags", json=tag("area:kitchen"), auth=couple.alice
    )
    assert second.status_code == 422
    await upload_csv(client, VALID_CSV, couple.alice)
    [grocery] = (await january(client, couple.alice))["transactions"]
    assert "area:yard" in grocery["tags"]


async def test_trend_points_equal_the_dated_snapshots(work: WorkApi) -> None:
    bearer = await _pusher(work)
    await work.client.put(PUSH, json=_push("2026-11-01"), auth=bearer)
    later = _push("2026-12-01")
    later["areas"][0]["forecast"] = "10700.00"
    await work.client.put(PUSH, json=later, auth=bearer)
    trends = {t["area_key"]: t for t in await _ownership(work, "/areas/trends")}
    yard = trends["yard"]["points"]
    assert [p["as_of"] for p in yard] == ["2026-11-01", "2026-12-01"]
    assert yard[1]["forecast"] == "10700.00"
    assert yard[1]["band"] == "over"


async def test_items_carry_their_first_dates_as_baseline(work: WorkApi) -> None:
    project = await work.create("project", "Shed")
    task = await work.create("task", "Pour the slab", project)
    await work.set_date(task, "finish", "2027-01-10")
    await work.set_date(task, "finish", "2027-01-24")
    item = (await work.items())[task]
    assert item["baseline_finish"] == "2027-01-10"
    assert [d["value"] for d in item["dates"] if d["kind"] == "finish"] == [
        "2027-01-24"
    ]


@pytest.mark.parametrize(
    "figure",
    ["1E+1000000", "Infinity", "NaN", "12.345", "1000000000000", "-1000000000000"],
)
async def test_a_figure_that_is_not_money_is_refused(
    work: WorkApi, figure: str
) -> None:
    bearer = await _pusher(work)
    work.client.cookies.clear()
    body = _push(lines=[{"line_key": "L1", "area_key": "yard", "label": "Shed"}])
    for target in (body["areas"][0], body["lines"][0]):
        response = await work.client.put(
            PUSH, json=body | _with(body, target, figure), auth=bearer
        )
        assert response.status_code == 422, response.text
        error = response.json()["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert ".0.committed: " in error["message"]


def _with(body: dict[str, Any], target: dict[str, Any], figure: str) -> dict[str, Any]:
    """`body`'s areas and lines, with `target`'s committed set to `figure`."""
    return {
        kind: [{**x, "committed": figure} if x is target else x for x in body[kind]]
        for kind in ("areas", "lines")
    }


async def test_the_largest_figure_round_trips(work: WorkApi) -> None:
    bearer = await _pusher(work)
    work.client.cookies.clear()
    body = _push()
    body["areas"][0] |= {"budget": "999999999999.99", "committed": "500"}
    reply = await work.client.put(PUSH, json=body, auth=bearer)
    assert reply.status_code == 200, reply.text
    yard = reply.json()["areas"][0]
    assert (yard["budget"], yard["committed"]) == ("999999999999.99", "500.00")


async def test_an_areas_open_work_leaves_out_settled_decisions(work: WorkApi) -> None:
    bearer = await _pusher(work)
    await work.client.put(PUSH, json=_push(), auth=bearer)
    yard = await work.create("project", "Yard", area_key="yard")
    await work.create("task", "Rake the leaves", yard)
    mow = await work.create("task", "Mow", yard)
    done = await work.client.patch(
        f"/api/v1/work/items/{mow}",
        json={"changes": {"status": "done"}, "why": "Mowed"},
        auth=work.auth,
    )
    assert done.status_code == 200, done.text
    await work.create("task", "Maybe a pond", yard, status="proposed")
    gate = await work.create("decision", "Gate wood", yard, pick="one")
    oak = await work.create("option", "Oak", gate)
    await work.create("option", "Pine", gate)
    assert (await work.choose(gate, oak)).status_code == 200
    view = await _ownership(work, "/areas")
    counts = {a["area_key"]: a["open_items"] for a in view["areas"]}
    # The project and its open task; the settled decision and its options are not open.
    assert counts == {"yard": 2, "kitchen": 0}
