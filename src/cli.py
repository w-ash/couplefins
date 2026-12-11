"""CLI for administrative tasks.

Usage:
    uv run python -m src.cli reset-password <name>
    uv run python -m src.cli tokens create <name> --role <role> [--expires 90d]
                                           [--for <person>] [--note TEXT]   # prints the token once
    uv run python -m src.cli tokens list
    uv run python -m src.cli tokens revoke <name>
    uv run python -m src.cli tracker checks [--expect manifest.json]   # the cutover checks

The token commands are for first setup and recovery; owners manage tokens on the Settings
page. They run against ``DATABASE__URL`` and work while the app is down.
"""

import argparse
import asyncio
from collections.abc import Coroutine
from datetime import UTC, date, datetime
import getpass
import json
from pathlib import Path
import sys
from typing import cast

from attrs import evolve

from src.application.runner import execute_use_case
from src.application.use_cases.service_tokens import (
    CreateTokenCommand,
    create_token,
    find_current_by_name,
    list_tokens,
    revoke_token,
)
from src.application.use_cases.work.checks import (
    Manifest,
    compare_with_manifest,
    run_checks,
)
from src.application.use_cases.work.held import undo_counts
from src.domain.auth import validate_password_strength
from src.domain.entities.person import Person
from src.domain.exceptions import DomainError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.service_tokens import EXPIRY_CHOICES, ROLES, is_long_lived
from src.infrastructure.auth.password import hash_password
from src.infrastructure.auth.service_token_secrets import new_service_token


async def _person_named(uow: UnitOfWorkProtocol, name: str) -> Person:
    person = await uow.persons.get_by_name(name)
    if person is None:
        raise ValidationError(f"No person named {name}")
    return person


async def _save_password_hash(
    uow: UnitOfWorkProtocol, person: Person, password_hash: str
) -> None:
    await uow.persons.save(evolve(person, password_hash=password_hash))
    await uow.commit()


async def _reset_password(name: str) -> None:
    person = await execute_use_case(_person_named, name)
    password = getpass.getpass(f"New password for {person.name}: ")
    validate_password_strength(password)
    await execute_use_case(_save_password_hash, person, hash_password(password))
    print(f"Password reset for {person.name}")


def _expires(raw: str) -> str | date:
    return raw if raw in EXPIRY_CHOICES else date.fromisoformat(raw)


async def _tokens_create(args: argparse.Namespace) -> None:
    for_person = cast(str | None, args.for_person)
    person = await execute_use_case(_person_named, for_person) if for_person else None
    command = CreateTokenCommand(
        name=cast(str, args.name),
        role=cast(str, args.role),
        expires=_expires(cast(str, args.expires)),
        note=cast(str, args.note),
        for_person_id=person.id if person else None,
        actor_id=None,
    )
    issued = await execute_use_case(create_token, command, new_secret=new_service_token)
    t = issued.token
    print(f"{t.name} ({t.role}; {' '.join(t.scopes)}; expires {t.expires_at:%Y-%m-%d})")
    print("The token, shown once. Store it now (for example in the Keychain):")
    print(issued.secret)


async def _tokens_list() -> None:
    now = datetime.now(UTC)
    undos = await execute_use_case(undo_counts)
    for t in await execute_use_case(list_tokens):
        lived = " long-lived" if is_long_lived(t.created_at, t.expires_at) else ""
        used = f"{t.last_used_at:%Y-%m-%d %H:%M}" if t.last_used_at else "never"
        print(
            f"{t.name}\t{t.role}\t{t.state(now)}{lived}\texpires {t.expires_at:%Y-%m-%d}"
            f"\tlast used {used}\tfailed {t.failed_uses}\tundone {undos.get(t.name, 0)}"
            f"\t...{t.last_four}"
        )


async def _tokens_revoke(name: str) -> None:
    token = await execute_use_case(find_current_by_name, name)
    await execute_use_case(revoke_token, token.id, None)
    print(f"Revoked {name}")


