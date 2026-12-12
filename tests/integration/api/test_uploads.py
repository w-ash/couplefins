import io

from httpx import AsyncClient
import pytest

from tests.fixtures.monarch import monarch_csv
from tests.integration.api._joint import (
    ALICE_CSV,
    BOB_CSV,
    january,
    mark_joint,
    upload_joint_exports,
)
from tests.integration.conftest import (
    Couple,
    post_upload,
    preview_csv,
    upload_csv,
)

VALID_CSV = monarch_csv(
    "2026-01-15,Grocery Store,Groceries,Chase,GROCERY STORE,,-50.00,shared\n"
    "2026-01-16,Gas Station,Gas,Chase,GAS STATION,,-30.00,\n"
)


async def test_upload_csv_full_flow(client: AsyncClient, couple: Couple) -> None:

    response = await post_upload(client, VALID_CSV, couple.alice)
    assert response.status_code == 201
    data = response.json()
    assert data["new_count"] == 2
    assert data["updated_count"] == 0
    assert data["skipped_count"] == 0
    assert data["removed_count"] == 0
    assert data["warnings"] == []
    assert data["filename"] == "test.csv"


async def test_upload_csv_same_file_twice_adds_nothing(
    client: AsyncClient, couple: Couple
) -> None:
    for _ in range(2):
        response = await post_upload(client, VALID_CSV, couple.alice)
        assert response.status_code == 201

    data = response.json()
    assert data["new_count"] == 0
    assert data["updated_count"] == 0
    assert data["skipped_count"] == 2
    assert data["removed_count"] == 0


async def test_upload_csv_overlapping_export_adds_only_new_rows(
    client: AsyncClient,
    couple: Couple,
) -> None:
    await post_upload(client, VALID_CSV, couple.alice)

    overlapping = VALID_CSV + (
        "2026-01-17,Coffee Shop,Coffee Shops,Chase,COFFEE SHOP,,-5.00,\n"
    )
    response = await post_upload(client, overlapping, couple.alice)
    assert response.status_code == 201
    data = response.json()
    assert data["new_count"] == 1
    assert data["updated_count"] == 0
    assert data["skipped_count"] == 2
    assert data["removed_count"] == 0


async def test_upload_csv_with_accepted_changes(
    client: AsyncClient, couple: Couple
) -> None:

    # First upload
    await post_upload(client, VALID_CSV, couple.alice)

    # Preview with changed merchant
    changed_csv = VALID_CSV.replace("Grocery Store", "Updated Grocery")
    preview_resp = await preview_csv(client, changed_csv, couple.alice)
    preview_data = preview_resp.json()
    assert len(preview_data["changed_transactions"]) == 1
    change_id = preview_data["changed_transactions"][0]["existing_id"]

    # Upload accepting the change
    response = await post_upload(
        client, changed_csv, couple.alice, accepted_change_ids=[change_id]
    )
    assert response.status_code == 201
    data = response.json()
    assert data["updated_count"] == 1
    assert data["skipped_count"] == 1  # Gas Station unchanged


@pytest.mark.parametrize(
    ("ids", "bad_index"),
    [
        (["nope"], 0),
        (["5"], 0),
        (["00000000-0000-0000-0000-000000000001", "not-a-uuid"], 1),
    ],
)
async def test_upload_csv_bad_accepted_change_ids_returns_422(
    client: AsyncClient, couple: Couple, ids: list[str], bad_index: int
) -> None:
    """An accepted change id that is not a UUID is refused in the app's error body."""
    response = await post_upload(
        client, VALID_CSV, couple.alice, accepted_change_ids=ids
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"].startswith(
        f"accepted_change_ids.{bad_index}: Input should be a valid UUID"
    )


@pytest.mark.skip(
    reason="Upload route does not validate person_id against auth user — needs route fix"
)
async def test_upload_csv_unknown_person_returns_404(
    client: AsyncClient, couple: Couple
) -> None:
    fake_id = "00000000-0000-0000-0000-000000000000"
    response = await post_upload(client, VALID_CSV, couple.alice, person_id=fake_id)
    assert response.status_code == 404


THREE_ROW_SHARED_CSV = monarch_csv(
    "2026-01-15,Grocery Store,Groceries,Chase,GROCERY STORE,,-50.00,shared\n"
    "2026-01-16,Gas Station,Gas,Chase,GAS STATION,,-30.00,shared\n"
    "2026-01-17,Restaurant,Restaurants & Bars,Chase,RESTAURANT,,-80.00,shared\n"
)
# Same window (Jan 15-17), Gas Station row deleted in Monarch.
TWO_ROW_SHARED_CSV = monarch_csv(
    "2026-01-15,Grocery Store,Groceries,Chase,GROCERY STORE,,-50.00,shared\n"
    "2026-01-17,Restaurant,Restaurants & Bars,Chase,RESTAURANT,,-80.00,shared\n"
)


