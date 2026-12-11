from uuid import UUID, uuid4

from src.domain.work_graph import find_loop


def _ids(n: int) -> list[UUID]:
    return [uuid4() for _ in range(n)]


def test_tree_without_links_has_no_loop() -> None:
    p, t1, t2 = _ids(3)
    assert find_loop({p: None, t1: p, t2: t1}, []) is None


def test_two_items_blocking_each_other_loop() -> None:
    p, a, b = _ids(3)
    loop = find_loop({p: None, a: p, b: p}, [(a, b), (b, a)])
    assert loop is not None
    assert set(loop) == {a, b}


def test_a_parent_cannot_wait_on_its_own_child() -> None:
    p, child = _ids(2)
    assert find_loop({p: None, child: p}, [(p, child)]) is not None


def test_a_child_may_wait_on_a_sibling() -> None:
    p, a, b = _ids(3)
    assert find_loop({p: None, a: p, b: p}, [(a, b)]) is None


def test_loop_through_an_options_work() -> None:
    """A decision's option turns on work; that work cannot block the decision."""
    project, decision, option, work = _ids(4)
    parents = {project: None, decision: project, option: decision, work: option}
    assert find_loop(parents, [(decision, work)]) is not None


def test_inherited_blocker_closes_a_loop() -> None:
    """A blocker on a parent reaches its children, so a child cannot block it back."""
    p1, parent, child, p2, other = _ids(5)
    parents = {p1: None, parent: p1, child: parent, p2: None, other: p2}
    blocks = [(parent, other)]
    assert find_loop(parents, blocks) is None
    assert find_loop(parents, [*blocks, (other, child)])


def test_move_under_own_descendant_loops() -> None:
    p, a, b = _ids(3)
    assert find_loop({p: None, a: b, b: a}, []) is not None


def test_task_waiting_on_another_project_is_fine() -> None:
    p1, p2, t = _ids(3)
    assert find_loop({p1: None, p2: None, t: p1}, [(t, p2)]) is None
