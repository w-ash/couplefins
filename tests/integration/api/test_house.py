from uuid import UUID

from httpx import AsyncClient
import pytest

from tests.fixtures.monarch import monarch_csv
from tests.integration.api._joint import (
    ALICE_CSV,
    JOINT_LABEL,
    mark_joint,
    upload_joint_exports,
)
from tests.integration.conftest import (
    Couple,
    setup_couple,
    upload_csv,
)

_SECTIONS = (
    "put_in",
    "shares",
    "loans",
    "past_loans",
    "upcoming",
    "recent_paid",
    "set_aside",
    "advances",
    "recent_activity",
)


async def test_house_serves_the_example_with_every_section_filled(
    client: AsyncClient,
    couple: Couple,
) -> None:

    response = await client.get("/api/v1/house", auth=couple.alice)

    assert response.status_code == 200
    data = response.json()
    assert sorted(data["example_sections"]) == sorted(_SECTIONS)
    assert [p["name"] for p in data["persons"]] == ["Alice", "Bob"]
    for section in _SECTIONS:
        assert data[section], section
    assert isinstance(data["put_in"]["total"], float)
    assert isinstance(data["shares"]["now"][0]["percent"], float)
    assert isinstance(data["loans"][0]["owner_parts"][0]["amount"], float)


async def test_house_requires_login(client: AsyncClient) -> None:
    await setup_couple(client)

    response = await client.get("/api/v1/house")

    assert response.status_code == 401


async def test_recent_activity_is_real_once_an_account_is_joint(
    client: AsyncClient,
    couple: Couple,
) -> None:
    """US-HOUSE-7: the joint account's rows replace the example activity."""
    await upload_joint_exports(client, couple)
    await mark_joint(client, couple.alice)

    response = await client.get("/api/v1/house", auth=couple.bob)

    data = response.json()
    assert sorted(data["example_sections"]) == sorted(
        set(_SECTIONS) - {"recent_activity", "set_aside", "advances"}
    )
    assert [p["id"] for p in data["persons"]] == [couple.alice_id, couple.bob_id]
    activity = data["recent_activity"]
    assert [(r["date"], r["account_name"]) for r in activity] == [
        ("2026-01-20", JOINT_LABEL),
        ("2026-01-14", JOINT_LABEL),
        ("2026-01-12", JOINT_LABEL),
    ]
    grocery, deposit, _ = activity
    assert (grocery["kind"], grocery["amount"]) == ("payment", -60.0)
    assert [s["amount"] for s in grocery["shares"]] == [30.0, 30.0]
    # Marking names the deposit's depositor from its text; a deposit is
    # its depositor's alone, though its category is a transfer.
    assert (deposit["kind"], deposit["person_id"]) == ("deposit", couple.alice_id)
    assert [s["amount"] for s in deposit["shares"]] == [1500.0, 0.0]
    # Example sections name the same couple as the real one.
    assert {a["person_id"] for a in data["put_in"]["totals"]} == {
        couple.alice_id,
        couple.bob_id,
    }


async def test_every_section_is_example_without_a_joint_account(
    client: AsyncClient,
    couple: Couple,
) -> None:

    data = (await client.get("/api/v1/house", auth=couple.alice)).json()

    assert sorted(data["example_sections"]) == sorted(_SECTIONS)


# A joint account's month: both owners deposit (Bob's is a gift), the
# mortgage is paid from the bills pot, money moves from bills to renovation,
# and a hardware bill carries no pot.
POTS_CSV = monarch_csv(
    "2026-01-14,Transfer From Alice,Transfer,Joint Checking,"
    'TRANSFER FROM ALICE,,"1500.00",pot:bills\n'
    "2026-01-15,Transfer From Bob,Transfer,Joint Checking,"
    'TRANSFER FROM BOB,,"800.00","pot:renovation, source:gift"\n'
    "2026-01-16,Lender,Home Improvement,Joint Checking,"
    'LENDER,,"-1200.00","pot:bills, line:mortgage"\n'
    '2026-01-17,Move,Transfer,Joint Checking,MOVE OUT,,"-200.00",pot:bills\n'
    '2026-01-17,Move,Transfer,Joint Checking,MOVE IN,,"200.00",pot:renovation\n'
    "2026-01-18,Hardware Store,Home Improvement,Joint Checking,"
    'HARDWARE STORE,,"-60.00",\n'
)


