"""The first view's rule: what needs the reader, what they decide, and the projects."""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

from attrs import evolve
import pytest

from src.application.use_cases.home.first_view import (
    FirstView,
    decider,
    first_view,
    needs,
    project_page,
)
from src.application.use_cases.home.notices import compose_notices
from src.application.use_cases.home.reads import read_home
from src.domain.entities.home import (
    Blocker,
    Capture,
    Change,
    ChangeState,
    DateKind,
    Item,
    ItemDate,
    Party,
    Phase,
)
from src.domain.exceptions import NotFoundError
from tests.fixtures.factories import ALICE, BOB, make_capture, make_item
from tests.fixtures.mocks import make_mock_uow

MADE = datetime(2026, 12, 1, tzinfo=UTC)
LATER = datetime(2026, 12, 9, tzinfo=UTC)
NOW = datetime(2026, 12, 10, 9, tzinfo=UTC)
PROJECT = make_item(
    type="project",
    title="Kitchen",
    parent_id=None,
    owner_person_id=ALICE.id,
    created_at=MADE,
)
TASK = make_item(
    ref=2, title="Tile the backsplash", parent_id=PROJECT.id, created_at=MADE
)


BASE = Change(
    id=uuid4(),
    at=MADE,
    actor_kind="person",
    person_id=ALICE.id,
    for_person_id=None,
    token_name=None,
    role=None,
    channel="web",
    record_kind="item",
    record_id=TASK.id,
    field="ref",
    value_read=None,
    old_value=None,
    new_value="2",
    why="noted",
    source=None,
    state="applied",
)


def _change(
    at: datetime, field: str, new: str, state: ChangeState, **kw: object
) -> Change:
    return evolve(
        BASE, id=uuid4(), at=at, field=field, new_value=new, state=state, **kw
    )


def _agent(state: ChangeState, **kw: object) -> Change:
    return _change(
        LATER, "status", "done", state,
        actor_kind="agent", person_id=None, for_person_id=ALICE.id,
        token_name="checker", channel="mcp", source="shared photo", **kw,
    )  # fmt: skip


def _task(title: str, **kw: object) -> Item:
    fields = {"parent_id": PROJECT.id} | kw
    return make_item(id=uuid4(), title=title, created_at=MADE, **fields)


def _decision(title: str, **kw: object) -> Item:
    fields = {"parent_id": PROJECT.id} | kw
    return make_item(
        id=uuid4(),
        type="decision",
        title=title,
        pick="one",
        owner_person_id=ALICE.id,
        created_at=MADE,
        **fields,
    )


def _date(item: Item, kind: DateKind, value: date) -> ItemDate:
    return ItemDate(
        id=uuid4(),
        item_id=item.id,
        kind=kind,
        value=value,
        source="mail",
        confirmed_on=None,
    )


def _uow(
    items: Sequence[Item],
    changes: Sequence[Change] = (),
    dates: Sequence[ItemDate] = (),
    links: Sequence[Blocker] = (),
    phases: Sequence[Phase] = (),
    parties: Sequence[Party] = (),
) -> AsyncMock:
    uow = make_mock_uow(persons=[ALICE, BOB])
    uow.items.list_all.return_value = list(items)
    uow.item_dates.list_all.return_value = list(dates)
    uow.phases.list_all.return_value = list(phases)
    uow.parties.list_all.return_value = list(parties)
    for repo in (uow.places, uow.captures):
        repo.list_all.return_value = []
    uow.item_blockers.list_active.return_value = list(links)
    uow.item_places.list_active.return_value = []
    uow.item_former_ids.list_all.return_value = {}
    uow.changes.list_all.return_value = list(changes)
    uow.changes.last_change_times.return_value = {i.id: NOW for i in items}
    uow.changes.list_by_state.side_effect = lambda state: [
        c for c in changes if c.state == state
    ]
    uow.changes.list_by_actor.side_effect = lambda kind: [
        c for c in changes if c.actor_kind == kind
    ]
    return uow


