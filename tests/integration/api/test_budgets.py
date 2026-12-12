from datetime import UTC, datetime

from httpx import AsyncClient
import pytest

from tests.fixtures.monarch import monarch_csv
from tests.integration.conftest import CookieAuth, Couple, upload_csv


async def _get_group_id(client: AsyncClient, name: str, auth: CookieAuth) -> str:
    """Look up a seeded category group by name."""
    resp = await client.get("/api/v1/category-groups", auth=auth)
    return next(g["id"] for g in resp.json() if g["name"] == name)


async def test_budget_overview_empty(client: AsyncClient, couple: Couple) -> None:
    response = await client.get(
        "/api/v1/budgets/overview?year=2026&month=1", auth=couple.alice
    )
    assert response.status_code == 200
    data = response.json()
    assert data["year"] == 2026
    assert data["month"] == 1
    assert all(s["monthly_budget"] is None for s in data["group_statuses"])
    assert all(s["monthly_spent"] == pytest.approx(0.0) for s in data["group_statuses"])
    assert data["budgets"] == []


async def test_create_budget(client: AsyncClient, couple: Couple) -> None:
    group_id = await _get_group_id(client, "Food & Dining", couple.alice)

    response = await client.post(
        "/api/v1/budgets",
        json={
            "group_id": group_id,
            "monthly_amount": 500.0,
            "year": 2026,
            "month": 1,
        },
        auth=couple.alice,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["group_id"] == group_id
    assert data["monthly_amount"] == pytest.approx(500.0)
    assert data["year"] == 2026
    assert data["month"] == 1
    assert "id" in data


async def test_update_budget(client: AsyncClient, couple: Couple) -> None:
    group_id = await _get_group_id(client, "Housing", couple.alice)

    create_resp = await client.post(
        "/api/v1/budgets",
        json={
            "group_id": group_id,
            "monthly_amount": 500.0,
            "year": 2026,
            "month": 1,
        },
        auth=couple.alice,
    )
    budget_id = create_resp.json()["id"]

    response = await client.put(
        f"/api/v1/budgets/{budget_id}",
        json={"monthly_amount": 600.0},
        auth=couple.alice,
    )
    assert response.status_code == 200
    assert response.json()["monthly_amount"] == pytest.approx(600.0)


async def test_delete_budget(client: AsyncClient, couple: Couple) -> None:
    group_id = await _get_group_id(client, "Shopping", couple.alice)

    create_resp = await client.post(
        "/api/v1/budgets",
        json={
            "group_id": group_id,
            "monthly_amount": 300.0,
            "year": 2026,
            "month": 1,
        },
        auth=couple.alice,
    )
    budget_id = create_resp.json()["id"]

    response = await client.delete(f"/api/v1/budgets/{budget_id}", auth=couple.alice)
    assert response.status_code == 204


async def test_delete_nonexistent_budget_returns_404(
    client: AsyncClient, couple: Couple
) -> None:
    fake_id = "00000000-0000-0000-0000-000000000000"
    response = await client.delete(f"/api/v1/budgets/{fake_id}", auth=couple.alice)
    assert response.status_code == 404


async def test_list_budgets(client: AsyncClient, couple: Couple) -> None:
    group_id = await _get_group_id(client, "Health & Wellness", couple.alice)

    await client.post(
        "/api/v1/budgets",
        json={
            "group_id": group_id,
            "monthly_amount": 200.0,
            "year": 2026,
            "month": 1,
        },
        auth=couple.alice,
    )

    response = await client.get("/api/v1/budgets", auth=couple.alice)
    assert response.status_code == 200
    budgets = response.json()
    assert len(budgets) >= 1
    assert any(b["group_id"] == group_id for b in budgets)


async def test_overview_with_budget_and_spending(
    client: AsyncClient, couple: Couple
) -> None:
    group_id = await _get_group_id(client, "Food & Dining", couple.alice)

    await client.post(
        "/api/v1/budgets",
        json={
            "group_id": group_id,
            "monthly_amount": 500.0,
            "year": 2026,
            "month": 1,
        },
        auth=couple.alice,
    )

    csv = monarch_csv(
        "2026-01-15,Restaurant,Restaurants & Bars,Chase,,,-50.00,shared\n"
    )
    await upload_csv(client, csv, couple.alice)

    response = await client.get(
        "/api/v1/budgets/overview?year=2026&month=1", auth=couple.alice
    )
    assert response.status_code == 200
    data = response.json()

    budgeted = [s for s in data["group_statuses"] if s["monthly_budget"] is not None]
    assert len(budgeted) >= 1

    food_status = next(s for s in budgeted if s["group_name"] == "Food & Dining")
    assert food_status["monthly_spent"] == pytest.approx(50.0)
    assert food_status["monthly_budget"] == pytest.approx(500.0)
    assert food_status["monthly_health"] == "on_track"
    assert [c["category"] for c in food_status["ytd_categories"]] == [
        "Restaurants & Bars"
    ]


async def test_overview_surfaces_uncategorized_row(
    client: AsyncClient, couple: Couple
) -> None:
    """A brand-new category (auto-created with group_id=None on upload) gets
    its own Uncategorized status instead of vanishing from every total."""

    csv = monarch_csv(
        "2026-01-15,Mystery Shop,Totally New Category,Chase,,,-40.00,shared\n"
    )
    await upload_csv(client, csv, couple.alice)

    response = await client.get(
        "/api/v1/budgets/overview?year=2026&month=1", auth=couple.alice
    )
    assert response.status_code == 200
    data = response.json()

    uncategorized = next(
        s for s in data["group_statuses"] if s["group_name"] == "Uncategorized"
    )
    assert uncategorized["group_id"] is None
    assert uncategorized["monthly_budget"] is None
    assert uncategorized["monthly_spent"] == pytest.approx(40.0)
    assert data["spending_drift"] is None


async def test_create_personal_budget(client: AsyncClient, couple: Couple) -> None:
    group_id = await _get_group_id(client, "Food & Dining", couple.alice)

    response = await client.post(
        "/api/v1/budgets",
        json={
            "group_id": group_id,
            "monthly_amount": 300.0,
            "year": 2026,
            "month": 1,
            "is_personal": True,
        },
        auth=couple.alice,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["person_id"] is not None
    assert data["monthly_amount"] == pytest.approx(300.0)


async def test_personal_budget_overview(client: AsyncClient, couple: Couple) -> None:
    alice_id = couple.alice_id
    group_id = await _get_group_id(client, "Food & Dining", couple.alice)

    # Create personal budget for Alice
    await client.post(
        "/api/v1/budgets",
        json={
            "group_id": group_id,
            "monthly_amount": 400.0,
            "year": 2026,
            "month": 1,
            "is_personal": True,
        },
        auth=couple.alice,
    )

    # Upload shared transaction (Alice pays $100 shared 50/50)
    csv = monarch_csv(
        "2026-01-15,Restaurant,Restaurants & Bars,Chase,,,-100.00,shared\n"
    )
    await upload_csv(client, csv, couple.alice)

    response = await client.get(
        f"/api/v1/budgets/overview?year=2026&month=1&scope=personal&person_id={alice_id}",
        auth=couple.alice,
    )
    assert response.status_code == 200
    data = response.json()

    assert len(data["group_statuses"]) >= 1
    food = next(s for s in data["group_statuses"] if s["group_name"] == "Food & Dining")
    # Alice's share of $100 @ 50% = $50
    assert food["household_spending"] == pytest.approx(50.0)
    assert food["personal_spending"] == pytest.approx(0.0)
    assert food["monthly_spent"] == pytest.approx(50.0)
    assert food["monthly_budget"] == pytest.approx(400.0)


async def test_default_scope_reports_household_source_split(
    client: AsyncClient,
    couple: Couple,
) -> None:
    """Household scope: spending is all household rows (no include_personal
    categories are seeded), so the split is (monthly_spent, 0) per group."""
    response = await client.get(
        "/api/v1/budgets/overview?year=2026&month=1", auth=couple.alice
    )
    assert response.status_code == 200
    data = response.json()
    for status in data["group_statuses"]:
        assert status["household_spending"] == pytest.approx(status["monthly_spent"])
        assert status["personal_spending"] == pytest.approx(0.0)


async def test_copy_budgets_end_to_end(client: AsyncClient, couple: Couple) -> None:
    group_id = await _get_group_id(client, "Food & Dining", couple.alice)

    await client.post(
        "/api/v1/budgets",
        json={
            "group_id": group_id,
            "monthly_amount": 500.0,
            "year": 2026,
            "month": 1,
        },
        auth=couple.alice,
    )

    response = await client.post(
        "/api/v1/budgets/copy",
        json={
            "source_year": 2026,
            "source_month": 1,
            "target_year": 2026,
            "target_month": 2,
        },
        auth=couple.alice,
    )
    assert response.status_code == 201
    assert response.json() == {"skipped_count": 0}

    overview = await client.get(
        "/api/v1/budgets/overview?year=2026&month=2", auth=couple.alice
    )
    feb_budgets = overview.json()["budgets"]
    assert len(feb_budgets) == 1
    assert feb_budgets[0]["group_id"] == group_id
    assert feb_budgets[0]["monthly_amount"] == pytest.approx(500.0)


async def test_copy_skips_existing_targets(client: AsyncClient, couple: Couple) -> None:
    group_id = await _get_group_id(client, "Travel & Lifestyle", couple.alice)

    # Create budget in Jan and Feb for same group
    for month in (1, 2):
        await client.post(
            "/api/v1/budgets",
            json={
                "group_id": group_id,
                "monthly_amount": 300.0,
                "year": 2026,
                "month": month,
            },
            auth=couple.alice,
        )

    response = await client.post(
        "/api/v1/budgets/copy",
        json={
            "source_year": 2026,
            "source_month": 1,
            "target_year": 2026,
            "target_month": 2,
        },
        auth=couple.alice,
    )
    assert response.status_code == 201
    assert response.json() == {"skipped_count": 1}
    overview = await client.get(
        "/api/v1/budgets/overview?year=2026&month=2", auth=couple.alice
    )
    assert [b["monthly_amount"] for b in overview.json()["budgets"]] == [300.0]


async def test_copy_to_finalized_month_returns_409(
    client: AsyncClient, couple: Couple
) -> None:

    await client.post(
        "/api/v1/reconciliation/finalize",
        json={"year": 2026, "month": 2},
        auth=couple.alice,
    )

    response = await client.post(
        "/api/v1/budgets/copy",
        json={
            "source_year": 2026,
            "source_month": 1,
            "target_year": 2026,
            "target_month": 2,
        },
        auth=couple.alice,
    )
    assert response.status_code == 409


async def test_overview_includes_copyable_source(
    client: AsyncClient, couple: Couple
) -> None:
    group_id = await _get_group_id(client, "Travel & Lifestyle", couple.alice)

    await client.post(
        "/api/v1/budgets",
        json={
            "group_id": group_id,
            "monthly_amount": 200.0,
            "year": 2026,
            "month": 1,
        },
        auth=couple.alice,
    )

    response = await client.get(
        "/api/v1/budgets/overview?year=2026&month=2", auth=couple.alice
    )
    assert response.status_code == 200
    data = response.json()
    assert data["copyable_source"] == {"year": 2026, "month": 1}
    assert data["next_month_has_budgets"] is False
    assert len(data["source_budgets"]) == 1


async def test_budget_on_transfer_group_rejected(
    client: AsyncClient, couple: Couple
) -> None:
    group_id = await _get_group_id(client, "Transfers", couple.alice)

    response = await client.post(
        "/api/v1/budgets",
        json={"group_id": group_id, "monthly_amount": 100.0, "year": 2026, "month": 1},
        auth=couple.alice,
    )
    assert response.status_code == 422
    assert "Only spending groups" in response.text


async def test_overview_has_no_transfer_row(
    client: AsyncClient, couple: Couple
) -> None:
    response = await client.get(
        "/api/v1/budgets/overview?year=2026&month=1", auth=couple.alice
    )
    names = {s["group_name"] for s in response.json()["group_statuses"]}
    assert "Transfer" not in names
    assert "Food & Dining" in names


async def test_overview_defaults_to_the_latest_month_with_spending(
    client: AsyncClient,
    couple: Couple,
) -> None:
    csv = monarch_csv(
        "2026-01-10,Coffee Shop,Coffee Shops,Chase,,,-20.00,shared\n"
        "2026-02-15,Restaurant,Restaurants & Bars,Chase,,,-50.00,shared\n"
    )
    await upload_csv(client, csv, couple.alice)

    response = await client.get("/api/v1/budgets/overview", auth=couple.alice)
    assert response.status_code == 200

    data = response.json()
    assert (data["year"], data["month"]) == (2026, 2)


async def test_overview_with_no_data_defaults_to_today(
    client: AsyncClient, couple: Couple
) -> None:

    response = await client.get("/api/v1/budgets/overview", auth=couple.alice)
    assert response.status_code == 200

    now = datetime.now(UTC)
    data = response.json()
    assert (data["year"], data["month"]) == (now.year, now.month)


@pytest.mark.parametrize(
    "body",
    [
        {"monthly_amount": "0", "year": 2026, "month": 1},
        {"monthly_amount": "10", "year": 2026, "month": 0},
        {"monthly_amount": "10", "year": 10000, "month": 1},
    ],
)
async def test_save_budget_refuses_bounds(
    client: AsyncClient, couple: Couple, body: dict
) -> None:
    group_id = await _get_group_id(client, "Food & Dining", couple.alice)
    response = await client.post(
        "/api/v1/budgets",
        json={"group_id": group_id, **body},
        auth=couple.alice,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("amount", ["1E+1000000", "Infinity", "NaN", "1000000000000"])
async def test_save_budget_refuses_an_amount_that_is_not_money(
    client: AsyncClient, couple: Couple, amount: str
) -> None:
    group_id = await _get_group_id(client, "Food & Dining", couple.alice)
    response = await client.post(
        "/api/v1/budgets",
        json={"group_id": group_id, "monthly_amount": amount, "year": 2026, "month": 1},
        auth=couple.alice,
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["message"].startswith("monthly_amount")


async def test_save_budget_keeps_a_normal_amount(
    client: AsyncClient, couple: Couple
) -> None:
    group_id = await _get_group_id(client, "Food & Dining", couple.alice)
    response = await client.post(
        "/api/v1/budgets",
        json={"group_id": group_id, "monthly_amount": 500, "year": 2026, "month": 1},
        auth=couple.alice,
    )
    assert response.status_code == 201, response.text
    assert response.json()["monthly_amount"] == pytest.approx(500)


async def test_save_budget_rounds_an_amount_to_the_cent(
    client: AsyncClient, couple: Couple
) -> None:
    group_id = await _get_group_id(client, "Food & Dining", couple.alice)
    response = await client.post(
        "/api/v1/budgets",
        json={"group_id": group_id, "monthly_amount": 12.345, "year": 2026, "month": 1},
        auth=couple.alice,
    )
    assert response.status_code == 201, response.text
    assert response.json()["monthly_amount"] == pytest.approx(12.35)


@pytest.mark.parametrize("amount", [0, -5, 0.004])
async def test_a_budget_amount_that_is_not_positive_once_rounded_is_refused(
    client: AsyncClient, couple: Couple, amount: float
) -> None:
    group_id = await _get_group_id(client, "Food & Dining", couple.alice)
    saved = await client.post(
        "/api/v1/budgets",
        json={"group_id": group_id, "monthly_amount": 10, "year": 2026, "month": 1},
        auth=couple.alice,
    )
    save = await client.post(
        "/api/v1/budgets",
        json={"group_id": group_id, "monthly_amount": amount, "year": 2026, "month": 2},
        auth=couple.alice,
    )
    update = await client.put(
        f"/api/v1/budgets/{saved.json()['id']}",
        json={"monthly_amount": amount},
        auth=couple.alice,
    )
    assert (save.status_code, update.status_code) == (422, 422)
