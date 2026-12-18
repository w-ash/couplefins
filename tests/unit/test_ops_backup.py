from contextlib import AbstractContextManager, nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
import re
import shutil
import subprocess

import psycopg
import pytest

from src.ops.backup import (
    BackupError,
    BackupSettings,
    copy_off_machine,
    counts_path,
    format_counts,
    good_dumps,
    parse_counts,
    prune,
    prune_copies,
    split_url,
    to_prune,
)
from src.ops.restore_check import (
    READY_PAUSE_SECONDS,
    READY_TIMEOUT_SECONDS,
    CountDiff,
    RestoreSettings,
    compare_counts,
    neon_scratch,
)

REPO = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 9, 12, tzinfo=UTC)


def _make_dump(folder: Path, day: int, *, counts: bool = True, size: int = 10) -> Path:
    path = folder / f"couplefins-202612{day:02d}T030000Z.dump"
    path.write_bytes(b"x" * size)
    if counts:
        counts_path(path).write_text("public.alembic_version\t1\n")
    return path


class TestSplitUrl:
    def test_strips_driver_and_password(self) -> None:
        info = split_url(
            "postgresql+asyncpg://alice:s%40cret@db.example:5432/app?sslmode=require"
        )
        assert info.url == "postgresql://alice@db.example:5432/app?sslmode=require"
        assert info.password == "s@cret"
        assert "s@cret" not in info.url

    def test_refuses_pooled_endpoint(self) -> None:
        with pytest.raises(BackupError, match="pooled"):
            split_url("postgresql://u:p@ep-x-pooler.example.neon.tech/db")

    def test_refuses_empty_url(self) -> None:
        with pytest.raises(BackupError, match="BACKUP__DATABASE_URL"):
            split_url("")


class TestCounts:
    def test_round_trip(self) -> None:
        counts = {"public.b": 2, "public.a": 0}
        assert parse_counts(format_counts(counts)) == counts
        assert format_counts(counts).startswith("public.a\t0\n")

    def test_compare_names_missing_and_different_tables(self) -> None:
        diffs = compare_counts(
            {"public.a": 1, "public.b": 2}, {"public.b": 3, "public.c": 0}
        )
        assert diffs == [
            CountDiff("public.a", 1, None),
            CountDiff("public.b", 2, 3),
            CountDiff("public.c", None, 0),
        ]
        assert "public.a: missing from the restore" in diffs[0].describe()

    def test_compare_equal_is_empty(self) -> None:
        assert compare_counts({"public.a": 1}, {"public.a": 1}) == []


class TestPrune:
    def test_keeps_seven_newest_whatever_their_age(self) -> None:
        dumps = [Path(f"couplefins-{i:02d}.dump") for i in range(10)]
        ancient = (NOW - timedelta(days=400)).timestamp()
        doomed = to_prune(
            dumps,
            keep=7,
            retention_days=7,
            now=NOW,
            mtimes=dict.fromkeys(dumps, ancient),
        )
        assert doomed == dumps[:3]

    def test_keeps_older_dumps_inside_retention(self) -> None:
        dumps = [Path(f"couplefins-{i:02d}.dump") for i in range(10)]
        recent = (NOW - timedelta(days=2)).timestamp()
        assert (
            to_prune(
                dumps,
                keep=7,
                retention_days=7,
                now=NOW,
                mtimes=dict.fromkeys(dumps, recent),
            )
            == []
        )

    def test_prune_ignores_dumps_without_counts(self, tmp_path: Path) -> None:
        good = [_make_dump(tmp_path, d) for d in range(1, 10)]
        stray = _make_dump(tmp_path, 10, counts=False)
        assert good_dumps(tmp_path) == good
        tomorrow = datetime.now(UTC) + timedelta(days=1)
        pruned = prune(tmp_path, keep=7, retention_days=0, now=tomorrow)
        assert pruned == good[:2]
        assert stray.exists()
        assert not counts_path(good[0]).exists()

    def test_prune_copies_keeps_newest(self, tmp_path: Path) -> None:
        for d in range(1, 6):
            _make_dump(tmp_path, d)
        pruned = prune_copies(tmp_path, keep=3)
        assert [p.name for p in pruned] == [
            "couplefins-20261201T030000Z.dump",
            "couplefins-20261202T030000Z.dump",
        ]
        assert len(list(tmp_path.glob("*.counts.tsv"))) == 3