async def _view(uow: AsyncMock, reader: UUID = ALICE.id) -> FirstView:
    return await first_view(uow, reader, read=await read_home(uow, NOW))


SOON = date(2026, 12, 15)


async def _status_note(changes: list[Change]) -> str | None:
    view = await _view(_uow([PROJECT, TASK], changes, [_date(TASK, "finish", SOON)]))
    [line] = view.needs_you
    assert line.item.id == TASK.id
    return line.status_note


async def test_an_applied_agent_change_is_credited() -> None:
    assert (
        await _status_note([BASE, _agent("applied")])
        == "checker · shared photo · Dec 9"
    )


@pytest.mark.parametrize(
    "agent",
    [
        _agent("held"),
        _agent("settled", settled_outcome="refused", settled_at=LATER),
    ],
    ids=["held", "refused"],
)
async def test_a_change_that_did_not_apply_is_not_credited(
    agent: Change,
) -> None:
    # The reader's own status needs no note.
    assert await _status_note([BASE, agent]) is None


async def test_a_status_from_the_import_is_one_page_line() -> None:
    imported = evolve(BASE, actor_kind="import", person_id=None, channel="import")
    view = await _view(_uow([PROJECT, TASK], [imported], [_date(TASK, "finish", SOON)]))
    assert view.needs_you[0].status_note is None
    assert view.imported == "1 status comes from the import of Dec 1, not yet checked."


def _settled_history() -> tuple[list[Item], Item]:
    """Two open projects with open tasks, and a done project holding 21 decided
    decisions, each with a chosen option and a dropped one."""
    items: list[Item] = []
    for title in ("Fence", "Shed"):
        project = evolve(PROJECT, id=uuid4(), title=title)
        items += [project, _task("Buy posts", parent_id=project.id)]
        items.append(_task("Set the posts", parent_id=project.id, status="on_hold"))
    done = evolve(PROJECT, id=uuid4(), title="Old kitchen", status="done")
    items.append(done)
    for n in range(21):
        decision = _decision(
            f"Choice {n}",
            parent_id=done.id,
            status="decided",
            decided_by="not_recorded",
        )
        items.append(decision)
        for title, status in (("Oak", "decided"), ("Pine", "dropped")):
            items.append(
                make_item(
                    id=uuid4(), type="option", title=title, parent_id=decision.id,
                    status=status, created_at=MADE,
                )
            )  # fmt: skip
    return items, done


def _imported_all(items: Sequence[Item]) -> list[Change]:
    return [
        evolve(
            BASE, id=uuid4(), record_id=i.id, field="status", new_value=i.status,
            actor_kind="import", person_id=None, channel="import",
        )
        for i in items
    ]  # fmt: skip


async def test_the_import_line_counts_open_items_only() -> None:
    items, _ = _settled_history()
    view = await _view(_uow(items, _imported_all(items)))
    assert view.imported == "6 statuses come from the import of Dec 1, not yet checked."


async def test_a_decided_decision_is_listed_on_its_projects_page() -> None:
    items, done = _settled_history()
    read = await read_home(_uow(items, _imported_all(items)), NOW)
    page = project_page(read, ALICE.id, done.id)
    assert [(x.line.item.title, x.line.meta) for x in page.settled] == [
        (f"Choice {n}", "Oak · Decided") for n in range(21)
    ]
    assert (page.next, page.waiting) == ((), ())


async def test_the_other_persons_creation_is_no_status_note() -> None:
    made = _change(MADE, "status", "open", "applied", person_id=BOB.id)
    moved = _change(LATER, "status", "on_hold", "applied", person_id=BOB.id)
    assert await _status_note([BASE, made]) is None
    assert await _status_note([BASE, made, evolve(moved, old_value="open")]) == (
        "Bob · Dec 9"
    )