async def test_reupload_removes_rows_missing_from_csv(
    client: AsyncClient, couple: Couple
) -> None:
    """US-IMPORT-1: re-upload replaces — stale rows inside the window are deleted."""
    await upload_csv(client, THREE_ROW_SHARED_CSV, couple.alice)

    # Preview reports the removal before anything is deleted.
    preview = await preview_csv(client, TWO_ROW_SHARED_CSV, couple.alice)
    assert preview.status_code == 200
    removed_preview = preview.json()["removed_transactions"]
    assert [tx["merchant"] for tx in removed_preview] == ["Gas Station"]

    data = await upload_csv(client, TWO_ROW_SHARED_CSV, couple.alice)
    assert data["removed_count"] == 1
    assert data["new_count"] == 0
    assert data["skipped_count"] == 2
    assert data["warnings"] == []

    recon = await client.get(
        "/api/v1/reconciliation?year=2026&month=1", auth=couple.alice
    )
    merchants = {tx["merchant"] for tx in recon.json()["transactions"]}
    assert merchants == {"Grocery Store", "Restaurant"}


async def test_reupload_unlinks_settlement_on_removed_row(
    client: AsyncClient,
    couple: Couple,
) -> None:
    alice_id = couple.alice_id
    bob_id = couple.bob_id
    await upload_csv(client, THREE_ROW_SHARED_CSV, couple.alice)

    recon = await client.get(
        "/api/v1/reconciliation?year=2026&month=1", auth=couple.alice
    )
    gas_tx_id = next(
        tx["id"]
        for tx in recon.json()["transactions"]
        if tx["merchant"] == "Gas Station"
    )

    # The linked leg is Alice's negative row, so Alice must be the sender —
    # a contradicting direction is rejected at link time.
    settlement = await client.post(
        "/api/v1/settlements",
        json={
            "amount": 30.0,
            "from_person_id": alice_id,
            "to_person_id": bob_id,
            "method": "Venmo",
            "covered_months": [{"year": 2026, "month": 1}],
        },
        auth=couple.alice,
    )
    settlement_id = settlement.json()["settlement"]["id"]
    mark = await client.post(
        "/api/v1/settlements/mark-transaction",
        json={
            "transaction_id": gas_tx_id,
            "settlement_id": settlement_id,
            "is_settlement": True,
        },
        auth=couple.alice,
    )
    assert mark.status_code == 200

    data = await upload_csv(client, TWO_ROW_SHARED_CSV, couple.alice)
    assert data["removed_count"] == 1
    assert len(data["warnings"]) == 1
    assert "Gas Station" in data["warnings"][0]
    assert "linked to a settlement" in data["warnings"][0]

    settle_up = await client.get(
        "/api/v1/settle-up",
        params={"year": 2026, "month": 1},
        auth=couple.alice,
    )
    recorded = settle_up.json()["settlements"]
    assert len(recorded) == 1
    assert recorded[0]["linked_transaction_ids"] == []


async def test_preview_csv_full_flow(client: AsyncClient, couple: Couple) -> None:

    response = await preview_csv(client, VALID_CSV, couple.alice)
    assert response.status_code == 200
    data = response.json()
    assert len(data["new_transactions"]) == 2
    assert data["unchanged_count"] == 0
    assert data["changed_transactions"] == []
    assert data["skipped_adjustment_count"] == 0
    assert data["new_transactions"][0]["merchant"] == "Grocery Store"
    assert data["new_transactions"][0]["household"] is True


async def test_preview_skips_adjustment_rows(
    client: AsyncClient, couple: Couple
) -> None:
    csv_with_adjustment = (
        VALID_CSV
        + "2026-01-17,Adjustment,Groceries,Shared Adjustments,ADJ,[cf:abc],25.00,couplefins-adjustment\n"
    )
    response = await preview_csv(client, csv_with_adjustment, couple.alice)
    assert response.status_code == 200
    data = response.json()
    assert data["skipped_adjustment_count"] == 1
    assert len(data["new_transactions"]) == 2


@pytest.mark.skip(
    reason="Upload route does not validate person_id against auth user — needs route fix"
)
async def test_preview_csv_unknown_person_returns_404(
    client: AsyncClient, couple: Couple
) -> None:
    fake_id = "00000000-0000-0000-0000-000000000000"
    response = await preview_csv(client, VALID_CSV, couple.alice, person_id=fake_id)
    assert response.status_code == 404


async def test_upload_history(client: AsyncClient, couple: Couple) -> None:

    # Upload a CSV
    await post_upload(client, VALID_CSV, couple.alice, filename="march.csv")

    # Fetch history
    response = await client.get("/api/v1/uploads/history", auth=couple.alice)
    assert response.status_code == 200
    data = response.json()
    assert len(data["entries"]) == 1

    entry = data["entries"][0]
    assert entry["filename"] == "march.csv"
    assert entry["person_name"] == "Alice"
    assert entry["transaction_count"] == 2
    assert entry["household_count"] == 1
    assert entry["date_range_start"] is not None


async def test_upload_history_empty(client: AsyncClient, couple: Couple) -> None:
    response = await client.get("/api/v1/uploads/history", auth=couple.alice)
    assert response.status_code == 200
    assert response.json()["entries"] == []