async def test_set_aside_lists_the_pots_once_an_account_is_joint(
    client: AsyncClient,
    couple: Couple,
) -> None:
    """v1.15.3: each pot's balance from the joint rows' `pot:` tags, and each
    owner's unspent deposits (deposits less their share of payments)."""
    await upload_csv(client, POTS_CSV, couple.alice)
    await mark_joint(client, couple.alice)

    data = (await client.get("/api/v1/house", auth=couple.alice)).json()

    assert "set_aside" not in data["example_sections"]
    assert "put_in" in data["example_sections"]
    set_aside = data["set_aside"]
    assert [
        (b["name"], b["balance"], b["bank_balance"], b["is_unassigned"])
        for b in set_aside["buckets"]
    ] == [
        ("bills", 100.0, None, False),
        ("renovation", 1000.0, None, False),
        ("Unassigned", -60.0, None, True),
    ]
    assert set_aside["total"] == pytest.approx(1040.0)
    # Spending 1200 + 60 at 50/50; the transfer legs are no payment.
    assert [
        (
            o["person_id"],
            o["own_deposits"],
            o["gift_deposits"],
            o["share_of_payments"],
            o["unspent"],
        )
        for o in set_aside["owners"]
    ] == [
        (couple.alice_id, 1500.0, 0.0, 630.0, 870.0),
        (couple.bob_id, 0.0, 800.0, 630.0, 170.0),
    ]


# Purchases the joint account should pay for, on each partner's own card, with
# the tags their sync rules leave beside `joint`; and one split dinner.
ALICE_ADVANCES_CSV = monarch_csv(
    '2026-01-10,Appliances,Home Improvement,Chase,APPLIANCES,,"-900.00","Joint,Shared"\n'
    '2026-01-11,Dryer,Home Improvement,Chase,DRYER,,"-300.00",Joint\n'
    '2026-01-20,Dryer,Home Improvement,Chase,DRYER REFUND,,"100.00",Joint\n'
    '2026-01-21,Restaurant,Restaurants & Bars,Chase,RESTAURANT,,"-80.00",Shared\n',
    '2026-01-25,Card Payoff,Transfer,Joint Checking,PAYOFF,,"-900.00",repays:alice\n'
    '2026-01-26,To Bob,Transfer,Joint Checking,TO BOB,,"-550.00",repays:bob\n',
)
BOB_ADVANCES_CSV = monarch_csv(
    '2026-01-12,Contractor,Home Improvement,Visa,CONTRACTOR,,"-500.00","Joint,s70"\n'
)


async def test_advances_count_once_and_the_joint_account_owes_them(
    client: AsyncClient,
    couple: Couple,
) -> None:
    """US-HOUSE-14: the purchase is the spending, the payoff only lowers what
    the joint account owes, and Settle Up holds the dinner alone. Loading the
    files again changes nothing."""
    for load in range(2):
        await upload_csv(client, ALICE_ADVANCES_CSV, couple.alice)
        await upload_csv(client, BOB_ADVANCES_CSV, couple.bob)
        if load == 0:
            await mark_joint(client, couple.alice)

        house = (await client.get("/api/v1/house", auth=couple.alice)).json()
        assert "advances" not in house["example_sections"]
        assert house["advances"]["unattributed"] == []
        owners = house["advances"]["owners"]
        assert [len(o.pop("entries")) for o in owners] == [4, 2]
        assert owners == [
            {
                "person_id": couple.alice_id,
                "advanced": 1100.0,
                "repaid": 900.0,
                "owed": 200.0,
            },
            {
                "person_id": couple.bob_id,
                "advanced": 500.0,
                "repaid": 550.0,
                "owed": -50.0,
            },
        ]
        month = (
            await client.get(
                "/api/v1/settle-up",
                params={"year": 2026, "month": 1},
                auth=couple.alice,
            )
        ).json()
        assert [y["balance"]["amount"] for y in month["years"] if y["balance"]] == [
            40.0
        ]


# --- v1.15.4: the asset, hand-entered credits, and owner shares ---

ASSET_BODY = {
    "name": "Home",
    "repair_threshold": 500,
    "qualifying_kinds": ["closing", "loan-interest", "repair"],
    "bank_balance": 1234.56,
    "bank_balance_as_of": "2026-10-01",
}


def _credit(couple: Couple, **overrides: object) -> dict:
    """Closing costs Alice and Bob paid 70/30 through escrow."""
    return {
        "date": "2026-01-20",
        "amount": 1000,
        "description": "Closing costs",
        "document_ref": "Closing statement p. 2",
        "share_kind": "closing",
        "owner_shares": {couple.alice_id: 70, couple.bob_id: 30},
        **overrides,
    }


