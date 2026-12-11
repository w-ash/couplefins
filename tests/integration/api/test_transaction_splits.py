from httpx import AsyncClient

from tests.fixtures.monarch import monarch_csv
from tests.integration.api._joint import (
    january,
    mark_joint,
    upload_joint_exports,
)
from tests.integration.conftest import CookieAuth, Couple, upload_csv

SHARED_CSV = monarch_csv(
    '2026-01-15,Restaurant,Restaurants & Bars,Chase,RESTAURANT,,"-80.00","shared,s50"\n'
    '2026-01-16,Grocery Store,Groceries,Chase,GROCERY,,"-60.00",shared\n'
)


async def _setup_transactions(
    client: AsyncClient, couple: Couple
) -> tuple[str, list[dict], CookieAuth]:
    """Upload CSV and return (person_id, transactions, cookies)."""
    cookies, alice_id = couple.alice, couple.alice_id
    await upload_csv(client, SHARED_CSV, cookies)

    resp = await client.get("/api/v1/reconciliation?year=2026&month=1", auth=cookies)
    assert resp.status_code == 200
    txs = resp.json()["transactions"]
    assert len(txs) == 2
    return alice_id, txs, cookies


async def test_update_single_split(client: AsyncClient, couple: Couple) -> None:
    _, txs, cookies = await _setup_transactions(client, couple)
    tx_id = txs[0]["id"]

    response = await client.patch(
        "/api/v1/transactions/splits",
        json={"splits": [{"transaction_id": tx_id, "payer_percentage": 70}]},
        auth=cookies,
    )
    assert response.status_code == 200
    assert response.json()["updated_count"] == 1

    # Verify the change persisted
    resp = await client.get("/api/v1/reconciliation?year=2026&month=1", auth=cookies)
    updated_tx = next(t for t in resp.json()["transactions"] if t["id"] == tx_id)
    assert updated_tx["payer_percentage"] == 70


async def test_update_bulk_splits(client: AsyncClient, couple: Couple) -> None:
    _, txs, cookies = await _setup_transactions(client, couple)

    response = await client.patch(
        "/api/v1/transactions/splits",
        json={
            "splits": [
                {"transaction_id": txs[0]["id"], "payer_percentage": 60},
                {"transaction_id": txs[1]["id"], "payer_percentage": 80},
            ]
        },
        auth=cookies,
    )
    assert response.status_code == 200
    assert response.json()["updated_count"] == 2


async def test_update_split_on_finalized_month_returns_409(
    client: AsyncClient,
    couple: Couple,
) -> None:
    _, txs, cookies = await _setup_transactions(client, couple)

    await client.post(
        "/api/v1/reconciliation/finalize",
        json={"year": 2026, "month": 1},
        auth=cookies,
    )

    response = await client.patch(
        "/api/v1/transactions/splits",
        json={"splits": [{"transaction_id": txs[0]["id"], "payer_percentage": 70}]},
        auth=cookies,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PERIOD_FINALIZED"


async def test_update_split_missing_transaction_returns_404(
    client: AsyncClient,
    couple: Couple,
) -> None:
    _, _, cookies = await _setup_transactions(client, couple)
    response = await client.patch(
        "/api/v1/transactions/splits",
        json={
            "splits": [
                {
                    "transaction_id": "00000000-0000-0000-0000-000000000000",
                    "payer_percentage": 70,
                }
            ]
        },
        auth=cookies,
    )
    assert response.status_code == 404


async def test_update_split_invalid_percentage_returns_422(
    client: AsyncClient,
    couple: Couple,
) -> None:
    _, _, cookies = await _setup_transactions(client, couple)
    response = await client.patch(
        "/api/v1/transactions/splits",
        json={
            "splits": [
                {
                    "transaction_id": "00000000-0000-0000-0000-000000000000",
                    "payer_percentage": 150,
                }
            ]
        },
        auth=cookies,
    )
    assert response.status_code == 422


async def test_update_split_empty_list_returns_422(
    client: AsyncClient,
    couple: Couple,
) -> None:
    _, _, cookies = await _setup_transactions(client, couple)
    response = await client.patch(
        "/api/v1/transactions/splits",
        json={"splits": []},
        auth=cookies,
    )
    assert response.status_code == 422


async def test_settlement_updates_after_split_change(
    client: AsyncClient, couple: Couple
) -> None:
    """Changing a split should affect the reconciliation settlement."""
    _, txs, cookies = await _setup_transactions(client, couple)

    resp_before = await client.get(
        "/api/v1/reconciliation?year=2026&month=1", auth=cookies
    )
    settlement_before = resp_before.json()["settlement"]

    # Change the restaurant from 50/50 to 100/0 (payer covers everything)
    restaurant_tx = next(t for t in txs if t["merchant"] == "Restaurant")
    await client.patch(
        "/api/v1/transactions/splits",
        json={
            "splits": [{"transaction_id": restaurant_tx["id"], "payer_percentage": 100}]
        },
        auth=cookies,
    )

    resp_after = await client.get(
        "/api/v1/reconciliation?year=2026&month=1", auth=cookies
    )
    settlement_after = resp_after.json()["settlement"]

    # Settlement should have changed
    assert settlement_before["amount"] != settlement_after["amount"]


async def test_split_route_rejects_a_joint_row(
    client: AsyncClient, couple: Couple
) -> None:
    """US-JOINT-1: a joint row has no payer split to edit."""
    await upload_joint_exports(client, couple)
    await mark_joint(client, couple.alice)
    recon = await january(client, couple.alice)
    joint = next(tx["id"] for tx in recon["transactions"] if tx["is_joint"])

    response = await client.patch(
        "/api/v1/transactions/splits",
        json={"splits": [{"transaction_id": joint, "payer_percentage": 50}]},
        auth=couple.alice,
    )

    assert response.status_code == 422
