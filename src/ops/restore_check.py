"""Prove a backup by restoring it into a scratch database and booting the app on it.

Run it with ``scripts/restore-test.sh``. The steps:

1. Make a scratch database: a new database on a local server (``--target local``) or a
   new Neon branch (``--target neon``).
2. Restore the newest good dump into it with ``pg_restore``.
3. Compare each table's row count with the dump's counts file. A table missing on either
   side, or a different count, fails the check and is named.
4. Boot the API against the scratch database and read ``GET /api/v1/health``. Booting
   applies any newer migrations, so this also rehearses them on the restored data.
5. Delete the scratch database, after a pass and after a failure, unless ``--keep``.
"""

import argparse
from collections.abc import Callable, Generator, Iterable, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import socket
import subprocess
import time
from typing import cast
from urllib.parse import urlparse

import httpx
import psycopg
from psycopg import sql
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.ops.backup import (
    BackupError,
    BackupSettings,
    count_tables,
    counts_path,
    find_tool,
    good_dumps,
    parse_counts,
    say,
    split_url,
    stamp,
)

BOOT_TIMEOUT_SECONDS = 120
# A new Neon database can take seconds to apply its config after the create returns.
READY_TIMEOUT_SECONDS = 60
READY_PAUSE_SECONDS = 1
READY_CONNECT_TIMEOUT_SECONDS = 5


