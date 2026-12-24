"""The category taxonomy that tests seed."""

from collections.abc import Generator
from contextlib import contextmanager
from unittest.mock import patch

from src.application.use_cases import categories


@contextmanager
def committed_taxonomy() -> Generator[None]:
    """Seed the taxonomy every environment has, never a laptop's own.

    `data/category_groups.json` is gitignored and present only on the
    couple's machines, where it takes precedence. Left alone, the suite would
    assert against one taxonomy locally and another in CI.
    """
    absent = categories.LOCAL_FIXTURE_PATH.with_name("absent.json")
    with patch.object(categories, "LOCAL_FIXTURE_PATH", absent):
        yield
