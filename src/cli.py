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
from datetime import date
import getpass
import json
from pathlib import Path
import sys
from typing import cast
from uuid import UUID

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from src.application.runner import execute_use_case
from src.application.use_cases.service_tokens.manage import (
    CreateTokenCommand,
    CreateTokenUseCase,
    RevokeTokenUseCase,
    TokenActionCommand,
    find_current_by_name,
    list_tokens,
    utc_now,
)
from src.application.use_cases.work.checks import (
    Manifest,
    compare_with_manifest,
    run_checks,
)
from src.application.use_cases.work.held import undo_counts
from src.config.settings import get_settings
from src.domain.auth import validate_password_strength
from src.domain.exceptions import DomainError, ValidationError
from src.domain.service_tokens import EXPIRY_CHOICES, ROLES, is_long_lived
from src.infrastructure.auth.password import hash_password
from src.infrastructure.auth.service_token_secrets import new_service_token
from src.infrastructure.persistence.models.person_model import PersonModel


def _person_named(session: Session, name: str) -> PersonModel | None:
    stmt = select(PersonModel).where(func.lower(PersonModel.name) == name.lower())
    return session.execute(stmt).scalars().first()


def _reset_password(name: str) -> None:
    settings = get_settings()
    engine = create_engine(settings.database.sync_url)

    with Session(engine) as session:
        person = _person_named(session, name)
        if person is None:
            print(f"No person found with name '{name}'")
            sys.exit(1)

        password = getpass.getpass(f"New password for {person.name}: ")
        try:
            validate_password_strength(password)
        except ValidationError as e:
            print(f"Error: {e}")
            sys.exit(1)

        person.password_hash = hash_password(password)
        session.commit()
        print(f"Password reset for {person.name}")


def _person_id(name: str | None) -> str | None:
    if name is None:
        return None
    engine = create_engine(get_settings().database.sync_url)
    with Session(engine) as session:
        person = _person_named(session, name)
        if person is None:
            raise ValidationError(f"No person named {name}")
        return person.id


def _expires(raw: str) -> str | date:
    return raw if raw in EXPIRY_CHOICES else date.fromisoformat(raw)


async def _tokens_create(args: argparse.Namespace) -> None:
    person = _person_id(cast(str | None, args.for_person))
    command = CreateTokenCommand(
        name=cast(str, args.name),
        role=cast(str, args.role),
        expires=_expires(cast(str, args.expires)),
        note=cast(str, args.note),
        for_person_id=UUID(person) if person else None,
        actor_id=None,
    )
    issued = await execute_use_case(
        lambda uow: CreateTokenUseCase(new_secret=new_service_token).execute(
            command, uow
        )
    )
    t = issued.token
    print(f"{t.name} ({t.role}; {' '.join(t.scopes)}; expires {t.expires_at:%Y-%m-%d})")
    print("The token, shown once. Store it now (for example in the Keychain):")
    print(issued.secret)


async def _tokens_list() -> None:
    now = utc_now()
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
    token = await execute_use_case(lambda uow: find_current_by_name(uow, name))
    command = TokenActionCommand(token_id=token.id, actor_id=None)
    await execute_use_case(lambda uow: RevokeTokenUseCase().execute(command, uow))
    print(f"Revoked {name}")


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
    try:
        asyncio.run(run())
    except DomainError as e:
        print(f"Error: {e}")
        sys.exit(1)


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
        _reset_password(cast(str, args.name))
    elif command == "tokens":
        _tokens(args)
    elif command == "tracker" and cast(str | None, args.action) == "checks":
        _tracker(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