async def test_needs_you_leads_with_late_then_flagged_then_soon_then_proposals() -> (
    None
):
    late = _task("Late job")
    flagged = _task("Flagged job")
    soon = _task("Soon job")
    later = _task("Later job")
    busy = _task("Unblocks two")
    waits = [_task("Waits A"), _task("Waits B")]
    proposal = _task("Agent's idea", status="proposed")
    dates = [
        _date(late, "finish", date(2026, 12, 1)),
        _date(flagged, "start", date(2026, 12, 5)),
        _date(soon, "finish", date(2026, 12, 20)),
        _date(later, "finish", date(2027, 2, 1)),
    ]
    links = [
        Blocker(id=uuid4(), item_id=w.id, blocker_id=busy.id, added_change_id=None,
                 ended_change_id=None)
        for w in waits
    ]  # fmt: skip
    items = [PROJECT, late, flagged, soon, later, busy, *waits, proposal]
    view = await _view(_uow(items, dates=dates, links=links))
    assert [line.item.title for line in view.needs_you] == [
        "Late job",
        "Flagged job",
        "Soon job",
        "Agent's idea",
    ]
    by_title = {line.item.title: line for line in view.needs_you}
    assert (by_title["Late job"].late, by_title["Late job"].badge) == (True, "Late")
    assert by_title["Late job"].meta == "Kitchen · Due Dec 1"
    assert by_title["Flagged job"].flag == (
        "Start date Dec 5 passed. Still on? New date?"
    )
    assert by_title["Soon job"].can_mark_done
    assert not by_title["Agent's idea"].can_mark_done
    assert (
        view.none_recorded
        == "None recorded: decisions for you, waits on others, firm dues."
    )


async def test_a_blocked_line_says_what_it_comes_after() -> None:
    first = _task("Buy posts")
    then = _task("Set the posts")
    link = Blocker(
        id=uuid4(), item_id=then.id, blocker_id=first.id,
        added_change_id=None, ended_change_id=None,
    )  # fmt: skip
    dates = [_date(then, "finish", date(2026, 12, 15))]
    view = await _view(_uow([PROJECT, first, then], dates=dates, links=[link]))
    line = next(x for x in view.needs_you if x.item.id == then.id)
    assert (line.waits, line.after, line.badge) == ("After: Buy posts", first, None)


async def test_to_decide_holds_only_what_the_reader_can_decide_now() -> None:
    alone = _decision("Alice alone", decided_by=str(ALICE.id))
    bobs = _decision("Bob alone", decided_by=str(BOB.id))
    shared = _decision("Either of us")
    both = _decision("Both of us", decided_by="both")
    gate = _task("Order the gate")
    blocked = _decision("Waits on the gate", decided_by=str(ALICE.id))
    chosen = _decision("Bob chose", decided_by="both", status="decided")
    option = make_item(
        id=uuid4(), type="option", title="Oak", parent_id=chosen.id,
        status="decided", created_at=MADE,
    )  # fmt: skip
    work = _task("Order the oak", parent_id=option.id)
    link = Blocker(
        id=uuid4(), item_id=blocked.id, blocker_id=gate.id,
        added_change_id=None, ended_change_id=None,
    )  # fmt: skip
    bob_chose = _change(
        LATER, "status", "decided", "applied", record_id=chosen.id, person_id=BOB.id
    )
    items = [PROJECT, alone, bobs, shared, both, gate, blocked, chosen, option, work]
    uow = _uow(items, changes=[bob_chose], links=[link])
    alice = await _view(uow)
    assert [line.item.title for line in alice.to_decide] == ["Bob chose", "Alice alone"]
    assert alice.to_decide[0].badge == "Your move"
    assert alice.to_decide[0].meta == "Kitchen · Bob chose Oak · 1 task waits on it"
    assert {line.item.title for line in alice.ours_to_decide} == {
        "Either of us",
        "Both of us",
    }
    assert alice.blocked_decisions == "1 more waits on other items"
    bob = await _view(uow, BOB.id)
    assert [line.item.title for line in bob.to_decide] == ["Bob alone"]


