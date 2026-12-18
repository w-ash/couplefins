"""v1.17.6: Read API v1 (`/api/ext/v1/money`, scope `money:read`, held by the `sync` role)."""

from decimal import Decimal
from typing import Any

from attrs import define
from httpx import AsyncClient, Response
import pytest

from src.domain.service_tokens import ROLES
from src.interface.api.dependencies import SELF_SCOPE, declared_scopes
from tests.fixtures.monarch import monarch_csv
from tests.integration.api._joint import BOB_CSV, JOINT_LABEL, mark_joint
from tests.integration.api._tokens import Bearer, create_token, effective_routes
from tests.integration.conftest import (
    CookieAuth,
    Couple,
    upload_csv,
)

EXT = "/api/ext/v1"
MONEY = f"{EXT}/money"
# Alice's export: a split dinner and a 70/30 coffee on her card, a card
# payment and a paycheck (transfer and income), and two joint rows (a hardware
# bill and a deposit naming her); a February dinner.
ALICE_FILE = monarch_csv(
    '2026-01-10,Restaurant,Restaurants & Bars,Chase,RESTAURANT,,"-80.00",shared\n'
    "2026-01-12,Hardware Store,Home Improvement,Joint Checking,"
    'HARDWARE STORE,,"-120.00",shared\n'
    "2026-01-14,Transfer From Alice,Transfer,Joint Checking,"
    'TRANSFER FROM ALICE,,"1500.00",\n'
    "2026-01-18,Coffee Shop,Coffee Shops,Chase,COFFEE SHOP,Lake day,"
    '"-12.35","shared,s70,trip:lake"\n'
    '2026-01-25,Card Payment,Credit Card Payment,Chase,CARD PAYMENT,,"-500.00",\n'
    '2026-01-31,Employer,Paychecks,Chase,EMPLOYER PAYROLL,,"2000.00",\n'
    '2026-02-10,Restaurant,Restaurants & Bars,Chase,RESTAURANT,,"-60.00",shared\n'
)

META_KEYS = ["api_version", "app_version", "persons", "accounts"]
ACCOUNT_KEYS = ["id", "name", "kind", "owner_person_id", "hand_entered"]
TRANSACTION_KEYS = [
    "id", "account_id", "date", "amount", "merchant", "category", "category_group",
    "group_kind", "original_statement", "notes", "tags", "payer_person_id",
    "payer_percentage", "shares", "depositor_person_id", "household", "is_settlement",
    "is_excluded", "month_finalized", "import_id",
]  # fmt: skip
SETTLEMENT_KEYS = [
    "id", "amount", "from_person_id", "to_person_id", "method", "is_waived", "notes",
    "settled_at", "created_at", "linked_transaction_ids", "portions",
]  # fmt: skip
READ_ROUTES = [
    "/meta",
    "/transactions?from=2026-01-01&to=2026-12-31",
    "/settlements?year=2026",
    "/balances?year=2026",
]


@define(frozen=True, slots=True)
class Ledger:
    client: AsyncClient
    alice_id: str
    bob_id: str
    alice: CookieAuth
    bob: CookieAuth
    sync: Bearer

    async def read(self, path: str, **params: Any) -> Any:
        response = await self.client.get(
            f"{MONEY}{path}", params=params, auth=self.sync
        )
        assert response.status_code == 200, response.text
        return response.json()

    async def january(self) -> list[dict[str, Any]]:
        body = await self.read(
            "/transactions", **{"from": "2026-01-01", "to": "2026-01-31"}
        )
        return body["transactions"]

    async def token(self, role: str, **body: object) -> Bearer:
        _, bearer = await create_token(
            self.client, self.alice, name=role.replace(":", "-"), role=role, **body
        )
        self.client.cookies.clear()
        return bearer


@pytest.fixture
async def ledger(client: AsyncClient, couple: Couple) -> Ledger:
    """Alice and Bob's exports, the joint account marked, and a sync token, the one
    role that reads the ledger."""
    await upload_csv(client, ALICE_FILE, couple.alice)
    await upload_csv(client, BOB_CSV, couple.bob)
    await mark_joint(client, couple.alice)
    _, sync = await create_token(client, couple.alice, name="ledger-read", role="sync")
    client.cookies.clear()
    return Ledger(
        client, couple.alice_id, couple.bob_id, couple.alice, couple.bob, sync
    )


def _money(value: object) -> Decimal:
    """A response figure as a Decimal: the ext API's strings, or /api/v1's numbers."""
    return Decimal(str(value))


