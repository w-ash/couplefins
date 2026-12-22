"""Rule 7: nothing in the home records is deleted but by ``erase_items``, in
``home_erase.py``, which this gate leaves out. A grep gate over their code."""

from pathlib import Path
import re

_SRC = Path(__file__).resolve().parents[3] / "src"
HOME_FILES = (
    "domain/entities/home.py",
    "domain/home_graph.py",
    "domain/home_status.py",
    "domain/repositories/home_repository.py",
    "infrastructure/persistence/models/home_models.py",
    "infrastructure/persistence/repositories/home_repository.py",
    "application/use_cases/_shared/home_writes.py",
    "application/chat/home_tools.py",
    "interface/api/routes/home.py",
    "interface/api/schemas/home.py",
)
HOME_DIRS = ("application/use_cases/home",)
_DELETE = re.compile(r"\bdelete\(|\bDELETE\b|\.delete\b|sa_delete|@router\.delete")


def home_sources() -> list[Path]:
    files = [_SRC / f for f in HOME_FILES]
    for d in HOME_DIRS:
        files.extend(sorted((_SRC / d).rglob("*.py")))
    return files


def deletes_in(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if _DELETE.search(line)]


def test_home_code_has_no_delete() -> None:
    found = {
        str(path.relative_to(_SRC)): hits
        for path in home_sources()
        if (hits := deletes_in(path.read_text()))
    }
    assert found == {}


def test_the_gate_catches_a_delete() -> None:
    assert deletes_in("    await self._session.delete(model)")
    assert deletes_in('    await session.execute(text("DELETE FROM items"))')
    assert deletes_in("    stmt = sa_delete(ItemModel)")
    assert not deletes_in("    # Nothing is deleted: items end Done or Dropped.")


def test_every_home_file_exists() -> None:
    assert all(p.exists() for p in home_sources())


def test_home_repositories_have_no_delete_method() -> None:
    from src.infrastructure.persistence.repositories import home_repository as repos

    classes = [
        c
        for c in vars(repos).values()
        if isinstance(c, type) and c.__module__ == repos.__name__
    ]
    assert classes
    assert [c.__name__ for c in classes if hasattr(c, "delete")] == []