async def test_every_open_project_shows_underway_first() -> None:
    quiet = make_item(
        id=uuid4(), type="project", title="A quiet project", parent_id=None,
        owner_person_id=BOB.id, created_at=MADE,
    )  # fmt: skip
    new = evolve(quiet, id=uuid4(), title="A new project")
    done = _task("Hang the cabinets", status="done")
    view = await _view(_uow([PROJECT, quiet, new, TASK, done]))
    assert [p.project.title for p in view.projects] == [
        "Kitchen",
        "A new project",
        "A quiet project",
    ]
    kitchen = view.projects[0]
    assert (kitchen.done, kitchen.total, kitchen.progress) == (
        1,
        2,
        "1 of 2 tasks done",
    )
    # No task done: status and forecast only, no bar.
    assert [(p.done, p.total, p.progress) for p in view.projects[1:]] == [
        (0, 0, None),
        (0, 0, None),
    ]
    assert kitchen.meta == "Underway · Not known: 1 task has no date"


async def test_phase_then_priority_order_the_projects_before_underway() -> None:
    soon = Phase(id=uuid4(), name="Soon", position=0)
    later = Phase(id=uuid4(), name="Later", position=1)

    def _project(title: str, **kw: object) -> Item:
        return make_item(
            id=uuid4(), type="project", title=title, parent_id=None,
            owner_person_id=BOB.id, created_at=MADE, **kw,
        )  # fmt: skip

    items = [
        PROJECT,
        TASK,
        _project("No phase"),
        _project("Later must", phase_id=later.id, priority="must"),
        _project("Soon, no priority", phase_id=soon.id),
        _project("Soon wont", phase_id=soon.id, priority="wont"),
        _project("Soon could", phase_id=soon.id, priority="could"),
        _project("Soon must", phase_id=soon.id, priority="must"),
        _project("Soon should", phase_id=soon.id, priority="should"),
    ]
    view = await _view(_uow(items, phases=[soon, later]))
    assert [p.project.title for p in view.projects] == [
        "Soon must",
        "Soon should",
        "Soon could",
        "Soon wont",
        "Soon, no priority",
        "Later must",
        # No phase: underway first, then by title.
        "Kitchen",
        "No phase",
    ]


def _fence() -> AsyncMock:
    """A project with work in each group: next, waiting, settled, and behind a choice."""
    first, then = _task("Buy posts"), _task("Set the posts")
    late = _task("Pour the footing")
    ask = _decision("Post height", target=date(2026, 12, 20))
    final = _decision("Rail style", status="final")
    pending = make_item(
        id=uuid4(), type="option", title="Tall", parent_id=ask.id, created_at=MADE
    )
    mine = _decision("Gate side", decided_by="both", status="decided")
    items = [
        PROJECT, first, then, late, ask, final, pending, mine,
        _task("Paint the rails", status="on_hold"),
        _task("Measure the run", status="done"),
        _task("Maybe stain it", status="proposed"),
        _task("Order tall posts", parent_id=pending.id),
        make_item(
            id=uuid4(), type="option", title="Flat", parent_id=final.id,
            status="decided", created_at=MADE,
        ),
    ]  # fmt: skip
    link = Blocker(
        id=uuid4(), item_id=then.id, blocker_id=first.id,
        added_change_id=None, ended_change_id=None,
    )  # fmt: skip
    return _uow(
        items,
        changes=[_change(LATER, "status", "decided", "applied", record_id=mine.id)],
        dates=[_date(late, "finish", date(2026, 12, 1))],
        links=[link],
    )


async def test_a_project_page_groups_next_waiting_and_settled() -> None:
    read = await read_home(_fence(), NOW)
    page = project_page(read, ALICE.id, PROJECT.id)
    assert [x.line.item.title for x in page.next] == [
        "Pour the footing",
        "Post height",
        "Maybe stain it",
        "Buy posts",
    ]
    assert page.next[1].line.meta == "Decide by Dec 20 · 1 task waits on it"
    assert (page.next[2].line.can_answer, page.next[2].line.badge) == (True, "Proposed")
    assert all(x.line.can_mark_done for x in (page.next[0], page.next[3]))
    assert [x.line.item.title for x in page.waiting] == [
        "Gate side",
        "Paint the rails",
        "Set the posts",
    ]
    assert page.waiting[0].line.waits == "Waits on Bob to confirm"
    assert page.waiting[2].line.waits == "After: Buy posts"
    assert {(x.line.item.title, x.line.meta) for x in page.settled} == {
        ("Rail style", "Flat · Decided"),
        ("Measure the run", "Done"),
    }
    assert page.settled_heading == "Decided and done"
    assert page.facts == "Owner Alice"
    assert page.project.progress == "1 of 5 tasks done"
    with pytest.raises(NotFoundError):
        project_page(read, ALICE.id, page.next[0].line.item.id)


