from pathlib import Path
import subprocess

import pytest

from src.ops import word_list
from src.ops.word_list import (
    Hit,
    added_lines,
    compile_entries,
    message_lines,
    read_entries,
    scan_lines,
)

REPO = Path(__file__).resolve().parents[2]


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    words = tmp_path / "words.txt"
    words.write_text("# private\nZebulon\nmaple street\n")
    monkeypatch.setenv(word_list.ENV_VAR, str(words))
    monkeypatch.chdir(root)
    return root


def test_entries_skip_blanks_and_comments() -> None:
    assert read_entries("# c\n\n  Alpha \nbeta gamma\n") == ["Alpha", "beta gamma"]


def test_whole_word_case_insensitive() -> None:
    patterns = compile_entries(["ann", "maple street"])
    lines = [
        ("f", 1, "Annual report"),
        ("f", 2, "ANN wrote"),
        ("f", 3, "1 Maple Street"),
    ]
    assert scan_lines(lines, patterns) == [Hit("f", 2, 1), Hit("f", 3, 2)]


def test_added_lines_track_files_and_numbers() -> None:
    diff = (
        "diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1,0 +3,2 @@\n+one\n+two\n"
        "diff --git a/y b/y\n--- /dev/null\n+++ b/y\n@@ -0,0 +1 @@\n+three\n"
    )
    assert added_lines(diff) == [("x", 3, "one"), ("x", 4, "two"), ("y", 1, "three")]


def test_message_skips_git_comments() -> None:
    assert message_lines("feat: x\n# Zebulon\nbody") == [
        ("commit message", 1, "feat: x"),
        ("commit message", 3, "body"),
    ]


def test_staged_line_with_listed_word_fails_naming_file_and_line(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "notes.md").write_text("fine\nmet zebulon today\n")
    _git(repo, "add", "notes.md")
    assert word_list.main(["--staged"]) == 1
    err = capsys.readouterr().err
    assert "notes.md:2: matches word-list entry 1" in err
    assert "zebulon" not in err.lower()


def test_clean_staged_diff_passes(repo: Path) -> None:
    (repo / "notes.md").write_text("nothing private\n")
    _git(repo, "add", "notes.md")
    assert word_list.main(["--staged"]) == 0


def test_message_with_listed_word_fails(repo: Path) -> None:
    msg = repo.parent / "MSG"
    msg.write_text("feat: move to Maple Street\n")
    assert word_list.main(["--message", str(msg)]) == 1


def test_list_inside_repository_fails(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    inside = repo / "private-words.txt"
    inside.write_text("x\n")
    monkeypatch.setenv(word_list.ENV_VAR, str(inside))
    assert word_list.main(["--staged"]) == 1
    assert "inside the repository" in capsys.readouterr().err


def test_no_list_passes_and_says_so(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(word_list.ENV_VAR, str(repo.parent / "missing.txt"))
    assert word_list.main(["--staged"]) == 0
    assert "skipped" in capsys.readouterr().err


def test_no_word_list_file_is_tracked() -> None:
    tracked = _git(REPO, "ls-files").splitlines()
    offenders = [
        p
        for p in tracked
        if Path(p).name == "private-words.txt" or "word-list" in Path(p).name
    ]
    assert offenders == []