def _owed(entry: dict[str, Any] | None) -> tuple[Decimal, str, str] | None:
    if entry is None:
        return None
    return (_money(entry["amount"]), entry["from_person_id"], entry["to_person_id"])


async def _record_catch_up(ledger: Ledger) -> dict[str, Any]:
    response = await ledger.client.post(
        "/api/v1/settlements",
        json={
            "amount": 73.70,
            "from_person_id": ledger.bob_id,
            "to_person_id": ledger.alice_id,
            "method": "Venmo",
            "covered_months": [{"year": 2026, "month": 1}, {"year": 2026, "month": 2}],
        },
        auth=ledger.alice,
    )
    assert response.status_code == 201, response.text
    return response.json()["settlement"]


class TestDocumentedFields:
    async def test_meta(self, ledger: Ledger) -> None:
        meta = await ledger.read("/meta")
        assert list(meta) == META_KEYS
        assert meta["api_version"] == "1"
        assert meta["app_version"]
        assert {p["name"] for p in meta["persons"]} == {"Alice", "Bob"}
        assert all(list(p) == ["id", "name"] for p in meta["persons"])
        assert all(list(a) == ACCOUNT_KEYS for a in meta["accounts"])
        joint = next(a for a in meta["accounts"] if a["name"] == JOINT_LABEL)
        assert joint["kind"] == "joint"
        assert (joint["owner_person_id"], joint["hand_entered"]) == (None, False)
        chase = [a for a in meta["accounts"] if a["name"] == "Chase"]
        assert {a["owner_person_id"] for a in chase} == {ledger.alice_id}

    async def test_transactions(self, ledger: Ledger) -> None:
        rows = await ledger.january()
        assert len(rows) == 7
        assert all(list(row) == TRANSACTION_KEYS for row in rows)
        assert [r["date"] for r in rows] == sorted(r["date"] for r in rows)
        coffee = next(r for r in rows if r["merchant"] == "Coffee Shop")
        assert coffee["amount"] == "-12.35"
        assert coffee["category_group"] == "Food & Dining"
        assert coffee["group_kind"] == "expense"
        assert coffee["original_statement"] == "COFFEE SHOP"
        assert coffee["notes"] == "Lake day"
        assert coffee["tags"] == ["shared", "s70", "trip:lake"]
        assert coffee["payer_person_id"] == ledger.alice_id
        assert coffee["payer_percentage"] == 70
        assert coffee["shares"] == [
            {"person_id": ledger.alice_id, "percentage": 70, "amount": "-8.65"},
            {"person_id": ledger.bob_id, "percentage": 30, "amount": "-3.70"},
        ]
        assert coffee["household"] is True
        assert coffee["month_finalized"] is False
        assert coffee["import_id"]

    async def test_joint_rows(self, ledger: Ledger) -> None:
        rows = await ledger.january()
        joint = [r for r in rows if r["payer_person_id"] is None]
        assert {r["merchant"] for r in joint} == {
            "Hardware Store",
            "Transfer From Alice",
            "Grocery Store",
        }
        deposit = next(r for r in joint if r["merchant"] == "Transfer From Alice")
        assert deposit["group_kind"] == "transfer"
        assert deposit["depositor_person_id"] == ledger.alice_id
        assert [
            (s["person_id"], s["percentage"], s["amount"]) for s in deposit["shares"]
        ] == [
            (ledger.alice_id, 100, "1500.00"),
            (ledger.bob_id, 0, "0.00"),
        ]

    async def test_settlements_carry_their_portions(self, ledger: Ledger) -> None:
        recorded = await _record_catch_up(ledger)
        body = await ledger.read("/settlements", year=2026)
        assert list(body) == ["settlements"]
        [settlement] = body["settlements"]
        assert list(settlement) == SETTLEMENT_KEYS
        assert settlement["id"] == recorded["id"]
        assert settlement["amount"] == "73.70"
        assert settlement["from_person_id"] == ledger.bob_id
        assert settlement["portions"] == [
            {"year": 2026, "month": 1, "amount": "43.70"},
            {"year": 2026, "month": 2, "amount": "30.00"},
        ]
        assert (await ledger.read("/settlements", year=2025)) == {"settlements": []}

    async def test_balances(self, ledger: Ledger) -> None:
        body = await ledger.read("/balances", year=2026)
        assert list(body) == ["year", "months", "total"]
        assert body["year"] == 2026
        assert [m["month"] for m in body["months"]] == [1, 2]
        january = body["months"][0]
        assert list(january) == ["month", "charged", "paid", "balance", "status"]
        assert january["charged"] == {
            "amount": "43.70",
            "from_person_id": ledger.bob_id,
            "to_person_id": ledger.alice_id,
        }
        assert january["paid"] is None
        assert january["status"] == "unpaid"
        assert list(body["total"]) == ["charged", "paid", "balance"]
        assert body["total"]["balance"]["amount"] == "73.70"

        await _record_catch_up(ledger)
        settled = await ledger.read("/balances", year=2026)
        assert [m["status"] for m in settled["months"]] == ["settled", "settled"]
        assert settled["total"]["balance"] is None
        assert settled["total"]["paid"]["amount"] == "73.70"

    async def test_a_year_with_nothing(self, ledger: Ledger) -> None:
        body = await ledger.read("/balances", year=2020)
        assert body == {
            "year": 2020,
            "months": [],
            "total": {"charged": None, "paid": None, "balance": None},
        }


