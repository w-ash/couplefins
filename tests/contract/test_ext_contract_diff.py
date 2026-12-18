"""The additive-change check itself, on small specs and on the snapshot."""

import copy
import json
from typing import Any

import pytest

from tests.contract.ext_contract import (
    SNAPSHOT,
    ext_v1_subset,
    non_additive_changes,
)


def _spec() -> dict[str, Any]:
    """A two-route contract: a row list with a nested share, and a token read."""
    ok = {"description": "OK"}
    return {
        "openapi": "3.1.0",
        "paths": {
            "/api/ext/v1/rows": {
                "get": {
                    "parameters": [
                        {
                            "in": "query",
                            "name": "from",
                            "required": True,
                            "schema": {"type": "string", "format": "date"},
                        }
                    ],
                    "responses": {
                        "200": {
                            **ok,
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/Rows"}
                                }
                            },
                        }
                    },
                }
            },
            "/api/ext/v1/token": {"get": {"responses": {"200": ok}}},
            "/api/v1/private": {"get": {"responses": {"200": ok}}},
        },
        "components": {
            "schemas": {
                "Rows": {
                    "type": "object",
                    "required": ["rows"],
                    "properties": {
                        "rows": {
                            "type": "array",
                            "items": {"$ref": "#/components/schemas/Row"},
                        }
                    },
                },
                "Row": {
                    "type": "object",
                    "required": ["id", "amount", "payer"],
                    "properties": {
                        "id": {"type": "string", "format": "uuid"},
                        "amount": {"type": "string", "format": "decimal"},
                        "payer": {
                            "anyOf": [
                                {"type": "string", "format": "uuid"},
                                {"type": "null"},
                            ]
                        },
                    },
                },
                "Unused": {"type": "object", "properties": {}},
            }
        },
    }


def _row(spec: dict[str, Any]) -> dict[str, Any]:
    return spec["components"]["schemas"]["Row"]


def test_the_subset_keeps_ext_paths_and_the_schemas_they_reach() -> None:
    subset = ext_v1_subset(_spec())

    assert list(subset["paths"]) == ["/api/ext/v1/rows", "/api/ext/v1/token"]
    assert list(subset["components"]["schemas"]) == ["Row", "Rows"]


def test_the_same_contract_has_no_changes() -> None:
    assert non_additive_changes(_spec(), _spec()) == []


def test_added_paths_methods_fields_and_optional_parameters_pass() -> None:
    new = _spec()
    new["paths"]["/api/ext/v1/more"] = {"get": {"responses": {}}}
    new["paths"]["/api/ext/v1/token"]["post"] = {"responses": {}}
    _row(new)["properties"]["notes"] = {"type": "string"}
    new["paths"]["/api/ext/v1/rows"]["get"]["parameters"].append({
        "in": "query",
        "name": "tag",
        "required": False,
        "schema": {"type": "string"},
    })

    assert non_additive_changes(_spec(), new) == []


def _changed(change: str) -> dict[str, Any]:
    new = _spec()
    rows = new["paths"]["/api/ext/v1/rows"]["get"]
    match change:
        case "path":
            del new["paths"]["/api/ext/v1/token"]
        case "method":
            del new["paths"]["/api/ext/v1/token"]["get"]
        case "field":
            del _row(new)["properties"]["amount"]
        case "type":
            _row(new)["properties"]["amount"] = {"type": "number"}
        case "nullable":
            _row(new)["properties"]["amount"] = {
                "anyOf": [{"type": "string", "format": "decimal"}, {"type": "null"}]
            }
        case "optional":
            _row(new)["required"].remove("amount")
        case "parameter":
            rows["parameters"].clear()
        case "required-parameter":
            rows["parameters"].append({
                "in": "query",
                "name": "to",
                "required": True,
                "schema": {"type": "string"},
            })
        case "response":
            del rows["responses"]["200"]
        case _:
            raise AssertionError(change)
    return new


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("path", "/api/ext/v1/token: path removed"),
        ("method", "GET /api/ext/v1/token: method removed"),
        ("field", "GET /api/ext/v1/rows 200.rows[].amount: field removed"),
        ("type", "GET /api/ext/v1/rows 200.rows[].amount: type changed"),
        ("nullable", "GET /api/ext/v1/rows 200.rows[].amount: type changed"),
        ("optional", "GET /api/ext/v1/rows 200.rows[].amount: field no longer"),
        ("parameter", "GET /api/ext/v1/rows query parameter from: removed"),
        ("required-parameter", "GET /api/ext/v1/rows query parameter to: new and"),
        ("response", "GET /api/ext/v1/rows 200: response removed"),
    ],
)
def test_each_non_additive_change_is_named(change: str, message: str) -> None:
    problems = non_additive_changes(_spec(), _changed(change))

    assert len(problems) == 1
    assert problems[0].startswith(message)


def test_removing_a_read_api_field_from_the_snapshot_fails() -> None:
    snapshot = json.loads(SNAPSHOT.read_text())
    new = copy.deepcopy(snapshot)
    del new["components"]["schemas"]["ReadTransaction"]["properties"]["amount"]

    problems = non_additive_changes(snapshot, new)

    assert problems == [
        "GET /api/ext/v1/money/transactions 200.transactions[].amount: field removed"
    ]
