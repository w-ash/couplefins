"""The Home benchmark seeds a small household and times every read once."""

from collections.abc import AsyncGenerator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from scripts.bench_home import READS, BenchError, compare, run_bench, table
from tests.integration.conftest import _get_test_db_url, _truncate_all


@pytest.fixture
async def empty_database() -> AsyncGenerator[str]:
    """The test database with no tables; migrated to head and empty again after."""
    url = _get_test_db_url()
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    yield url
    await _truncate_all(engine)
    await engine.dispose()


async def test_seeds_a_small_household_and_times_each_read(empty_database: str) -> None:
    result = await run_bench(empty_database, items=20, changes=300, runs=1, seed=7)

    rows = result["seed"]["rows"]
    assert rows["items"] == 20
    assert rows["changes"] == 300
    assert all(rows[t] > 0 for t in ("parties", "places", "item_blockers", "captures"))
    assert [r["name"] for r in result["reads"]] == [r.name for r in READS]
    for read in result["reads"]:
        assert read["status"] == 200, read
        assert read["statements"] > 0, read
    assert "first view" in table(result)
    assert "agent changes" in compare(result, result)


async def test_refuses_a_migrated_database() -> None:
    # The session fixture has migrated the test database.
    with pytest.raises(BenchError, match="alembic_version"):
        await run_bench(_get_test_db_url(), items=1, changes=0, runs=1, seed=7)


async def test_refuses_a_pooled_endpoint() -> None:
    url = "postgresql+asyncpg://user:pw@ep-x-pooler.example/db"
    with pytest.raises(BenchError, match="pooled"):
        await run_bench(url, items=1, changes=0, runs=1, seed=7)