def _run(coroutine: Coroutine[object, object, None]) -> None:
    """Run a command; print a domain error and exit 1."""
    try:
        asyncio.run(coroutine)
    except DomainError as e:
        print(f"Error: {e}")
        sys.exit(1)


def _tokens(args: argparse.Namespace) -> None:
    actions = {
        "create": lambda: _tokens_create(args),
        "list": _tokens_list,
        "revoke": lambda: _tokens_revoke(cast(str, args.name)),
    }
    run = actions.get(cast(str, args.action or ""))
    if run is None:
        print("tokens: create, list, or revoke")
        sys.exit(1)
    _run(run())


def _add_token_parsers(tokens: argparse.ArgumentParser) -> None:
    actions = tokens.add_subparsers(dest="action")
    create = actions.add_parser("create", help="Create a token; prints it once")
    create.add_argument("name")
    create.add_argument(
        "--role",
        required=True,
        choices=list(ROLES),
        help="the token holds the role's scopes: "
        + "; ".join(f"{r.name}: {' '.join(r.scopes)}" for r in ROLES.values()),
    )
    create.add_argument(
        "--expires", default="90d", help="7d, 30d, 90d, 365d, or a date"
    )
    create.add_argument(
        "--for",
        dest="for_person",
        help="the person an agent-read or agent-write token acts for",
    )
    create.add_argument("--note", default="", help="where the token will be kept")
    actions.add_parser("list", help="List every token")
    revoke = actions.add_parser("revoke", help="Revoke a token now")
    revoke.add_argument("name")


def _read_manifest(path: str) -> Manifest:
    data = cast(dict[str, object], json.loads(Path(path).read_text(encoding="utf-8")))
    counts = cast(dict[str, dict[str, int]], data.get("counts", {}))
    return Manifest(
        counts=counts,
        links=int(cast(int, data.get("links", 0))),
        former_ids=int(cast(int, data.get("former_ids", 0))),
    )


def _tracker(args: argparse.Namespace) -> None:
    """Print the cutover checks; with --expect, compare them with the importer's manifest
    and exit non-zero on any difference, loop, or homeless or unowned open work."""
    checks = asyncio.run(execute_use_case(run_checks))
    total = sum(n for by in checks.counts.values() for n in by.values())
    print(
        f"items {total}, links {len(checks.links)}, former IDs {len(checks.former_ids)}"
    )
    for kind, by in sorted(checks.counts.items()):
        print(f"  {kind}: " + ", ".join(f"{s} {n}" for s, n in sorted(by.items())))
    expect = cast(str | None, args.expect)
    problems = (
        compare_with_manifest(checks, _read_manifest(expect))
        if expect
        else [*checks.loops, *checks.unplaced, *checks.unowned]
    )
    for problem in problems:
        print(f"FAIL {problem}")
    if problems or not checks.passed:
        sys.exit(1)
    print("checks passed")


def main() -> None:
    parser = argparse.ArgumentParser(description="Couplefins CLI")
    sub = parser.add_subparsers(dest="command")
    reset = sub.add_parser("reset-password", help="Reset a person's password")
    reset.add_argument("name", help="Person name")
    _add_token_parsers(
        sub.add_parser("tokens", help="Create, list, or revoke service tokens")
    )
    tracker = sub.add_parser("tracker", help="Work tracker checks for the cutover")
    tracker_actions = tracker.add_subparsers(dest="action")
    checks = tracker_actions.add_parser("checks", help="Counts, links, loops, owners")
    checks.add_argument(
        "--expect", help="the importer's manifest (JSON) to compare with"
    )
    args = parser.parse_args()

    command = cast(str | None, args.command)
    if command == "reset-password":
        _run(_reset_password(cast(str, args.name)))
    elif command == "tokens":
        _tokens(args)
    elif command == "tracker" and cast(str | None, args.action) == "checks":
        _tracker(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
