"""Nested ``collect_touched`` blocks: the inner block's pairs reach the outer one."""

from uuid import uuid4

import pytest

from src.application import runner
from src.application.runner import collect_touched


def test_a_nested_block_adds_its_pairs_to_the_outer_block() -> None:
    first, second = uuid4(), uuid4()

    with collect_touched() as outer:
        outer["item", first] = None
        with collect_touched() as inner:
            inner["party", second] = None
        assert list(inner) == [("party", second)]

    assert list(outer) == [("item", first), ("party", second)]


def test_a_block_outside_any_other_keeps_only_its_own_pairs() -> None:
    with collect_touched() as touched:
        touched["item", uuid4()] = None
    with collect_touched() as later:
        pass

    assert later == {}


async def test_a_use_case_run_after_the_inner_block_still_reaches_the_outer_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pair = ("item", uuid4())

    class Changes:
        def __init__(self) -> None:
            self.touched = {pair: None}

    class Uow:
        changes = Changes()

        async def __aenter__(self) -> Uow:
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

    class Session:
        async def __aenter__(self) -> object:
            return object()

        async def __aexit__(self, *_: object) -> None:
            return None

    async def use_case(_uow: object) -> str:
        return "done"

    monkeypatch.setattr(runner, "get_session", Session)
    monkeypatch.setattr(runner, "UnitOfWork", lambda _session: Uow())

    with collect_touched() as outer:
        with collect_touched() as inner:
            assert await runner.execute_use_case(use_case) == "done"
        assert list(inner) == [pair]

    assert list(outer) == [pair]


def test_an_inner_block_that_raises_still_reaches_the_outer_one_and_restores_it() -> (
    None
):
    pair = ("item", uuid4())

    def fail_after_writing() -> None:
        with collect_touched() as inner:
            inner[pair] = None
            raise RuntimeError("boom")

    with collect_touched() as outer:
        with pytest.raises(RuntimeError):
            fail_after_writing()
        assert runner._collector.get() is outer  # pyright: ignore[reportPrivateUsage]

    assert list(outer) == [pair]
    assert runner._collector.get() is None  # pyright: ignore[reportPrivateUsage]
