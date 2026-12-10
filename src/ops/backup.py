"""Back up the database with pg_dump, and refuse any dump that is not a real backup.

Run it with ``scripts/backup-neon.sh``. A dump is kept only when all of these hold:

- ``pg_dump`` exits 0;
- the file is at least ``BACKUP__MIN_BYTES`` long;
- ``pg_restore --list`` can read it;
- the database had an ``alembic_version`` row, so it is this app's database.

Row counts per table come from the same snapshot as the dump, so the restore check
compares like with like. They go to ``couplefins-<timestamp>.counts.tsv`` beside the
dump. A dump with no counts file is not a good dump, and the prune ignores it.
"""

import argparse
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import cast
from urllib.parse import unquote, urlparse, urlunparse

import psycopg
from psycopg import sql
from pydantic_settings import BaseSettings, SettingsConfigDict

DUMP_PREFIX = "couplefins-"
DUMP_SUFFIX = ".dump"
COUNTS_SUFFIX = ".counts.tsv"
PARTIAL_SUFFIX = ".partial"

# Schemas that are not the app's data. Neon manages neon_auth itself.
EXCLUDED_SCHEMAS = ("pg_catalog", "information_schema", "pg_toast", "neon_auth")


class BackupError(Exception):
    """A backup or restore step failed. The message is the reason for the operator."""


