"""The first view's rule: what needs the reader and what they decide."""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

from attrs import evolve
import pytest

from src.application.use_cases.home.first_view import (
    FirstView,
    Words,
    closing,
    decided_by,
    decisions_for,
    first_view,
    holds_words,
    needs,
    progress_of,
    project_key,
    unchecked_imports,
)
from src.application.use_cases.home.notices import compose_notices
from src.application.use_cases.home.reads import HomeRead, read_home
from src.domain.entities.home import (
    Blocker,
    Change,
    ChangeState,
    DateKind,
    Item,
    ItemDate,
    Party,
    Phase,
)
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
    return await first_view(uow, reader, await read_home(uow, NOW))


SOON = date(2026, 12, 15)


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


async def test_unchecked_imports_count_open_items_only() -> None:
    items, _ = _settled_history()
    read = await read_home(_uow(items, _imported_all(items)), NOW)
    assert unchecked_imports(Words(read, ALICE.id)) == (6, "Dec 1")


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
    assert by_title["Late job"].late
    assert by_title["Late job"].meta == "Kitchen · Due Dec 1"
    assert by_title["Flagged job"].flag == (
        "Start date Dec 5 passed. Still on? New date?"
    )
    assert by_title["Soon job"].can_mark_done
    assert not by_title["Agent's idea"].can_mark_done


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
    assert line.waits == "After: Buy posts"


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
    assert alice.to_decide[0].meta == "Kitchen · Bob chose Oak · 1 task waits on it"
    assert {line.item.title for line in alice.ours_to_decide} == {
        "Either of us",
        "Both of us",
    }
    assert decisions_for(Words(await read_home(uow, NOW), ALICE.id))[2] == 1
    bob = await _view(uow, BOB.id)
    assert [line.item.title for line in bob.to_decide] == ["Bob alone"]


def _projects_in_order(read: HomeRead) -> list[str]:
    projects = [i for i in read.items.values() if i.type == "project"]
    return [p.title for p in sorted(projects, key=project_key(read))]


async def test_projects_sit_underway_first_and_count_their_tasks_done() -> None:
    quiet = make_item(
        id=uuid4(), type="project", title="A quiet project", parent_id=None,
        owner_person_id=BOB.id, created_at=MADE,
    )  # fmt: skip
    new = evolve(quiet, id=uuid4(), title="A new project")
    done = _task("Hang the cabinets", status="done")
    read = await read_home(_uow([PROJECT, quiet, new, TASK, done]), NOW)
    assert _projects_in_order(read) == ["Kitchen", "A new project", "A quiet project"]
    assert [progress_of(read, p) for p in (PROJECT, quiet)] == [(1, 2), (0, 0)]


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
    read = await read_home(_uow(items, phases=[soon, later]), NOW)
    assert _projects_in_order(read) == [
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
        assert (line.late, line.waits) == (True, "After: Get the permit")
        assert line.flag == "Firm due Dec 3 passed. Done, or what now?"
        assert line.can_mark_done


async def test_an_ask_due_to_chase_is_its_lines_flag() -> None:
    wait = {"waiting_on_party_id": OAK.id}
    fresh = _task("Fence quote", **wait, asked_on=date(2026, 12, 1),
                  expect_by=date(2026, 12, 20))  # fmt: skip
    old = _task("Gate quote", **wait, asked_on=date(2026, 10, 1))
    uow = _uow([PROJECT, fresh, old], parties=PARTIES)
    read = await read_home(uow, NOW)
    assert Words(read, ALICE.id).asked(fresh) == "Waits on Oak Fence Co, asked Dec 1"
    view = await first_view(uow, ALICE.id, read)
    [chase] = view.needs_you
    assert (chase.item.title, chase.asked) == ("Gate quote", None)
    assert chase.flag == "Waits on Oak Fence Co, asked Oct 1. No answer yet: ask again?"


async def test_a_done_project_says_what_it_holds_and_who_closed_it() -> None:
    items, done = _settled_history()
    task = _task("Fit the sink", parent_id=done.id, status="done")
    closed = _change(LATER, "status", "done", "applied", record_id=done.id)
    read = await read_home(_uow([*items, task], [*_imported_all(items), closed]), NOW)
    assert holds_words(read, done) == "21 decisions · 1 task"
    assert closing(Words(read, ALICE.id), done) == closed
    imported_only = await read_home(_uow(items, _imported_all(items)), NOW)
    assert closing(Words(imported_only, ALICE.id), done) is None


async def test_who_decided_a_settled_decision() -> None:
    imported = _decision("Imported", status="final", decided_by="not_recorded")
    chosen = _decision("Chosen", status="decided")
    both = _decision("Both", status="final", decided_by="both")
    by_alice = _change(LATER, "status", "decided", "applied", record_id=chosen.id)
    import_settled = evolve(
        by_alice, id=uuid4(), record_id=imported.id, new_value="final",
        actor_kind="import", person_id=None,
    )  # fmt: skip
    read = await read_home(
        _uow([PROJECT, imported, chosen, both], [by_alice, import_settled]),
        NOW,
    )  # fmt: skip
    found = {
        i.title: decided_by(read, i, read.settled.get(i.id))
        for i in read.items.values()
        if i.type == "decision"
    }
    assert found == {
        "Imported": None,
        "Chosen": (ALICE.id, "Dec 9"),
        "Both": (None, None),
    }


async def test_the_reader_sees_only_their_own_open_captures() -> None:
    mine = make_capture(id=uuid4(), person_id=BOB.id, text="Oil the hinges")
    hers = make_capture(id=uuid4(), text="Call the roofer")
    uow = _uow([PROJECT, TASK])
    uow.captures.list_all.return_value = [hers, mine]
    assert (await _view(uow, BOB.id)).captures == (mine,)


async def test_the_first_view_reads_no_whole_log() -> None:
    items, _ = _settled_history()
    uow = _uow(items, [*_imported_all(items), BASE, _agent("applied")])
    await first_view(uow, ALICE.id, await read_home(uow, NOW))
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