async def test_the_asset_is_null_until_saved_then_updates_in_place(
    client: AsyncClient,
    couple: Couple,
) -> None:
    """US-HOUSE-9: one asset per couple; saving again updates it."""

    assert (await client.get("/api/v1/house/asset", auth=couple.alice)).json() is None

    created = await client.put(
        "/api/v1/house/asset", json=ASSET_BODY, auth=couple.alice
    )
    assert created.status_code == 200, created.text
    asset = created.json()
    assert {k: asset[k] for k in ASSET_BODY} == {
        **ASSET_BODY,
        "repair_threshold": 500.0,
    }

    renamed = {
        **ASSET_BODY,
        "name": "The house",
        "bank_balance": None,
        "bank_balance_as_of": None,
    }
    updated = (
        await client.put("/api/v1/house/asset", json=renamed, auth=couple.alice)
    ).json()
    assert (updated["id"], updated["created_at"]) == (asset["id"], asset["created_at"])
    assert (updated["name"], updated["bank_balance"]) == ("The house", None)
    assert (
        await client.get("/api/v1/house/asset", auth=couple.alice)
    ).json() == updated


@pytest.mark.parametrize(
    "change",
    [
        {"qualifying_kinds": ["none"]},  # the schema's type
        {"name": " "},  # the command
        {"bank_balance": None},  # the command: a date with no balance
        {"repair_threshold": -1},  # the asset
    ],
)
async def test_an_invalid_asset_is_rejected(
    client: AsyncClient, couple: Couple, change: dict[str, object]
) -> None:
    """Each layer's check reaches the client as a 422."""

    response = await client.put(
        "/api/v1/house/asset", json={**ASSET_BODY, **change}, auth=couple.alice
    )

    assert response.status_code == 422


async def test_the_new_house_routes_require_login(client: AsyncClient) -> None:
    await setup_couple(client)

    for method, path in [
        ("GET", "/api/v1/house/asset"),
        ("PUT", "/api/v1/house/asset"),
        ("GET", "/api/v1/house/manual-entries"),
        ("POST", "/api/v1/house/manual-entries"),
        ("DELETE", f"/api/v1/house/manual-entries/{UUID(int=1)}"),
    ]:
        response = await client.request(method, path, json=ASSET_BODY)
        assert response.status_code == 401, (method, path)


async def test_a_recorded_credit_moves_the_shares_and_deleting_it_undoes_it(
    client: AsyncClient,
    couple: Couple,
) -> None:
    """US-HOUSE-10, -11: a hand-entered credit counts in Put in and Shares;
    deleting it takes it back out."""
    await client.put("/api/v1/house/asset", json=ASSET_BODY, auth=couple.alice)

    posted = await client.post(
        "/api/v1/house/manual-entries", json=_credit(couple), auth=couple.alice
    )

    assert posted.status_code == 201, posted.text
    entry = posted.json()
    assert {k: v for k, v in entry.items() if k != "id"} == {
        "account_name": "Escrow",
        "date": "2026-01-20",
        "amount": 1000.0,
        "description": "Closing costs",
        "document_ref": "Closing statement p. 2",
        "share_kind": "closing",
        "owner_shares": {couple.alice_id: 70, couple.bob_id: 30},
    }
    listed = (
        await client.get("/api/v1/house/manual-entries", auth=couple.alice)
    ).json()
    assert listed == [entry]
    accounts = (await client.get("/api/v1/settings/accounts", auth=couple.alice)).json()
    assert [
        (a["name"], a["kind"], a["hand_entered"]) for a in accounts["accounts"]
    ] == [("Escrow", "joint", True)]
    house = (await client.get("/api/v1/house", auth=couple.alice)).json()
    assert {"put_in", "shares", "set_aside"}.isdisjoint(house["example_sections"])
    assert house["asset"]["name"] == "Home"
    # The credit is excluded, so it sits in no pot.
    set_aside = house["set_aside"]
    assert (set_aside["total"], set_aside["bank_balance"]) == (0.0, 1234.56)
    assert (set_aside["bank_balance_as_of"], set_aside["difference"]) == (
        "2026-10-01",
        1234.56,
    )
    assert [(s["capital"], s["percent"]) for s in house["shares"]["now"]] == [
        (700.0, 70.0),
        (300.0, 30.0),
    ]
    assert [k["kind"] for k in house["put_in"]["kinds"]] == ["closing"]
    assert [t["amount"] for t in house["put_in"]["totals"]] == [700.0, 300.0]
    assert (
        house["shares"]["history"][0]["year"],
        house["shares"]["history"][0]["month"],
    ) == (2026, 1)

    deleted = await client.delete(
        f"/api/v1/house/manual-entries/{entry['id']}", auth=couple.alice
    )

    assert deleted.status_code == 204
    house = (await client.get("/api/v1/house", auth=couple.alice)).json()
    assert [s["capital"] for s in house["shares"]["now"]] == [0.0, 0.0]
    assert (
        await client.get("/api/v1/house/manual-entries", auth=couple.alice)
    ).json() == []