class BackupSettings(BaseSettings):
    """Backup settings from the environment or ``.env`` (prefix ``BACKUP__``)."""

    model_config = SettingsConfigDict(
        env_prefix="BACKUP__",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Direct (not pooled) endpoint: pg_dump does not work through the pooler.
    database_url: str = ""
    dir: Path = Path("backups")
    # An empty schema of this app dumps to about 40 KiB in custom format, so a
    # smaller file is a failed dump.
    min_bytes: int = 64 * 1024
    keep: int = 7
    retention_days: int = 7
    # Folder off this machine (a mounted drive or a synced folder). Empty: no copy.
    copy_dir: Path | None = None
    copy_keep: int = 30
    # age recipients file. Set: the copy off the machine is encrypted with age.
    age_recipients_file: Path | None = None
    # Folder that holds pg_dump, pg_restore, and psql. Empty: use PATH.
    pg_bin_dir: Path | None = None


@dataclass(frozen=True)
class Conninfo:
    """A libpq URL with the password apart, so no password reaches a process list."""

    url: str
    password: str | None

    def env(self) -> dict[str, str]:
        env = dict(os.environ)
        if self.password is not None:
            env["PGPASSWORD"] = self.password
        return env


def split_url(url: str) -> Conninfo:
    """Return a libpq URL without the SQLAlchemy driver or the password."""
    if not url:
        raise BackupError("no database URL: set BACKUP__DATABASE_URL")
    parsed = urlparse(url)
    scheme = parsed.scheme.split("+", 1)[0]
    if scheme not in {"postgresql", "postgres"}:
        raise BackupError(f"not a PostgreSQL URL (scheme {parsed.scheme!r})")
    if "-pooler" in (parsed.hostname or ""):
        raise BackupError("the URL is a pooled endpoint; pg_dump needs the direct one")
    netloc = parsed.hostname or ""
    if parsed.username:
        netloc = f"{parsed.username}@{netloc}"
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    password = unquote(parsed.password) if parsed.password is not None else None
    return Conninfo(
        urlunparse(parsed._replace(scheme="postgresql", netloc=netloc)), password
    )


def find_tool(name: str, bin_dir: Path | None) -> str:
    """Return the path of a PostgreSQL client tool, or fail with the reason."""
    if bin_dir is not None:
        candidate = bin_dir / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
        raise BackupError(f"{name} not found in BACKUP__PG_BIN_DIR ({bin_dir})")
    found = shutil.which(name)
    if found is None:
        raise BackupError(
            f"{name} not found on PATH; install the PostgreSQL client or set BACKUP__PG_BIN_DIR"
        )
    return found


def stamp(now: datetime) -> str:
    return now.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def format_counts(counts: Mapping[str, int]) -> str:
    return "".join(f"{table}\t{rows}\n" for table, rows in sorted(counts.items()))


def parse_counts(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        table, rows = line.split("\t")
        counts[table] = int(rows)
    return counts


def count_tables(conn: psycopg.Connection) -> dict[str, int]:
    """Count the rows of every table outside the excluded schemas."""
    tables = conn.execute(
        "SELECT schemaname, tablename FROM pg_tables WHERE NOT (schemaname = ANY(%s))",
        (list(EXCLUDED_SCHEMAS),),
    ).fetchall()
    counts: dict[str, int] = {}
    for schema, table in cast(list[tuple[str, str]], tables):
        query = sql.SQL("SELECT count(*) FROM {}.{}").format(
            sql.Identifier(schema), sql.Identifier(table)
        )
        row = conn.execute(query).fetchone()
        counts[f"{schema}.{table}"] = int(cast(int, row[0])) if row else 0
    return counts


def _run(
    args: Sequence[str], env: Mapping[str, str]
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, env=dict(env), capture_output=True, text=True, check=False
    )


def _tool_error(tool: str, result: subprocess.CompletedProcess[str]) -> BackupError:
    detail = (result.stderr or result.stdout).strip().splitlines()
    reason = detail[-1] if detail else f"exit {result.returncode}"
    return BackupError(f"{tool} failed: {reason}")


def check_dump(path: Path, pg_restore: str, min_bytes: int) -> None:
    """Fail unless the dump is above the floor and pg_restore can read its table of contents."""
    size = path.stat().st_size
    if size < min_bytes:
        raise BackupError(f"dump is {size} bytes, below the floor of {min_bytes}")
    listing = _run([pg_restore, "--list", str(path)], os.environ)
    if listing.returncode != 0:
        raise _tool_error("pg_restore --list", listing)
    if "TABLE DATA public alembic_version" not in listing.stdout:
        raise BackupError("dump has no alembic_version data: not this app's database")


def dump(settings: BackupSettings, now: datetime) -> Path:
    """Write one good dump and its counts file into ``settings.dir``. Return the dump's path."""
    info = split_url(settings.database_url)
    pg_dump = find_tool("pg_dump", settings.pg_bin_dir)
    pg_restore = find_tool("pg_restore", settings.pg_bin_dir)
    settings.dir.mkdir(parents=True, exist_ok=True)
    name = f"{DUMP_PREFIX}{stamp(now)}"
    final_dump = settings.dir / f"{name}{DUMP_SUFFIX}"
    final_counts = settings.dir / f"{name}{COUNTS_SUFFIX}"
    tmp_dump = settings.dir / f".{name}{DUMP_SUFFIX}{PARTIAL_SUFFIX}"
    tmp_counts = settings.dir / f".{name}{COUNTS_SUFFIX}{PARTIAL_SUFFIX}"
    try:
        try:
            conn = psycopg.connect(info.url, password=info.password, connect_timeout=15)
        except psycopg.Error as e:
            raise BackupError(
                f"cannot connect: {str(e).strip().splitlines()[-1]}"
            ) from e
        with conn:
            # The counts and pg_dump read one exported snapshot, so they agree.
            conn.set_isolation_level(psycopg.IsolationLevel.REPEATABLE_READ)
            conn.set_read_only(True)
            row = conn.execute("SELECT pg_export_snapshot()").fetchone()
            snapshot = str(cast(str, row[0])) if row else ""
            counts = count_tables(conn)
            if counts.get("public.alembic_version", 0) < 1:
                raise BackupError(
                    "database has no alembic_version row: not this app's database"
                )
            result = _run(
                [
                    pg_dump,
                    "--format=custom",
                    "--no-owner",
                    "--no-privileges",
                    "--exclude-schema=neon_auth",
                    f"--snapshot={snapshot}",
                    f"--file={tmp_dump}",
                    f"--dbname={info.url}",
                ],
                info.env(),
            )
            if result.returncode != 0:
                raise _tool_error("pg_dump", result)
        check_dump(tmp_dump, pg_restore, settings.min_bytes)
        tmp_counts.write_text(format_counts(counts))
        # Counts first: a dump file on disk always has its counts beside it.
        tmp_counts.replace(final_counts)
        tmp_dump.replace(final_dump)
    finally:
        tmp_dump.unlink(missing_ok=True)
        tmp_counts.unlink(missing_ok=True)
    return final_dump


def good_dumps(folder: Path) -> list[Path]:
    """Dumps that have a counts file, oldest first (the names sort by time)."""
    if not folder.is_dir():
        return []
    dumps = folder.glob(f"{DUMP_PREFIX}*{DUMP_SUFFIX}")
    return sorted(p for p in dumps if counts_path(p).is_file())


def counts_path(dump_path: Path) -> Path:
    return dump_path.with_name(dump_path.name.removesuffix(DUMP_SUFFIX) + COUNTS_SUFFIX)


def to_prune(
    dumps: Sequence[Path],
    *,
    keep: int,
    retention_days: int,
    now: datetime,
    mtimes: Mapping[Path, float],
) -> list[Path]:
    """Dumps past retention, never one of the ``keep`` newest."""
    cutoff = (now - timedelta(days=retention_days)).timestamp()
    older = dumps[: max(len(dumps) - keep, 0)]
    return [p for p in older if mtimes[p] < cutoff]


def prune(folder: Path, *, keep: int, retention_days: int, now: datetime) -> list[Path]:
    dumps = good_dumps(folder)
    doomed = to_prune(
        dumps,
        keep=keep,
        retention_days=retention_days,
        now=now,
        mtimes={p: p.stat().st_mtime for p in dumps},
    )
    for path in doomed:
        counts_path(path).unlink(missing_ok=True)
        path.unlink()
    return doomed


def _copy_checked(source: Path, target: Path) -> None:
    partial = target.with_name(f".{target.name}{PARTIAL_SUFFIX}")
    try:
        shutil.copyfile(source, partial)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    if target.stat().st_size != source.stat().st_size:
        raise BackupError(
            f"copy of {source.name} is {target.stat().st_size} bytes, not {source.stat().st_size}"
        )


def copy_off_machine(dump_path: Path, settings: BackupSettings) -> list[Path]:
    """Copy a good dump and its counts file to ``copy_dir``; encrypt the dump if age is set."""
    dest = settings.copy_dir
    if dest is None:
        return []
    if not dest.is_dir():
        raise BackupError(f"copy folder {dest} does not exist or is not mounted")
    sources = [dump_path, counts_path(dump_path)]
    if settings.age_recipients_file is not None:
        age = shutil.which("age")
        if age is None:
            raise BackupError(
                "BACKUP__AGE_RECIPIENTS_FILE is set but age is not installed"
            )
        encrypted = dump_path.with_name(f".{dump_path.name}.age")
        result = _run(
            [
                age,
                "--recipients-file",
                str(settings.age_recipients_file),
                "--output",
                str(encrypted),
                str(dump_path),
            ],
            os.environ,
        )
        if result.returncode != 0:
            encrypted.unlink(missing_ok=True)
            raise _tool_error("age", result)
        sources[0] = encrypted
    copied: list[Path] = []
    try:
        for source in sources:
            target = dest / source.name.lstrip(".")
            _copy_checked(source, target)
            copied.append(target)
    finally:
        if sources[0] != dump_path:
            sources[0].unlink(missing_ok=True)
    return copied


def prune_copies(folder: Path, keep: int) -> list[Path]:
    """Keep the newest ``keep`` copies in the off-machine folder."""
    copies = sorted(folder.glob(f"{DUMP_PREFIX}*{DUMP_SUFFIX}*"))
    doomed = copies[: max(len(copies) - keep, 0)]
    for path in doomed:
        stem = path.name.split(DUMP_SUFFIX, 1)[0]
        (folder / f"{stem}{COUNTS_SUFFIX}").unlink(missing_ok=True)
        path.unlink()
    return doomed


def run(
    settings: BackupSettings, *, off_machine: bool, now: datetime | None = None
) -> Path:
    now = now or datetime.now(UTC)
    dump_path = dump(settings, now)
    say(f"dump: {dump_path} ({dump_path.stat().st_size} bytes)")
    for pruned in prune(
        settings.dir,
        keep=settings.keep,
        retention_days=settings.retention_days,
        now=now,
    ):
        say(f"pruned: {pruned.name}")
    if off_machine:
        if settings.copy_dir is None:
            raise BackupError("--off-machine needs BACKUP__COPY_DIR")
        for copied in copy_off_machine(dump_path, settings):
            say(f"copied: {copied} ({copied.stat().st_size} bytes)")
        for pruned in prune_copies(settings.copy_dir, settings.copy_keep):
            say(f"pruned copy: {pruned.name}")
    return dump_path


def say(message: str) -> None:
    print(message, file=sys.stderr)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="backup-neon.sh", description="Back up the database with pg_dump."
    )
    parser.add_argument(
        "--off-machine",
        action="store_true",
        help="also copy the dump to BACKUP__COPY_DIR",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        run(BackupSettings(), off_machine=cast(bool, args.off_machine))
    except BackupError as e:
        say(f"backup failed: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
