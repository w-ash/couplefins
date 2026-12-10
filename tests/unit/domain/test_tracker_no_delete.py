"""Rule 7: nothing in the work tracker is deleted. A grep gate over the tracker's code."""

from pathlib import Path
import re

_SRC = Path(__file__).resolve().parents[3] / "src"
TRACKER_FILES = (
    "domain/entities/work.py",
    "domain/work_graph.py",
    "domain/work_status.py",
    "domain/repositories/tracker_repository.py",
    "infrastructure/persistence/models/work_models.py",
    "infrastructure/persistence/repositories/tracker_repository.py",
    "application/use_cases/_shared/tracker_writes.py",
    "application/chat/tracker_tools.py",
    "interface/api/routes/work.py",
    "interface/api/schemas/work.py",
    "interface/api/schemas/tracker_ext.py",
)
TRACKER_DIRS = ("application/use_cases/work",)
_DELETE = re.compile(r"\bdelete\(|\bDELETE\b|\.delete\b|sa_delete|@router\.delete")


def tracker_sources() -> list[Path]:
    files = [_SRC / f for f in TRACKER_FILES]
    for d in TRACKER_DIRS:
        files.extend(sorted((_SRC / d).rglob("*.py")))
    return files


def deletes_in(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if _DELETE.search(line)]


def test_tracker_code_has_no_delete() -> None:
    found = {
        str(path.relative_to(_SRC)): hits
        for path in tracker_sources()
        if (hits := deletes_in(path.read_text()))
    }
    assert found == {}


def test_the_gate_catches_a_delete() -> None:
    assert deletes_in("    await self._session.delete(model)")
    assert deletes_in('    await session.execute(text("DELETE FROM work_items"))')
    assert deletes_in("    stmt = sa_delete(WorkItemModel)")
    assert not deletes_in("    # Nothing is deleted: items end Done or Dropped.")


def test_every_tracker_file_exists() -> None:
    assert all(p.exists() for p in tracker_sources())


def test_tracker_repositories_have_no_delete_method() -> None:
    from src.infrastructure.persistence.repositories import tracker_repository as repos

    classes = [
        c
        for c in vars(repos).values()
        if isinstance(c, type) and c.__module__ == repos.__name__
    ]
    assert classes
    assert [c.__name__ for c in classes if hasattr(c, "delete")] == []