async def test_a_proposal_from_any_owner_is_answerable_on_its_page() -> None:
    proposal = _task("Maybe stain it", status="proposed")
    read = await read_home(_uow([PROJECT, proposal]), NOW)
    [row] = project_page(read, BOB.id, PROJECT.id).next
    assert (row.line.can_answer, row.line.meta) == (True, "Say yes or no")


async def test_a_closed_task_is_one_line_with_why_it_closed() -> None:
    """A dropped task still waiting on a party and an item says only that it was
    dropped, when, and why. Its history names the agent that dropped it."""
    posts = _task("Buy posts")
    visit = _task(
        "Answer about the visit",
        status="dropped",
        waiting_on_party_id=OAK.id,
        asked_on=date(2026, 12, 8),
    )
    link = Blocker(
        id=uuid4(), item_id=visit.id, blocker_id=posts.id,
        added_change_id=None, ended_change_id=None,
    )  # fmt: skip
    drop = evolve(
        _agent("applied"), record_id=visit.id, new_value="dropped", why="Not needed"
    )
    uow = _uow([PROJECT, posts, visit], [drop], links=[link], parties=[OAK])
    [row] = project_page(await read_home(uow, NOW), ALICE.id, PROJECT.id).settled
    line = row.line
    assert (line.meta, row.reason, row.facts) == ("Dropped Dec 9", "Not needed", ())
    assert [line.waits, line.asked, line.badge, line.status_note] == [None] * 4


@pytest.mark.parametrize(
    ("change", "meta"),
    [
        ({"why": "Marked done on the Work page"}, "Done Dec 9"),
        ({"actor_kind": "import", "person_id": None}, "Done"),
    ],
)
async def test_a_close_shows_no_filled_in_reason_and_no_import_day(
    change: dict[str, object], meta: str
) -> None:
    task = _task("Clear the site", status="done")
    closed = _change(LATER, "status", "done", "applied", record_id=task.id, **change)
    read = await read_home(_uow([PROJECT, task], [closed]), NOW)
    [row] = project_page(read, ALICE.id, PROJECT.id).settled
    assert (row.line.meta, row.reason) == (meta, None)


async def test_an_open_tasks_facts_add_to_its_line() -> None:
    first, second = _task("Buy posts"), _task("Mark the line")
    pad = _task(
        "Set the posts",
        doer_party_id=OAK.id,
        waiting_on_party_id=OAK.id,
        asked_on=date(2026, 12, 8),
    )
    links = [
        Blocker(
            id=uuid4(), item_id=pad.id, blocker_id=b.id,
            added_change_id=None, ended_change_id=None,
        )
        for b in (first, second)
    ]  # fmt: skip
    uow = _uow(
        [PROJECT, first, second, pad],
        [evolve(_agent("applied"), record_id=pad.id, new_value="open")],
        [_date(pad, "finish", date(2026, 12, 20))],
        links,
        parties=[OAK],
    )
    page = project_page(await read_home(uow, NOW), ALICE.id, PROJECT.id)
    [row] = [x for x in page.waiting if x.line.item.id == pad.id]
    assert row.line.meta == "Due Dec 20"
    assert row.line.waits == "After: Buy posts"
    assert row.line.asked == "Waits on Oak Fence Co, asked Dec 8"
    assert row.line.status_note is None
    assert row.facts == (
        ("Who", "Oak Fence Co"),
        ("Also after", "Mark the line"),
        ("Finish", "Dec 20 (mail)"),
    )