class TestSameFiguresAsThePages:
    async def test_rows_match_the_transactions_page(self, ledger: Ledger) -> None:
        ext = {r["id"]: r for r in await ledger.january()}
        for auth in (ledger.alice, ledger.bob):
            page = await ledger.client.get(
                "/api/v1/reconciliation",
                params={"year": 2026, "month": 1, "scope": "all"},
                auth=auth,
            )
            assert page.status_code == 200, page.text
            for row in page.json()["transactions"]:
                mine = ext[row["id"]]
                assert _money(mine["amount"]) == _money(row["amount"])
                assert mine["payer_person_id"] == row["payer_person_id"]
                assert mine["payer_percentage"] == row["payer_percentage"]
                assert mine["household"] == row["household"]
                if row["shares"]:
                    assert {
                        s["person_id"]: s["percentage"] for s in mine["shares"]
                    } == (row["shares"])
                    assert {
                        s["person_id"]: abs(_money(s["amount"])) for s in mine["shares"]
                    } == {k: _money(v) for k, v in row["share_amounts"].items()}

    async def test_household_rows_are_the_household_list(self, ledger: Ledger) -> None:
        page = await ledger.client.get(
            "/api/v1/reconciliation",
            params={"year": 2026, "month": 1},
            auth=ledger.alice,
        )
        listed = {r["id"] for r in page.json()["transactions"]}
        assert {r["id"] for r in await ledger.january() if r["household"]} == listed

    async def test_balances_match_settle_up(self, ledger: Ledger) -> None:
        await _record_catch_up(ledger)
        page = await ledger.client.get(
            "/api/v1/settle-up", params={"year": 2026, "month": 1}, auth=ledger.alice
        )
        settle_up = page.json()
        body = await ledger.read("/balances", year=2026)
        page_months = {m["month"]: m for m in settle_up["months"] if m["year"] == 2026}
        assert [m["month"] for m in body["months"]] == sorted(page_months)
        for month in body["months"]:
            shown = page_months[month["month"]]
            for key in ("charged", "paid", "balance"):
                assert _owed(month[key]) == _owed(shown[key])
            assert month["status"] == shown["status"]
        year = next(y for y in settle_up["years"] if y["year"] == 2026)
        for key in ("charged", "paid", "balance"):
            assert _owed(body["total"][key]) == _owed(year[key])

    async def test_month_charge_matches_the_transactions_page(
        self, ledger: Ledger
    ) -> None:
        page = await ledger.client.get(
            "/api/v1/reconciliation",
            params={"year": 2026, "month": 1},
            auth=ledger.alice,
        )
        body = await ledger.read("/balances", year=2026)
        assert _owed(body["months"][0]["charged"]) == _owed(page.json()["settlement"])

    async def test_finalized_month(self, ledger: Ledger) -> None:
        response = await ledger.client.post(
            "/api/v1/reconciliation/finalize",
            json={"year": 2026, "month": 1},
            auth=ledger.alice,
        )
        assert response.status_code == 200, response.text
        rows = (
            await ledger.read(
                "/transactions", **{"from": "2026-01-01", "to": "2026-02-28"}
            )
        )["transactions"]
        assert {r["date"][:7]: r["month_finalized"] for r in rows} == {
            "2026-01": True,
            "2026-02": False,
        }


async def test_shares_sum_to_100_and_to_the_amount_on_every_row(
    ledger: Ledger,
) -> None:
    rows = (
        await ledger.read("/transactions", **{"from": "2026-01-01", "to": "2026-12-31"})
    )["transactions"]
    assert len(rows) == 8
    for row in rows:
        assert sum(s["percentage"] for s in row["shares"]) == 100, row
        assert sum(_money(s["amount"]) for s in row["shares"]) == _money(row["amount"])


