from httpx import AsyncClient
import pytest

from src.application.use_cases._shared.household_clock import household_date
from tests.fixtures.monarch import monarch_csv
from tests.integration.conftest import Couple, login_as_bob, upload_csv

SHARED_CSV_ALICE = monarch_csv(
    '2026-01-15,Grocery Store,Groceries,Chase,GROCERY STORE,,"-100.00",shared\n'
    '2026-01-16,Restaurant,Restaurants & Bars,Amex,RESTAURANT,,"-60.00","shared,s70"\n'
    '2026-02-10,Coffee Shop,Coffee,Chase,COFFEE SHOP,,"-20.00",shared\n'
)

SHARED_CSV_BOB = monarch_csv(
    '2026-01-20,Gas Station,Gas,Chase,GAS STATION,,"-40.00",shared\n'
)


async def test_dashboard_with_data(client: AsyncClient, couple: Couple) -> None:

    await upload_csv(client, SHARED_CSV_ALICE, couple.alice)
    bob_cookies = await login_as_bob(client)
    await upload_csv(client, SHARED_CSV_BOB, bob_cookies)

    response = await client.get(
        "/api/v1/dashboard?year=2026&month=1", auth=couple.alice
    )
    assert response.status_code == 200

    data = response.json()
    assert data["current_month_year"] == 2026
    assert data["current_month_month"] == 1
    assert data["current_month_transaction_count"] == 3
    assert data["household_spending_month"] == pytest.approx(200.0)
    assert len(data["upload_statuses"]) == 2
    assert all(s["has_uploaded"] for s in data["upload_statuses"])

    response = await client.get(
        "/api/v1/dashboard?year=2026&month=2", auth=couple.alice
    )
    data = response.json()
    assert [m["month"] for m in data["month_history"]] == [2, 1]
    assert data["household_spending_ytd"] == pytest.approx(220.0)

    response = await client.get("/api/v1/dashboard", auth=couple.alice)
    assert response.json()["current_month_year"] == household_date().year
