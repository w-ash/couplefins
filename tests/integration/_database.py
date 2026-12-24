"""The test database: one for each xdist worker, emptied and seeded by SQL functions.

The seeds run once, after the migrations. The ``test_support`` schema keeps a copy of
their rows, with a function that puts them back and one that empties every table.
"""

import asyncio
from collections.abc import Generator
from contextlib import contextmanager
import os

from sqlalchemy import create_engine, text

from src.application.runner import execute_use_case
from src.application.use_cases.categories import seed_category_groups
from src.application.use_cases.settlement_merchants import seed_settlement_merchants
from src.infrastructure.persistence.database.db_connection import dispose_engine
from src.infrastructure.persistence.models import Base
from tests.fixtures.taxonomy import committed_taxonomy

EMPTY_ALL = text("SELECT test_support.empty_all()")
PUT_SEEDS = text("SELECT test_support.put_seeds()")

# Parents first: put_seeds inserts in this order.
_SEEDED = ("category_groups", "categories", "settlement_merchants")


@contextmanager
def new_database(url: str, suffix: str) -> Generator[str]:
    """Create an empty database named after the one in ``url``; drop it at the end."""
    server, name = url.rsplit("/", 1)
    own = f"{name}_{suffix}"
    admin = create_engine(
        f"{server.replace('+asyncpg', '+psycopg')}/postgres",
        isolation_level="AUTOCOMMIT",
    )
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{own}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{own}"'))
    try:
        yield f"{server}/{own}"
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{own}" WITH (FORCE)'))
        admin.dispose()


@contextmanager
def worker_database(url: str) -> Generator[str]:
    """The database this process tests on: its own under xdist, else the one in ``url``."""
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    if worker is None:
        yield url
        return
    with new_database(url, worker) as own:
        yield own


async def _seed() -> None:
    with committed_taxonomy():
        await execute_use_case(seed_category_groups)
    await execute_use_case(seed_settlement_merchants)
    await dispose_engine()


def install_support(sync_url: str) -> None:
    """Make the ``test_support`` schema on a migrated database, and leave it empty.

    ``empty_all`` truncates only the tables a test wrote to, since each one costs about
    a millisecond. DELETE would be faster, but it leaves row slots that later inserts
    reuse, so a read with no ORDER BY would give its rows in a varying order.
    """
    asyncio.run(_seed())
    tables = ", ".join(f"'public.{t}'" for t in Base.metadata.tables)
    inserts = " ".join(
        f"INSERT INTO public.{t} SELECT * FROM test_support.{t};"  # ruff: ignore[suspicious-sql-string-construction]
        for t in _SEEDED
    )
    engine = create_engine(sync_url)
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA test_support"))
        for table in _SEEDED:
            conn.execute(
                text(
                    f"CREATE TABLE test_support.{table} AS SELECT * FROM public.{table}"  # ruff: ignore[suspicious-sql-string-construction]
                )
            )
        conn.execute(
            text(
                "CREATE FUNCTION test_support.empty_all() RETURNS void "  # ruff: ignore[suspicious-sql-string-construction]
                "LANGUAGE plpgsql AS $$ DECLARE written text; BEGIN "
                "SELECT string_agg(t, ', ') INTO written "
                f"FROM unnest(ARRAY[{tables}]) t WHERE pg_relation_size(t) > 0; "
                "IF written IS NOT NULL THEN "
                "EXECUTE 'TRUNCATE ' || written || ' CASCADE'; END IF; END $$"
            )
        )
        conn.execute(
            text(
                "CREATE FUNCTION test_support.put_seeds() RETURNS void "
                f"LANGUAGE plpgsql AS $$ BEGIN {inserts} END $$"
            )
        )
        conn.execute(EMPTY_ALL)
    engine.dispose()
