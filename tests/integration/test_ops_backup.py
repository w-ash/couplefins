"""Backup and restore check against the local test server.

Each test makes its own databases on the server behind ``TEST_DATABASE__URL`` and drops
them, so the shared test database is untouched. Skipped when no PostgreSQL client tools
as new as the server are found (set ``BACKUP__PG_BIN_DIR`` to point at them).
"""

from collections.abc import Iterator
from datetime import UTC, datetime
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlparse
import uuid

import psycopg
from psycopg import sql
import pytest

from src.infrastructure.persistence.database.db_connection import run_migrations
from src.ops import restore_check
from src.ops.backup import (
    BackupError,
    BackupSettings,
    counts_path,
    dump,
    good_dumps,
    parse_counts,
    split_url,
)


def _admin_url() -> str:
    url = os.environ.get("TEST_DATABASE__URL", "")
    if not url:
        pytest.skip("TEST_DATABASE__URL not set")
    return urlparse(url)._replace(path="/postgres").geturl()


def _bin_dir() -> Path:
    configured = os.environ.get("BACKUP__PG_BIN_DIR")
    found = Path(configured) if configured else None
    if found is None:
        for candidate in ("/opt/homebrew/opt/libpq/bin", "/usr/local/opt/libpq/bin"):
            if Path(candidate, "pg_dump").exists():
                found = Path(candidate)
                break
    if found is None and (which := shutil.which("pg_dump")):
        found = Path(which).parent
    if found is None:
        pytest.skip("pg_dump not found")
    version = subprocess.run(
        [str(found / "pg_dump"), "--version"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    info = split_url(_admin_url())
    with psycopg.connect(info.url, password=info.password) as conn:
        server_major = conn.info.server_version // 10000
    if int(version.split()[-1].split(".")[0]) < server_major:
        pytest.skip(f"pg_dump older than server {server_major}")
    return found


def _with_db(name: str) -> str:
    return urlparse(_admin_url())._replace(path=f"/{name}").geturl()


def _exec_admin(statement: sql.Composable) -> None:
    info = split_url(_admin_url())
    with psycopg.connect(info.url, password=info.password, autocommit=True) as conn:
        conn.execute(statement)


def _scratch_left(capsys: pytest.CaptureFixture[str]) -> bool:
    """Whether the scratch database the run named as dropped is still on the server.

    Other runs may create or drop databases on the same server meanwhile, so the check
    looks at this run's database only.
    """
    (name,) = re.findall(r"dropped scratch database: (\S+)", capsys.readouterr().err)
    info = split_url(_admin_url())
    with psycopg.connect(info.url, password=info.password) as conn:
        query = "SELECT 1 FROM pg_database WHERE datname = %s"
        return conn.execute(query, (name,)).fetchone() is not None


@pytest.fixture
def source_db() -> Iterator[str]:
    """A migrated database with a few rows, dropped afterwards."""
    name = f"bk_src_{uuid.uuid4().hex[:8]}"
    _exec_admin(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = _with_db(name)
    run_migrations(url.replace("+asyncpg", "+psycopg"))
    info = split_url(url)
    with psycopg.connect(info.url, password=info.password, autocommit=True) as conn:
        conn.execute("CREATE TABLE public.marker (n int)")
        conn.execute("INSERT INTO public.marker SELECT generate_series(1, 3)")
    yield url
    _exec_admin(
        sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
    )


@pytest.fixture
def settings(tmp_path: Path, source_db: str) -> BackupSettings:
    return BackupSettings(
        database_url=source_db,
        dir=tmp_path / "backups",
        min_bytes=1,
        pg_bin_dir=_bin_dir(),
    )


def _no_files(folder: Path) -> bool:
    return not folder.exists() or not any(folder.iterdir())


class TestBackup:
    def test_good_run_writes_dump_and_counts(self, settings: BackupSettings) -> None:
        path = dump(settings, datetime.now(UTC))
        counts = parse_counts(counts_path(path).read_text())
        assert counts["public.alembic_version"] == 1
        assert counts["public.marker"] == 3
        assert good_dumps(settings.dir) == [path]

    def test_wrong_password_fails_and_leaves_no_file(
        self, settings: BackupSettings
    ) -> None:
        bad = settings.model_copy(
            update={
                "database_url": settings.database_url.replace(":couplefins@", ":wrong@")
            }
        )
        with pytest.raises(BackupError, match="cannot connect"):
            dump(bad, datetime.now(UTC))
        assert _no_files(settings.dir)

    def test_unreachable_server_fails(self, settings: BackupSettings) -> None:
        port = urlparse(settings.database_url).port
        bad = settings.model_copy(
            update={"database_url": settings.database_url.replace(f":{port}/", ":1/")}
        )
        with pytest.raises(BackupError, match="cannot connect"):
            dump(bad, datetime.now(UTC))
        assert _no_files(settings.dir)

    def test_missing_pg_dump_fails(
        self, settings: BackupSettings, tmp_path: Path
    ) -> None:
        empty = tmp_path / "no-tools"
        empty.mkdir()
        with pytest.raises(BackupError, match="pg_dump not found"):
            dump(
                settings.model_copy(update={"pg_bin_dir": empty}),
                datetime.now(UTC),
            )
        assert _no_files(settings.dir)

    def test_dump_below_floor_fails(self, settings: BackupSettings) -> None:
        with pytest.raises(BackupError, match="below the floor"):
            dump(
                settings.model_copy(update={"min_bytes": 10**9}),
                datetime.now(UTC),
            )
        assert _no_files(settings.dir)

    def test_database_without_alembic_version_fails(
        self, settings: BackupSettings
    ) -> None:
        info = split_url(settings.database_url)
        with psycopg.connect(info.url, password=info.password, autocommit=True) as conn:
            conn.execute("DELETE FROM alembic_version")
        with pytest.raises(BackupError, match="alembic_version"):
            dump(settings, datetime.now(UTC))
        assert _no_files(settings.dir)


class TestRestoreCheck:
    def _run(self, settings: BackupSettings, **kwargs: object) -> list[str]:
        return restore_check.run(
            target="local",
            keep=False,
            boot=bool(kwargs.get("boot")),
            backup=settings,
            settings=restore_check.RestoreSettings(local_admin_url=_admin_url()),
        )

    def test_restore_matches_counts_and_drops_scratch(
        self, settings: BackupSettings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        dump(settings, datetime.now(UTC))
        report = self._run(settings)
        assert any("tables match" in line for line in report)
        assert not _scratch_left(capsys)

    def test_missing_table_fails_naming_it_and_drops_scratch(
        self, settings: BackupSettings, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = dump(settings, datetime.now(UTC))
        counts = counts_path(path)
        counts.write_text(counts.read_text() + "public.lost_table\t4\n")
        with pytest.raises(
            BackupError, match=r"public\.lost_table: missing from the restore"
        ):
            self._run(settings)
        assert not _scratch_left(capsys)

    @pytest.mark.slow
    def test_app_boots_on_restore(self, settings: BackupSettings) -> None:
        dump(settings, datetime.now(UTC))
        report = self._run(settings, boot=True)
        assert any("schema_ok true" in line for line in report)