class RestoreSettings(BaseSettings):
    """Restore check settings from the environment or ``.env`` (prefix ``RESTORE__``)."""

    model_config = SettingsConfigDict(
        env_prefix="RESTORE__",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Local target: a server URL whose user may create databases.
    local_admin_url: str = ""
    # Neon target: the project, and the API key in the environment (NEON_API_KEY).
    neon_project_id: str = ""
    neon_parent_branch: str = ""
    neon_database: str = "restore_check"
    neon_role: str = "neondb_owner"


@dataclass(frozen=True)
class CountDiff:
    table: str
    expected: int | None
    restored: int | None

    def describe(self) -> str:
        if self.restored is None:
            return (
                f"{self.table}: missing from the restore (dump counted {self.expected})"
            )
        if self.expected is None:
            return f"{self.table}: in the restore but not in the counts file ({self.restored} rows)"
        return f"{self.table}: {self.restored} rows restored, {self.expected} counted at dump time"


def compare_counts(
    expected: Mapping[str, int], restored: Mapping[str, int]
) -> list[CountDiff]:
    """Every table whose count differs or that only one side has, sorted by name."""
    tables = sorted(expected.keys() | restored.keys())
    return [
        CountDiff(t, expected.get(t), restored.get(t))
        for t in tables
        if expected.get(t) != restored.get(t)
    ]


def newest_good_dump(folder: Path) -> Path:
    dumps = good_dumps(folder)
    if not dumps:
        raise BackupError(f"no good dump in {folder}")
    return dumps[-1]


def _sqlalchemy_url(libpq_url: str) -> str:
    return "postgresql+asyncpg://" + libpq_url.split("://", 1)[1]


@contextmanager
def local_scratch(admin_url: str, name: str, *, keep: bool) -> Generator[str]:
    """Create a scratch database on a local server; drop it on exit unless ``keep``."""
    if not admin_url:
        raise BackupError("--target local needs RESTORE__LOCAL_ADMIN_URL")
    info = split_url(admin_url)
    host = urlparse(info.url).hostname or ""
    if "neon.tech" in host:
        raise BackupError("RESTORE__LOCAL_ADMIN_URL points at Neon; use --target neon")
    with psycopg.connect(info.url, password=info.password, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    parsed = urlparse(admin_url)
    scratch = parsed._replace(path=f"/{name}").geturl()
    try:
        yield scratch
    finally:
        if keep:
            say(f"kept scratch database: {name}")
        else:
            with psycopg.connect(
                info.url, password=info.password, autocommit=True
            ) as admin:
                admin.execute(
                    sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                        sql.Identifier(name)
                    )
                )
            say(f"dropped scratch database: {name}")


def _neonctl(args: list[str]) -> str:
    """Run neonctl with its default output and return stdout."""
    result = subprocess.run(
        ["neonctl", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise BackupError(
            f"neonctl {args[0]} {args[1]} failed: {result.stderr.strip()}"
        )
    return result.stdout


def wait_until_reachable(
    url: str,
    *,
    timeout: float = READY_TIMEOUT_SECONDS,
    pause: float = READY_PAUSE_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    """Connect to the database in ``url``, retrying every ``pause`` seconds for up to ``timeout``.

    A connection that fails, such as "database does not exist", counts as not ready yet.
    """
    info = split_url(url)
    deadline = clock() + timeout
    while True:
        try:
            with psycopg.connect(
                info.url,
                password=info.password,
                connect_timeout=READY_CONNECT_TIMEOUT_SECONDS,
            ):
                return
        except psycopg.OperationalError as e:
            error = str(e).strip()
        if clock() + pause > deadline:
            database = urlparse(info.url).path.lstrip("/")
            raise BackupError(
                f"database {database!r} not reachable after {timeout:g}s: {error}"
            )
        sleep(pause)


@contextmanager
def neon_scratch(
    settings: RestoreSettings,
    name: str,
    *,
    keep: bool,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> Generator[str]:
    """Create a scratch Neon branch with an empty database; delete it on exit unless ``keep``.

    Waits until the database accepts a connection before it yields.
    The branch also expires after a day, so a crashed run cannot leave it behind for long.
    """
    if not settings.neon_project_id:
        raise BackupError(
            "--target neon needs RESTORE__NEON_PROJECT_ID (and NEON_API_KEY)"
        )
    project = ["--project-id", settings.neon_project_id]
    expires = (datetime.now(UTC) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    create = ["branches", "create", *project, "--name", name, "--expires-at", expires]
    if settings.neon_parent_branch:
        create += ["--parent", settings.neon_parent_branch]
    _neonctl(create)
    try:
        _neonctl([
            "databases",
            "create",
            *project,
            "--branch",
            name,
            "--name",
            settings.neon_database,
            "--owner-name",
            settings.neon_role,
        ])
        url = _neonctl([
            "connection-string",
            name,
            *project,
            "--database-name",
            settings.neon_database,
            "--role-name",
            settings.neon_role,
        ]).strip()
        if not url.startswith(("postgres://", "postgresql://")):
            raise BackupError(
                "neonctl connection-string did not print a connection string"
            )
        wait_until_reachable(url, sleep=sleep, clock=clock)
        yield url
    finally:
        if keep:
            say(f"kept scratch branch: {name} (expires {expires})")
        else:
            _neonctl(["branches", "delete", name, *project])
            say(f"deleted scratch branch: {name}")


def restore(dump_path: Path, target_url: str, bin_dir: Path | None) -> None:
    info = split_url(target_url)
    pg_restore = find_tool("pg_restore", bin_dir)
    env = info.env()
    result = subprocess.run(
        [
            pg_restore,
            "--no-owner",
            "--no-privileges",
            "--exit-on-error",
            f"--dbname={info.url}",
            str(dump_path),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise BackupError(f"pg_restore failed: {result.stderr.strip()}")


def restored_counts(target_url: str) -> dict[str, int]:
    info = split_url(target_url)
    with psycopg.connect(info.url, password=info.password) as conn:
        return count_tables(conn)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return cast(tuple[str, int], s.getsockname())[1]


def boot_check(target_url: str, project_dir: Path) -> dict[str, object]:
    """Start the API against ``target_url`` and return ``/api/v1/health``; fail unless ``schema_ok``."""
    port = _free_port()
    env = {
        **os.environ,
        "DATABASE__URL": _sqlalchemy_url(target_url),
        "LOGGING__OUTPUT": "json",
    }
    env.pop("CANONICAL_HOST", None)
    log = project_dir / "backups" / f"restore-boot-{port}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    # An empty value would parse as the current folder, so name a file.
    env["LOGGING__FILE_PATH"] = str(log.with_suffix(".jsonl"))
    with log.open("w") as out:
        server = subprocess.Popen(
            ["uv", "run", "--project", str(project_dir), "uvicorn", "src.interface.api.app:app",
             "--host", "127.0.0.1", "--port", str(port)],
            cwd=project_dir, env=env, stdout=out, stderr=subprocess.STDOUT,
        )  # fmt: skip
        try:
            health = _wait_for_health(port, server)
        finally:
            server.terminate()
            try:
                server.wait(timeout=30)
            except subprocess.TimeoutExpired:
                server.kill()
    if health.get("schema_ok") is not True:
        raise BackupError(
            f"app booted but health says schema_ok={health.get('schema_ok')}: {health}"
        )
    log.unlink(missing_ok=True)
    log.with_suffix(".jsonl").unlink(missing_ok=True)
    return health


def _wait_for_health(port: int, server: subprocess.Popen[bytes]) -> dict[str, object]:
    deadline = time.monotonic() + BOOT_TIMEOUT_SECONDS
    url = f"http://127.0.0.1:{port}/api/v1/health"
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise BackupError(
                f"app exited with {server.returncode} before it answered; see backups/restore-boot-{port}.log"
            )
        try:
            return cast(dict[str, object], httpx.get(url, timeout=5).json())
        except httpx.TransportError:
            time.sleep(1)
    raise BackupError(f"app did not answer {url} within {BOOT_TIMEOUT_SECONDS}s")


def run(
    *,
    target: str,
    keep: bool,
    dump_path: Path | None = None,
    boot: bool = True,
    backup: BackupSettings | None = None,
    settings: RestoreSettings | None = None,
) -> list[str]:
    """Restore, compare, and boot. Return the lines of the report; raise on any failure."""
    backup = backup or BackupSettings()
    settings = settings or RestoreSettings()
    project_dir = Path(__file__).resolve().parents[2]
    dump_path = dump_path or newest_good_dump(backup.dir)
    expected = parse_counts(counts_path(dump_path).read_text())
    name = f"restore_{stamp(datetime.now(UTC)).lower()}"
    report = [f"dump: {dump_path.name}"]
    if target == "local":
        scratch = local_scratch(settings.local_admin_url, name, keep=keep)
    elif target == "neon":
        scratch = neon_scratch(settings, name.replace("_", "-"), keep=keep)
    else:
        raise BackupError(f"unknown target {target!r}")
    with scratch as url:
        restore(dump_path, url, backup.pg_bin_dir)
        diffs = compare_counts(expected, restored_counts(url))
        if diffs:
            raise BackupError(
                "counts differ:\n  " + "\n  ".join(d.describe() for d in diffs)
            )
        report.append(f"counts: {len(expected)} tables match")
        if boot:
            health = boot_check(url, project_dir)
            report.append(
                f"boot: schema {health.get('schema_current')}, schema_ok true"
            )
        if keep:
            report.append(f"scratch: {url.split('@')[-1]}")
    return report


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="restore-test.sh", description="Prove a backup by restoring it."
    )
    # Neon when its API key is in the environment, as for the nightly job's caller.
    default_target = "neon" if os.environ.get("NEON_API_KEY") else "local"
    parser.add_argument("--target", choices=["local", "neon"], default=default_target)
    parser.add_argument(
        "--keep", action="store_true", help="leave the scratch database for a rehearsal"
    )
    parser.add_argument(
        "dump",
        nargs="?",
        type=Path,
        help="a dump to restore (default: the newest good dump)",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        for line in run(
            target=cast(str, args.target),
            keep=cast(bool, args.keep),
            dump_path=cast(Path | None, args.dump),
        ):
            say(line)
    except BackupError as e:
        say(f"restore check failed: {e}")
        return 1
    say("restore check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