class TestFilters:
    async def test_account(self, ledger: Ledger) -> None:
        meta = await ledger.read("/meta")
        joint = next(a for a in meta["accounts"] if a["kind"] == "joint")
        rows = (
            await ledger.read(
                "/transactions",
                **{"from": "2026-01-01", "to": "2026-12-31", "account_id": joint["id"]},
            )
        )["transactions"]
        assert len(rows) == 3
        assert {r["account_id"] for r in rows} == {joint["id"]}

    async def test_tag_and_tag_prefix(self, ledger: Ledger) -> None:
        window = {"from": "2026-01-01", "to": "2026-12-31"}
        by_tag = (await ledger.read("/transactions", **window, tag="trip:lake"))[
            "transactions"
        ]
        by_prefix = (await ledger.read("/transactions", **window, tag_prefix="trip:"))[
            "transactions"
        ]
        assert [r["merchant"] for r in by_tag] == ["Coffee Shop"]
        assert by_prefix == by_tag


async def test_reimport_of_an_unchanged_file_adds_nothing_and_keeps_every_id(
    ledger: Ledger,
) -> None:
    before = [r["id"] for r in await ledger.january()]
    summary = await upload_csv(ledger.client, ALICE_FILE, ledger.alice)
    assert summary["new_count"] == 0
    assert summary["updated_count"] == 0
    assert summary["removed_count"] == 0
    assert [r["id"] for r in await ledger.january()] == before


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-02-01", "to": "2026-01-31"},
        {"from": "2024-01-01", "to": "2025-01-01"},
        {"from": "2026-01-01"},
        {"from": "2026-01-01", "to": "2026-01-31", "tag_prefix": "trip"},
    ],
    ids=["from-after-to", "367-days", "no-to", "bad-prefix"],
)
async def test_bad_ranges_get_422(ledger: Ledger, params: dict[str, str]) -> None:
    response = await ledger.client.get(
        f"{MONEY}/transactions", params=params, auth=ledger.sync
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_a_full_leap_year_is_allowed(ledger: Ledger) -> None:
    body = await ledger.read(
        "/transactions", **{"from": "2024-01-01", "to": "2024-12-31"}
    )
    assert body == {"transactions": []}


async def test_bad_year_gets_422(ledger: Ledger) -> None:
    response = await ledger.client.get(
        f"{MONEY}/balances", params={"year": 0}, auth=ledger.sync
    )
    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "year: Input should be greater than or equal to 1",
        }
    }


class TestScopes:
    # The sync role holds the scopes of every ext route, so it has none to be refused.
    @pytest.mark.parametrize("role", [r for r in ROLES if r != "sync"])
    async def test_each_role_gets_403_on_every_route_outside_its_scopes(
        self, ledger: Ledger, role: str
    ) -> None:
        from src.interface.api.app import create_app

        spec = ROLES[role]
        extra: dict[str, object] = (
            {"for_person_id": ledger.alice_id} if spec.for_person else {}
        )
        bearer = await ledger.token(role, **extra)
        refused = 0
        for path, methods, dep in effective_routes(create_app()):
            if not path.startswith(f"{EXT}/"):
                continue
            if set(declared_scopes(dep)) <= {*spec.scopes, SELF_SCOPE}:
                continue
            for method in methods & {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                response = await ledger.client.request(
                    method,
                    path,
                    json={} if method != "GET" else None,
                    auth=bearer,
                )
                assert response.status_code == 403, (role, method, path)
                refused += 1
        assert refused, role

    async def test_no_token_gets_401(self, ledger: Ledger) -> None:
        for route in READ_ROUTES:
            assert (await ledger.client.get(f"{MONEY}{route}")).status_code == 401

    async def test_sync_reads_every_read_route(self, ledger: Ledger) -> None:
        for route in READ_ROUTES:
            response: Response = await ledger.client.get(
                f"{MONEY}{route}", auth=ledger.sync
            )
            assert response.status_code == 200, route

    async def test_sync_token_gets_401_on_api_v1(self, ledger: Ledger) -> None:
        from src.interface.api.app import create_app

        public = ("/api/v1/auth", "/api/v1/health", "/api/v1/persons")
        checked = 0
        for path, methods, _ in effective_routes(create_app()):
            if (
                path.startswith("/api/v1/")
                and "GET" in methods
                and "{" not in path
                and not path.startswith(public)
            ):
                response = await ledger.client.get(path, auth=ledger.sync)
                assert response.status_code == 401, path
                checked += 1
        assert checked