# --- The needs rule ---------------------------------------------------------

OAK = Party(id=uuid4(), name="Oak Fence Co", kind="firm")
ALICE_P = Party(id=uuid4(), name="Alice", kind="person", person_id=ALICE.id)
BOB_P = Party(id=uuid4(), name="Bob", kind="person", person_id=BOB.id)
PARTIES = (OAK, ALICE_P, BOB_P)
BOBS = make_item(
    type="project", title="Garden", parent_id=None, owner_person_id=BOB.id,
    created_at=MADE,
)  # fmt: skip


async def _needs(
    items: Sequence[Item],
    dates: Sequence[ItemDate] = (),
    changes: Sequence[Change] = (),
) -> dict[str, set[str]]:
    """Who each item needs now, by title; an item that needs no one is left out."""
    uow = _uow(items, changes, dates, parties=PARTIES)
    read = await read_home(uow, NOW)
    found = {
        i.title: {read.names[p] for p in needs(read, i)} for i in read.items.values()
    }
    return {title: people for title, people in found.items() if people}


async def test_the_needs_rule_its_clauses_its_people_and_what_needs_no_one() -> None:
    due = {"firm_due_set_by_party_id": OAK.id, "miss_cost": "a fee"}
    wait = {"waiting_on_party_id": OAK.id, "asked_on": date(2026, 10, 1)}
    dated = {
        "Finish passed": ("finish", date(2026, 12, 9)),
        "Start passed": ("start", date(2026, 12, 9)),
        "Start within 14 days": ("start", date(2026, 12, 24)),
        "Finish within 14 days": ("finish", date(2026, 12, 24)),
        "Underway, far date": ("finish", date(2027, 3, 1)),
        # Who: the owner, else the project's owner, and the people the doer stands for.
        "Contractor's job": ("finish", date(2026, 12, 15)),
        "Bob's project task": ("finish", date(2026, 12, 15)),
        "Alice owns, Bob does": ("finish", date(2026, 12, 15)),
    }
    doers = {"Contractor's job": OAK.id, "Alice owns, Bob does": BOB_P.id}
    tasks = {
        title: _task(
            title,
            parent_id=BOBS.id if title.startswith("Bob's") else PROJECT.id,
            doer_party_id=doers.get(title),
        )
        for title in dated
    }
    items = [
        PROJECT,
        BOBS,
        *tasks.values(),
        _task("Firm due near", firm_due=date(2026, 12, 20), **due),
        _task("Firm due far", firm_due=date(2027, 1, 20), **due),
        _task(
            "Firm due in lead time",
            firm_due=date(2027, 1, 20),
            lead_time_days=45,
            **due,
        ),
        _task("Ask, no expect-by", **wait),
        _task(
            "Ask past expect-by",
            **wait | {"asked_on": date(2026, 12, 1)},
            expect_by=date(2026, 12, 5),
        ),
        bobs_ask := _task("Ask Bob made", **wait),
        _task("Asked last week", **wait | {"asked_on": date(2026, 12, 3)}),
        _task("Ready, no date"),
        _decision(
            "Settled",
            status="decided",
            decided_by="not_recorded",
            target=date(2026, 12, 1),
        ),
    ]
    dates = [_date(tasks[title], kind, value) for title, (kind, value) in dated.items()]
    dates.append(_date(tasks["Underway, far date"], "started", date(2026, 12, 1)))
    asked_by_bob = _change(
        MADE, "asked_on", "2026-10-01", "applied", record_id=bobs_ask.id,
        person_id=BOB.id,
    )  # fmt: skip
    assert await _needs(items, dates, [asked_by_bob]) == {
        "Finish passed": {"Alice"},
        "Start passed": {"Alice"},
        "Start within 14 days": {"Alice"},
        "Finish within 14 days": {"Alice"},
        "Contractor's job": {"Alice"},
        "Bob's project task": {"Bob"},
        "Alice owns, Bob does": {"Alice", "Bob"},
        "Firm due near": {"Alice"},
        "Firm due in lead time": {"Alice"},
        "Ask, no expect-by": {"Alice"},
        "Ask past expect-by": {"Alice"},
        "Ask Bob made": {"Bob"},
    }