class TestCopyOffMachine:
    def test_copy_has_same_name_and_size(self, tmp_path: Path) -> None:
        local, remote = tmp_path / "local", tmp_path / "remote"
        local.mkdir()
        remote.mkdir()
        dump = _make_dump(local, 1, size=1000)
        copied = copy_off_machine(dump, BackupSettings(copy_dir=remote))
        assert [p.name for p in copied] == [dump.name, counts_path(dump).name]
        assert copied[0].stat().st_size == dump.stat().st_size

    def test_missing_folder_fails(self, tmp_path: Path) -> None:
        dump = _make_dump(tmp_path, 1)
        with pytest.raises(BackupError, match="not mounted"):
            copy_off_machine(dump, BackupSettings(copy_dir=tmp_path / "gone"))

    @pytest.mark.skipif(shutil.which("age") is None, reason="age not installed")
    def test_encrypts_with_age(self, tmp_path: Path) -> None:
        key = tmp_path / "key.txt"
        subprocess.run(["age-keygen", "-o", str(key)], check=True, capture_output=True)
        recipients = tmp_path / "recipients.txt"
        recipients.write_text(
            subprocess.run(
                ["age-keygen", "-y", str(key)],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
        )
        local, remote = tmp_path / "local", tmp_path / "remote"
        local.mkdir()
        remote.mkdir()
        dump = _make_dump(local, 1, size=500)
        copied = copy_off_machine(
            dump, BackupSettings(copy_dir=remote, age_recipients_file=recipients)
        )
        assert copied[0].name == f"{dump.name}.age"
        plain = subprocess.run(
            ["age", "-d", "-i", str(key), str(copied[0])],
            check=True,
            capture_output=True,
        )
        assert plain.stdout == dump.read_bytes()
        assert not list(local.glob(".*.age"))


def test_no_database_host_user_or_name_in_scripts() -> None:
    text = "\n".join(
        p.read_text()
        for p in (REPO / "scripts").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    )
    assert not re.search(r"ep-[a-z]+-[a-z]+-[a-z0-9]+", text), (
        "a Neon endpoint is named in scripts/"
    )
    assert "neondb_owner" not in text
    assert "NEON_HOST=" not in text


class TestNeonScratch:
    URL = "postgresql://user:pw@host.example/db"

    @staticmethod
    def _fake(monkeypatch: pytest.MonkeyPatch, cs_output: str) -> list[list[str]]:
        calls: list[list[str]] = []

        def run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            calls.append(cmd)
            out = cs_output if cmd[1] == "connection-string" else ""
            return subprocess.CompletedProcess(cmd, 0, out, "")

        monkeypatch.setattr(subprocess, "run", run)
        monkeypatch.setattr(psycopg, "connect", lambda *_a, **_k: nullcontext())
        return calls

    @staticmethod
    def _probe(monkeypatch: pytest.MonkeyPatch, failures: int | None) -> list[str]:
        """Fake the probe: fail ``failures`` times (always when None), then connect."""
        events: list[str] = []

        def connect(*_a: object, **_k: object) -> AbstractContextManager[None]:
            events.append("probe")
            if failures is None or events.count("probe") <= failures:
                raise psycopg.OperationalError('database "db" does not exist')
            return nullcontext()

        monkeypatch.setattr(psycopg, "connect", connect)
        return events

    @staticmethod
    def _settings() -> RestoreSettings:
        return RestoreSettings(neon_project_id="proj-1")

    def test_plain_string_with_newline_is_accepted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = self._fake(monkeypatch, self.URL + "\n")
        with neon_scratch(self._settings(), "scratch", keep=False) as url:
            assert url == self.URL
        assert all("--output" not in c for c in calls)
        assert calls[-1][1:3] == ["branches", "delete"]

    def test_non_connection_string_raises_and_branch_is_deleted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = self._fake(monkeypatch, "oops\n")
        with (
            pytest.raises(BackupError, match="neonctl connection-string"),
            neon_scratch(self._settings(), "scratch", keep=False),
        ):
            pytest.fail("body must not run")
        assert calls[-1][1:3] == ["branches", "delete"]

    def test_waits_for_the_database_before_the_restore(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = self._fake(monkeypatch, self.URL)
        events = self._probe(monkeypatch, failures=2)
        sleeps: list[float] = []
        with neon_scratch(
            self._settings(), "scratch", keep=False, sleep=sleeps.append
        ) as url:
            events.append("restore")
            assert url == self.URL
        assert events == ["probe", "probe", "probe", "restore"]
        assert sleeps == [READY_PAUSE_SECONDS] * 2
        assert calls[-1][1:3] == ["branches", "delete"]

    def test_database_never_ready_raises_and_branch_is_deleted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = self._fake(monkeypatch, self.URL)
        events = self._probe(monkeypatch, failures=None)
        now = [0.0]

        def sleep(seconds: float) -> None:
            now[0] += seconds

        with (
            pytest.raises(BackupError, match=r"database 'db' not reachable after 60s"),
            neon_scratch(
                self._settings(),
                "scratch",
                keep=False,
                sleep=sleep,
                clock=lambda: now[0],
            ),
        ):
            pytest.fail("body must not run")
        assert now[0] == READY_TIMEOUT_SECONDS
        assert len(events) == READY_TIMEOUT_SECONDS // READY_PAUSE_SECONDS + 1
        assert calls[-1][1:3] == ["branches", "delete"]

    def test_ready_database_does_not_sleep(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._fake(monkeypatch, self.URL)
        events = self._probe(monkeypatch, failures=0)
        sleeps: list[float] = []
        with neon_scratch(self._settings(), "scratch", keep=False, sleep=sleeps.append):
            pass
        assert events == ["probe"]
        assert sleeps == []
