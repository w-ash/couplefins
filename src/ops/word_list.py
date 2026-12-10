"""Refuse a commit whose added lines or message hold a word from a private list.

The repository is public. The list of words that must never enter it (names, places,
anything private to the household) lives outside the repository, at the path in
``COUPLEFINS_WORD_LIST`` or, by default, ``~/.config/couplefins/private-words.txt``. One
entry per line; blank lines and lines starting with ``#`` are ignored. An entry matches
case-insensitively as a whole word or phrase, so "ann" does not match "annual".

A hit names the file and line, and the entry's number in the list, never the entry
itself, so the hook's output repeats nothing private. With no list found, the hook says
so and passes, as in CI or a contributor's clone. A list inside the repository fails the
hook: it would be one ``git add`` away from being published.

Run by pre-commit (``.pre-commit-config.yaml``):

    python -m src.ops.word_list --staged          # pre-commit stage
    python -m src.ops.word_list --message FILE    # commit-msg stage
"""

import argparse
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import cast

ENV_VAR = "COUPLEFINS_WORD_LIST"
DEFAULT_LIST = Path("~/.config/couplefins/private-words.txt")
_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


@dataclass(frozen=True)
class Hit:
    where: str
    line: int
    entry: int

    def describe(self) -> str:
        return f"{self.where}:{self.line}: matches word-list entry {self.entry}"


def list_path() -> Path:
    return Path(os.environ.get(ENV_VAR) or DEFAULT_LIST).expanduser()


def read_entries(text: str) -> list[str]:
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def compile_entries(entries: Sequence[str]) -> list[re.Pattern[str]]:
    return [
        re.compile(rf"(?<![0-9A-Za-z]){re.escape(e)}(?![0-9A-Za-z])", re.IGNORECASE)
        for e in entries
    ]


def scan_lines(
    lines: Iterable[tuple[str, int, str]], patterns: Sequence[re.Pattern[str]]
) -> list[Hit]:
    """Every (where, line number, text) that holds an entry, one hit per line and entry."""
    return [
        Hit(where, number, index + 1)
        for where, number, text in lines
        for index, pattern in enumerate(patterns)
        if pattern.search(text)
    ]


def added_lines(diff: str) -> list[tuple[str, int, str]]:
    """The added lines of a unified diff (``-U0``) as (file, line number, text)."""
    found: list[tuple[str, int, str]] = []
    current = ""
    number = 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            current = raw[6:] if raw.startswith("+++ b/") else raw[4:]
        elif match := _HUNK.match(raw):
            number = int(match.group(1))
        elif raw.startswith("+"):
            found.append((current, number, raw[1:]))
            number += 1
    return found


def message_lines(text: str) -> list[tuple[str, int, str]]:
    """A commit message's lines, without git's comment lines."""
    return [
        ("commit message", n, line)
        for n, line in enumerate(text.splitlines(), start=1)
        if not line.startswith("#")
    ]


def repo_root() -> Path:
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=True,
    )
    return Path(out.stdout.strip()).resolve()


def staged_diff() -> str:
    out = subprocess.run(
        ["git", "diff", "--cached", "-U0", "--no-color", "--no-ext-diff"],
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refuse private words in a commit.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true", help="check the staged diff")
    group.add_argument("--message", type=Path, help="check a commit message file")
    args = parser.parse_args(argv)
    path = list_path()
    if path.resolve().is_relative_to(repo_root()):
        print(
            f"word list {path} is inside the repository; move it outside",
            file=sys.stderr,
        )
        return 1
    if not path.is_file():
        print(f"word-list check skipped: no list at {path}", file=sys.stderr)
        return 0
    patterns = compile_entries(read_entries(path.read_text()))
    message = cast(Path | None, args.message)
    lines = (
        message_lines(message.read_text())
        if message is not None
        else added_lines(staged_diff())
    )
    hits = scan_lines(lines, patterns)
    for hit in hits:
        print(hit.describe(), file=sys.stderr)
    if hits:
        print("commit refused: private words found (see above)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