async def test_a_blocked_task_past_its_firm_due_is_late_for_both_people() -> None:
    first = _task("Get the permit", parent_id=BOBS.id)
    insure = make_item(
        id=uuid4(), title="Renew the cover", parent_id=PROJECT.id, created_at=MADE,
        doer_party_id=BOB_P.id, firm_due=date(2026, 12, 3),
        firm_due_set_by_party_id=OAK.id, miss_cost="a lapse",
    )  # fmt: skip
    link = Blocker(
        id=uuid4(), item_id=insure.id, blocker_id=first.id,
        added_change_id=None, ended_change_id=None,
    )  # fmt: skip
    uow = _uow([PROJECT, BOBS, first, insure], links=[link], parties=PARTIES)
    for reader in (ALICE.id, BOB.id):
        view = await _view(uow, reader)
        [line] = [x for x in view.needs_you if x.item.id == insure.id]
        assert (line.late, line.badge, line.waits) == (
            True,
            "Late",
            "After: Get the permit",
        )
        assert line.flag == "Firm due Dec 3 passed. Done, or what now?"
        assert line.can_mark_done
        assert view.firm_dues == ()


async def test_an_ask_line_names_whom_and_shows_in_one_section() -> None:
    wait = {"waiting_on_party_id": OAK.id}
    fresh = _task("Fence quote", **wait, asked_on=date(2026, 12, 1),
                  expect_by=date(2026, 12, 20))  # fmt: skip
    old = _task("Gate quote", **wait, asked_on=date(2026, 10, 1))
    view = await _view(_uow([PROJECT, fresh, old], parties=PARTIES))
    [waiting] = view.waiting
    assert (waiting.item.title, waiting.asked) == (
        "Fence quote",
        "Waits on Oak Fence Co, asked Dec 1",
    )
    [chase] = view.needs_you
    assert (chase.item.title, chase.asked) == ("Gate quote", None)
    assert chase.flag == "Waits on Oak Fence Co, asked Oct 1. No answer yet: ask again?"


async def test_finished_lists_done_projects_with_when_and_what_they_hold() -> None:
    items, done = _settled_history()
    task = _task("Fit the sink", parent_id=done.id, status="done")
    closed = _change(LATER, "status", "done", "applied", record_id=done.id)
    view = await _view(_uow([*items, task], [*_imported_all(items), closed]))
    [line] = view.finished
    assert (line.project.title, line.meta) == (
        "Old kitchen",
        "Closed Dec 9 · 21 decisions · 1 task",
    )
    imported_only = await _view(_uow(items, _imported_all(items)))
    assert imported_only.finished[0].meta == "21 decisions"


async def test_the_decider_in_words() -> None:
    open_ = _decision("Open")
    bobs = _decision("Bob's", decided_by=str(BOB.id))
    imported = _decision("Imported", status="final", decided_by="not_recorded")
    chosen = _decision("Chosen", status="decided")
    both = _decision("Both", status="final", decided_by="both")
    by_alice = _change(LATER, "status", "decided", "applied", record_id=chosen.id)
    import_settled = evolve(
        by_alice, id=uuid4(), record_id=imported.id, new_value="final",
        actor_kind="import", person_id=None,
    )  # fmt: skip
    read = await read_home(
        _uow([PROJECT, open_, bobs, imported, chosen, both],
             [by_alice, import_settled]),
        NOW,
    )  # fmt: skip
    words = {
        i.title: decider(read, i, read.settled.get(i.id))
        for i in read.items.values()
        if i.type == "decision"
    }
    assert words == {
        "Open": "Either of us decides",
        "Bob's": "Bob decides",
        "Imported": "Decider not recorded",
        "Chosen": "Decided by Alice · Dec 9",
        "Both": "Decided by both of us",
    }