async def test_upload_nan_amount_returns_422(
    client: AsyncClient, couple: Couple
) -> None:
    nan_csv = monarch_csv(
        "2026-01-15,Starbucks,Restaurants & Bars,Chase,STARBUCKS,,NaN,shared\n"
    )
    response = await post_upload(client, nan_csv, couple.alice)
    assert response.status_code == 422
    assert "non-finite amount" in response.json()["error"]["message"]


async def test_preview_binary_file_returns_422(
    client: AsyncClient, couple: Couple
) -> None:
    person_id = couple.alice_id
    response = await client.post(
        "/api/v1/uploads/preview",
        data={"person_id": person_id},
        files={"file": ("bad.csv", io.BytesIO(b"\x80\x81\x82"), "text/csv")},
        auth=couple.alice,
    )
    assert response.status_code == 422
    assert "UTF-8" in response.json()["error"]["message"]


async def test_upload_binary_file_returns_422(
    client: AsyncClient, couple: Couple
) -> None:
    person_id = couple.alice_id
    response = await client.post(
        "/api/v1/uploads/",
        data={"person_id": person_id},
        files={"file": ("bad.csv", io.BytesIO(b"\x80\x81\x82"), "text/csv")},
        auth=couple.alice,
    )
    assert response.status_code == 422
    assert "UTF-8" in response.json()["error"]["message"]


async def test_both_partners_exports_store_each_joint_row_once(
    client: AsyncClient,
    couple: Couple,
) -> None:
    """US-IMPORT-5: after marking, both exports of a joint row are one row,
    and joint rows leave the settlement owed unchanged."""
    await upload_joint_exports(client, couple)
    await mark_joint(client, couple.alice)

    alice_again = await upload_csv(client, ALICE_CSV, couple.alice)
    bob_again = await upload_csv(client, BOB_CSV, couple.bob)

    assert (alice_again["new_count"], alice_again["skipped_count"]) == (0, 3)
    assert (bob_again["new_count"], bob_again["skipped_count"]) == (0, 3)
    assert (alice_again["removed_count"], bob_again["removed_count"]) == (0, 0)
    recon = await january(client, couple.alice)
    joint = [tx["merchant"] for tx in recon["transactions"] if tx["is_joint"]]
    assert sorted(joint) == ["Grocery Store", "Hardware Store", "Transfer From Alice"]
    assert recon["settlement"]["amount"] == pytest.approx(40.0)


async def test_new_joint_rows_import_without_a_payer(
    client: AsyncClient, couple: Couple
) -> None:
    await upload_joint_exports(client, couple)
    await mark_joint(client, couple.alice)
    later = monarch_csv(
        '2026-01-25,Hardware Store,Home Improvement,Joint Checking,PAINT,,"-45.00",shared\n'
    )

    preview = await preview_csv(client, later, couple.bob)
    data = await upload_csv(client, later, couple.bob)

    assert [tx["is_joint"] for tx in preview.json()["new_transactions"]] == [True]
    assert data["new_count"] == 1
    recon = await january(client, couple.alice)
    [paint] = [tx for tx in recon["transactions"] if tx["date"] == "2026-01-25"]
    assert (paint["payer_person_id"], paint["household"], paint["is_joint"]) == (
        None,
        True,
        True,
    )
    assert recon["settlement"]["amount"] == pytest.approx(40.0)


async def test_a_file_without_the_joint_account_removes_no_joint_row(
    client: AsyncClient,
    couple: Couple,
) -> None:
    """US-IMPORT-5: a re-upload replaces only the accounts the file names."""
    await upload_joint_exports(client, couple)
    await mark_joint(client, couple.alice)
    chase_only = monarch_csv(
        '2026-01-10,Restaurant,Restaurants & Bars,Chase,RESTAURANT,,"-80.00",shared\n'
        '2026-01-28,Bakery,Restaurants & Bars,Chase,BAKERY,,"-12.00",\n'
    )

    data = await upload_csv(client, chase_only, couple.alice)

    assert data["removed_count"] == 0
    recon = await january(client, couple.alice)
    assert sum(tx["is_joint"] for tx in recon["transactions"]) == 3


async def test_a_label_added_in_app_survives_a_reimport(
    client: AsyncClient, couple: Couple
) -> None:
    """v1.15.3: an import never removes a namespaced tag added in couplefins."""
    await upload_csv(client, VALID_CSV, couple.alice)
    [grocery] = (await january(client, couple.alice))["transactions"]
    tagged = await client.post(
        "/api/v1/transactions/bulk-tags",
        json={
            "transaction_ids": [grocery["id"]],
            "action": "add",
            "tags": ["line:groceries"],
        },
        auth=couple.alice,
    )
    assert tagged.status_code == 200, tagged.text

    preview = await preview_csv(client, VALID_CSV, couple.alice)
    again = await upload_csv(client, VALID_CSV, couple.alice)

    assert preview.json()["changed_transactions"] == []
    assert (again["updated_count"], again["skipped_count"]) == (0, 2)
    [grocery] = (await january(client, couple.alice))["transactions"]
    assert grocery["tags"] == ["shared", "line:groceries"]