async def test_a_tagged_import_credits_its_payer(
    client: AsyncClient, couple: Couple
) -> None:
    """US-HOUSE-10: a personal `s100` row credits the payer in full; an
    untagged split credits nothing."""
    await upload_csv(
        client,
        monarch_csv(
            '2026-02-01,Insurer,Insurance,Chase,INSURER,,"-1200.00",'
            '"s100, share:loan-interest"\n'
            '2026-02-02,Utility,Utilities,Chase,UTILITY,,"-80.00",shared\n'
        ),
        couple.alice,
    )
    await client.put("/api/v1/house/asset", json=ASSET_BODY, auth=couple.alice)

    house = (await client.get("/api/v1/house", auth=couple.alice)).json()

    assert [(s["capital"], s["percent"]) for s in house["shares"]["now"]] == [
        (1200.0, 100.0),
        (0.0, 0.0),
    ]


async def test_recording_a_credit_is_validated(
    client: AsyncClient, couple: Couple
) -> None:

    for change in (
        {"share_kind": "none"},  # the schema's type
        {"amount": 0},  # the command
        {"owner_shares": {couple.alice_id: 70, str(UUID(int=7)): 30}},  # use case
    ):
        response = await client.post(
            "/api/v1/house/manual-entries",
            json=_credit(couple, **change),
            auth=couple.alice,
        )
        assert response.status_code == 422, change


async def test_only_a_hand_entered_row_can_be_deleted(
    client: AsyncClient, couple: Couple
) -> None:
    await upload_csv(client, POTS_CSV, couple.alice)
    rows = (
        await client.get(
            "/api/v1/reconciliation",
            params={"year": 2026, "month": 1, "scope": "all"},
            auth=couple.alice,
        )
    ).json()["transactions"]

    imported = await client.delete(
        f"/api/v1/house/manual-entries/{rows[0]['id']}", auth=couple.alice
    )
    missing = await client.delete(
        f"/api/v1/house/manual-entries/{UUID(int=9)}", auth=couple.alice
    )

    assert imported.status_code == 422
    assert missing.status_code == 404


async def test_a_recorded_credit_moves_no_settlement_budget_or_upload_figure(
    client: AsyncClient,
    couple: Couple,
) -> None:
    """THE PIN (US-HOUSE-11): Settle Up, the budgets, the dashboard,
    reconciliation, and Upload history read the same before and after a
    credit is recorded in a month the other partner never uploaded."""
    await upload_csv(client, ALICE_CSV, couple.alice)
    month = {"year": 2026, "month": 1}
    reads = [
        ("/api/v1/settle-up", month),
        ("/api/v1/budgets/overview", month),
        ("/api/v1/budgets/overview", {**month, "scope": "personal"}),
        ("/api/v1/dashboard", month),
        ("/api/v1/reconciliation", month),
        ("/api/v1/uploads/history", {}),
    ]

    async def snapshot() -> list[dict]:
        return [
            (await client.get(path, params=params, auth=couple.bob)).json()
            for path, params in reads
        ]

    before = await snapshot()
    posted = await client.post(
        "/api/v1/house/manual-entries", json=_credit(couple), auth=couple.bob
    )
    assert posted.status_code == 201, posted.text

    assert await snapshot() == before
    assert "No upload from Bob" in before[0]["finalization_warnings"]


async def test_the_hand_entered_account_stays_joint_and_out_of_imports(
    client: AsyncClient,
    couple: Couple,
) -> None:
    """US-HOUSE-11: unmarking and marking refuse the hand-entered account,
    and a Monarch account of the same name imports as the uploader's own."""
    posted = await client.post(
        "/api/v1/house/manual-entries", json=_credit(couple), auth=couple.alice
    )
    assert posted.status_code == 201, posted.text

    unmarked = await client.delete(
        "/api/v1/settings/accounts/joint/Escrow", auth=couple.alice
    )
    marked = await client.post(
        "/api/v1/settings/accounts/joint", json={"label": "Escrow"}, auth=couple.alice
    )
    await upload_csv(
        client,
        monarch_csv('2026-02-03,Title Co,Fees,Escrow,TITLE CO,,"-75.00",\n'),
        couple.alice,
    )

    assert unmarked.status_code == 422
    assert "hand-entered" in unmarked.json()["error"]["message"]
    assert marked.status_code == 422
    accounts = (await client.get("/api/v1/settings/accounts", auth=couple.alice)).json()
    assert sorted(
        (a["name"], a["kind"], a["owner_person_id"]) for a in accounts["accounts"]
    ) == [("Escrow", "joint", None), ("Escrow", "personal", couple.alice_id)]
    listed = (
        await client.get("/api/v1/house/manual-entries", auth=couple.alice)
    ).json()
    assert [e["id"] for e in listed] == [posted.json()["id"]]