# The Captured section: the reader's captures, the other person's, and what one filed
# or dismissed for the other.


def _handled(capture: Capture, by: UUID, at: datetime, field: str, new: str) -> Change:
    return _change(
        at, field, new, "applied",
        person_id=by, record_kind="capture", record_id=capture.id,
    )  # fmt: skip


def _captured(captures: Sequence[Capture], changes: Sequence[Change] = ()) -> AsyncMock:
    uow = _uow([PROJECT, TASK], changes)
    uow.captures.list_all.return_value = list(captures)
    return uow


async def test_the_other_persons_open_captures_fold_behind_one_line() -> None:
    mine = make_capture(id=uuid4(), person_id=BOB.id, text="Oil the hinges")
    hers = [make_capture(id=uuid4(), text=t) for t in ("Call the roofer", "Gate")]
    view = await _view(_captured([*hers, mine]), BOB.id)
    assert view.captures == (mine,)
    assert view.others_captures is not None
    assert (view.others_captures.line, view.others_captures.whose) == (
        "2 of Alice's to file",
        "Alice's",
    )
    assert view.others_captures.captures == tuple(hers)
    assert (await _view(_captured([mine]), BOB.id)).others_captures is None


async def test_a_filing_or_dismissal_for_the_other_shows_to_both() -> None:
    """Only a person's filing or dismissal of the other's capture, within a week."""
    filed = make_capture(id=uuid4(), filed_item_id=TASK.id)
    dismissed = make_capture(id=uuid4(), dismissed_reason="Done already")
    own, old, agents = (make_capture(id=uuid4(), filed_item_id=TASK.id) for _ in "abc")
    changes = [
        _handled(filed, BOB.id, LATER, "filed_as", "W-2"),
        _handled(dismissed, BOB.id, NOW, "dismissed", "Done already"),
        _handled(own, ALICE.id, LATER, "filed_as", "W-2"),
        _handled(old, BOB.id, MADE, "filed_as", "W-2"),
        evolve(
            _handled(agents, BOB.id, LATER, "filed_as", "W-2"),
            actor_kind="agent", person_id=None, token_name="checker", source="s",
        ),
    ]  # fmt: skip
    uow = _captured([filed, dismissed, own, old, agents], changes)
    alices = (await _view(uow, ALICE.id)).handled_captures
    assert [(h.capture, h.change, h.words) for h in alices] == [
        (dismissed, changes[1], "Bob dismissed it: Done already · Dec 10"),
        (filed, changes[0], "Bob filed it onto Tile the backsplash · Dec 9"),
    ]
    assert [h.words for h in (await _view(uow, BOB.id)).handled_captures] == [
        "Alice's · You dismissed it: Done already · Dec 10",
        "Alice's · You filed it onto Tile the backsplash · Dec 9",
    ]


async def test_the_first_view_and_a_project_page_read_no_whole_log() -> None:
    items, done = _settled_history()
    uow = _uow(items, [*_imported_all(items), BASE, _agent("applied")])
    read = await read_home(uow, NOW)
    await first_view(uow, ALICE.id, read)
    project_page(read, ALICE.id, done.id)
    uow.changes.list_all.assert_not_called()


@pytest.mark.parametrize(("under", "can"), [("open", False), ("done", True)])
async def test_the_notice_reminds_a_task_with_open_work_under_it_not_marked_done(
    under: str, can: bool
) -> None:
    job = _task("Soon job", ref=7)
    step = _task("Count the tiles", parent_id=job.id, status=under)
    uow = _uow([PROJECT, job, step], dates=[_date(job, "finish", SOON)])
    uow.changes.list_since.return_value = []
    uow.service_tokens.list_all.return_value = []
    view = await _view(uow)
    [line] = [x for x in view.needs_you if x.item.id == job.id]
    assert (line.reminds, line.can_mark_done) == (True, can)
    [alice] = [
        n for n in await compose_notices(uow, NOW.date()) if n.person_id == ALICE.id
    ]
    assert "W-7" in {r.ref for r in alice.reminders}
