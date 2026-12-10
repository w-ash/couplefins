from uuid import UUID, uuid4

from src.domain.work_graph import GraphItem, GraphLink, find_loop, loop_after


def _ids(n: int) -> list[UUID]:
    return [uuid4() for _ in range(n)]


def test_tree_without_links_has_no_loop() -> None:
    p, t1, t2 = _ids(3)
    items = [GraphItem(p, None), GraphItem(t1, p), GraphItem(t2, t1)]
    assert find_loop(items, []) is None


def test_two_items_blocking_each_other_loop() -> None:
    p, a, b = _ids(3)
    items = [GraphItem(p, None), GraphItem(a, p), GraphItem(b, p)]
    loop = find_loop(items, [GraphLink(a, b), GraphLink(b, a)])
    assert loop is not None
    assert set(loop) == {a, b}


def test_a_parent_cannot_wait_on_its_own_child() -> None:
    p, child = _ids(2)
    items = [GraphItem(p, None), GraphItem(child, p)]
    assert find_loop(items, [GraphLink(item_id=p, blocker_id=child)]) is not None


def test_a_child_may_wait_on_a_sibling() -> None:
    p, a, b = _ids(3)
    items = [GraphItem(p, None), GraphItem(a, p), GraphItem(b, p)]
    assert find_loop(items, [GraphLink(a, b)]) is None


def test_loop_through_an_options_work() -> None:
    """A decision's option turns on work; that work cannot block the decision."""
    project, decision, option, work = _ids(4)
    items = [
        GraphItem(project, None),
        GraphItem(decision, project),
        GraphItem(option, decision),
        GraphItem(work, option),
    ]
    assert find_loop(items, [GraphLink(item_id=decision, blocker_id=work)]) is not None


def test_inherited_blocker_closes_a_loop() -> None:
    """A blocker on a parent reaches its children, so a child cannot block it back."""
    p1, parent, child, p2, other = _ids(5)
    items = [
        GraphItem(p1, None),
        GraphItem(parent, p1),
        GraphItem(child, parent),
        GraphItem(p2, None),
        GraphItem(other, p2),
    ]
    links = [GraphLink(item_id=parent, blocker_id=other)]
    assert find_loop(items, links) is None
    assert loop_after({i.id: i for i in items}, links, added=[GraphLink(other, child)])


def test_move_under_own_descendant_loops() -> None:
    p, a, b = _ids(3)
    items = {i.id: i for i in [GraphItem(p, None), GraphItem(a, p), GraphItem(b, a)]}
    assert loop_after(items, [], moved=GraphItem(a, b)) is not None


def test_task_waiting_on_another_project_is_fine() -> None:
    p1, p2, t = _ids(3)
    items = [GraphItem(p1, None), GraphItem(p2, None), GraphItem(t, p1)]
    assert find_loop(items, [GraphLink(item_id=t, blocker_id=p2)]) is None
