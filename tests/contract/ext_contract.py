"""The `/api/ext/v1` contract: its OpenAPI subset, and the check that a change is additive.

Within v1 a change may only add: a path, a method, an optional parameter, or a
field. Run `uv run python -m tests.contract.ext_contract` to write the current
subset to the snapshot after an additive change.
"""

from collections.abc import Iterator, Mapping
import json
from pathlib import Path
from typing import Any

type Schema = Mapping[str, Any]

EXT_PREFIX = "/api/ext/v1/"
SNAPSHOT = Path(__file__).with_name("ext_v1_openapi.json")
_REF_PREFIX = "#/components/schemas/"


def _refs(node: object) -> Iterator[str]:
    """Every schema name a `$ref` in `node` names, at any depth."""
    if isinstance(node, Mapping):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield value.removeprefix(_REF_PREFIX)
            else:
                yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)


def ext_v1_subset(spec: Schema) -> dict[str, Any]:
    """The `/api/ext/v1` paths of an OpenAPI spec and the schemas they reach."""
    paths = {p: v for p, v in spec["paths"].items() if p.startswith(EXT_PREFIX)}
    schemas = spec.get("components", {}).get("schemas", {})
    reached: dict[str, Any] = {}
    pending = list(_refs(paths))
    while pending:
        name = pending.pop()
        if name not in reached:
            reached[name] = schemas[name]
            pending.extend(_refs(schemas[name]))
    return {
        "openapi": spec["openapi"],
        "paths": paths,
        "components": {"schemas": dict(sorted(reached.items()))},
    }


def current_subset() -> dict[str, Any]:
    from src.interface.api.app import create_app

    return ext_v1_subset(create_app().openapi())


def dump(subset: Schema) -> str:
    return json.dumps(subset, indent=2, sort_keys=True) + "\n"


class _Diff:
    """Walks an old and a new contract and names each non-additive change."""

    def __init__(self, old: Schema, new: Schema) -> None:
        self.old_schemas: Schema = old.get("components", {}).get("schemas", {})
        self.new_schemas: Schema = new.get("components", {}).get("schemas", {})
        self.problems: list[str] = []
        self._seen: set[tuple[int, int]] = set()

    def _branches(self, schema: Schema, schemas: Schema) -> list[Schema]:
        """The schema's alternatives, `$ref`s resolved and `anyOf`/`oneOf` flattened."""
        while "$ref" in schema:
            schema = schemas[schema["$ref"].removeprefix(_REF_PREFIX)]
        for key in ("anyOf", "oneOf"):
            if key in schema:
                return [b for s in schema[key] for b in self._branches(s, schemas)]
        return [schema]

    @staticmethod
    def _kind(schema: Schema) -> str:
        if "properties" in schema or "additionalProperties" in schema:
            return "object"
        kind = schema.get("type", "any")
        return f"{kind}:{schema['format']}" if "format" in schema else kind

    def schema(self, old: Schema, new: Schema, where: str) -> None:
        if (id(old), id(new)) in self._seen:
            return
        self._seen.add((id(old), id(new)))
        old_kinds = {self._kind(b): b for b in self._branches(old, self.old_schemas)}
        new_kinds = {self._kind(b): b for b in self._branches(new, self.new_schemas)}
        if set(old_kinds) != set(new_kinds):
            self.problems.append(
                f"{where}: type changed from {sorted(old_kinds)} to {sorted(new_kinds)}"
            )
            return
        for kind, old_branch in old_kinds.items():
            new_branch = new_kinds[kind]
            if kind == "object":
                self._object(old_branch, new_branch, where)
            elif kind == "array":
                self.schema(old_branch["items"], new_branch["items"], f"{where}[]")

    def _object(self, old: Schema, new: Schema, where: str) -> None:
        old_props: Schema = old.get("properties", {})
        new_props: Schema = new.get("properties", {})
        new_required = set(new.get("required", []))
        for name, old_prop in old_props.items():
            if name not in new_props:
                self.problems.append(f"{where}.{name}: field removed")
                continue
            if name in old.get("required", []) and name not in new_required:
                self.problems.append(f"{where}.{name}: field no longer always present")
            self.schema(old_prop, new_props[name], f"{where}.{name}")
        if "additionalProperties" in old and "additionalProperties" in new:
            self.schema(
                old["additionalProperties"], new["additionalProperties"], f"{where}{{}}"
            )

    def operation(self, old: Schema, new: Schema, where: str) -> None:
        old_params = {(p["in"], p["name"]): p for p in old.get("parameters", [])}
        new_params = {(p["in"], p["name"]): p for p in new.get("parameters", [])}
        for key, param in old_params.items():
            name = f"{where} {key[0]} parameter {key[1]}"
            if key not in new_params:
                self.problems.append(f"{name}: removed")
            else:
                self.schema(param["schema"], new_params[key]["schema"], name)
        for key, param in new_params.items():
            if key not in old_params and param.get("required"):
                self.problems.append(
                    f"{where} {key[0]} parameter {key[1]}: new and required"
                )
        self._request(old.get("requestBody"), new.get("requestBody"), where)
        for status, response in old.get("responses", {}).items():
            new_response = new.get("responses", {}).get(status)
            if new_response is None:
                self.problems.append(f"{where} {status}: response removed")
                continue
            old_body = response.get("content", {}).get("application/json")
            new_body = new_response.get("content", {}).get("application/json")
            if old_body is not None and new_body is not None:
                self.schema(old_body["schema"], new_body["schema"], f"{where} {status}")

    def _request(self, old: Schema | None, new: Schema | None, where: str) -> None:
        if new is None:
            return
        if old is None:
            if new.get("required"):
                self.problems.append(f"{where}: a request body is now required")
            return
        old_schema = old["content"]["application/json"]["schema"]
        new_schema = new["content"]["application/json"]["schema"]
        old_top = self._branches(old_schema, self.old_schemas)[0]
        new_top = self._branches(new_schema, self.new_schemas)[0]
        added = set(new_top.get("required", [])) - set(old_top.get("required", []))
        self.problems.extend(
            f"{where} body.{name}: new and required" for name in sorted(added)
        )
        self.schema(old_schema, new_schema, f"{where} body")


def non_additive_changes(old: Schema, new: Schema) -> list[str]:
    """Each change from `old` to `new` that is not additive; empty when none.

    Flagged: a removed path, method, parameter, response, or field; a field
    that may now be absent; a changed type (nullability counts); a new
    required parameter or request field. Added paths, methods, optional
    parameters, fields, and schemas pass.
    """
    diff = _Diff(old, new)
    for path, old_methods in old["paths"].items():
        new_methods = new["paths"].get(path)
        if new_methods is None:
            diff.problems.append(f"{path}: path removed")
            continue
        for method, operation in old_methods.items():
            if method not in new_methods:
                diff.problems.append(f"{method.upper()} {path}: method removed")
            else:
                diff.operation(
                    operation, new_methods[method], f"{method.upper()} {path}"
                )
    return diff.problems


if __name__ == "__main__":
    SNAPSHOT.write_text(dump(current_subset()))
    print(f"Wrote {SNAPSHOT}")
