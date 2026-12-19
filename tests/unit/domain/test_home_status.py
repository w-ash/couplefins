from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from attrs import evolve
import pytest

from src.domain.entities.home import Blocker, Item, ItemDate, Party
from src.domain.home_status import build_home, day_text, decide_by, item_view
from tests.fixtures.factories import ALICE, make_item

NOW = datetime(2026, 12, 10, 9, tzinfo=UTC)
TODAY = NOW.date()


def item(type_: str = "task", parent: UUID | None = None, **kw: object) -> Item:
    fields: dict[str, object] = {
        "type": type_,
        "title": f"A {type_}",
        "parent_id": parent,
        "created_at": NOW - timedelta(days=30),
    }
    if type_ in {"project", "decision"}:
        fields["owner_person_id"] = ALICE.id
    if type_ == "decision":
        fields["pick"] = "one"
    return make_item(**fields | kw)


def dated(
    i: Item, kind: str, value: date | None, confirmed: date | None = None
) -> ItemDate:
    return ItemDate(
        id=uuid4(),
        item_id=i.id,
        kind=kind,
        value=value,
        source="mail",
        confirmed_on=confirmed,  # type: ignore[arg-type]
    )


def link(i: Item, blocker: Item) -> Blocker:
    return Blocker(
        id=uuid4(),
        item_id=i.id,
        blocker_id=blocker.id,
        added_change_id=None,
        ended_change_id=None,
    )


OAK = Party(id=uuid4(), name="Oak Fence Co", kind="firm")


def firm_decision(parent: UUID, due: date) -> Item:
    return item(
        "decision",
        parent=parent,
        firm_due=due,
        firm_due_set_by_party_id=OAK.id,
        miss_cost="a fee",
        fallback_option_id=uuid4(),
    )


def views(items: list[Item], links=(), dates=(), changed=None):
    home = build_home(items, links, dates, changed or {i.id: NOW for i in items}, [OAK])
    return lambda i: item_view(home, i, NOW)


class TestTaskState:
    def test_ready(self) -> None:
        p = item("project")
        t = item(parent=p.id)
        assert views([p, t])(t).state == "ready"

    @pytest.mark.parametrize("status", ["done", "dropped", "proposed", "on_hold"])
    def test_status_wins(self, status: str) -> None:
        p = item("project")
        t = item(parent=p.id, status=status)
        assert views([p, t])(t).state == status

    def test_blocked_until_blocker_done(self) -> None:
        p = item("project")
        a, b = item(parent=p.id), item(parent=p.id)
        assert views([p, a, b], [link(a, b)])(a).state == "blocked"
        assert views([p, a, evolve(b, status="done")], [link(a, b)])(a).state == "ready"

    def test_blocker_on_parent_blocks_children(self) -> None:
        p, other = item("project"), item("project")
        parent = item(parent=p.id)
        child = item(parent=parent.id)
        blocker = item(parent=other.id)
        assert (
            views([p, other, parent, child, blocker], [link(parent, blocker)])(
                child
            ).state
            == "blocked"
        )

    def test_inactive_under_a_pending_option(self) -> None:
        p = item("project")
        d = item("decision", parent=p.id)
        o = item("option", parent=d.id)
        work = item(parent=o.id)
        assert views([p, d, o, work])(work).state == "inactive"

    def test_active_under_a_chosen_option(self) -> None:
        p = item("project")
        d = item("decision", parent=p.id, status="final")
        o = item("option", parent=d.id, status="decided")
        work = item(parent=o.id)
        assert views([p, d, o, work])(work).state == "ready"

    def test_waiting(self) -> None:
        p = item("project")
        t = item(parent=p.id, waiting_on_party_id=uuid4(), asked_on=TODAY)
        assert views([p, t])(t).state == "waiting"

    def test_underway_then_late(self) -> None:
        p = item("project")
        t = item(parent=p.id)
        v = views([p, t], dates=[dated(t, "started", TODAY - timedelta(days=2))])
        assert v(t).state == "underway"
        late = views(
            [p, t],
            dates=[
                dated(t, "started", TODAY - timedelta(days=2)),
                dated(t, "finish", TODAY - timedelta(days=1)),
            ],
        )
        assert late(t).state == "late"

    def test_firm_due_passed_is_late(self) -> None:
        p = item("project")
        t = item(
            parent=p.id,
            firm_due=TODAY - timedelta(days=1),
            firm_due_set_by_party_id=uuid4(),
            miss_cost="a fee",
        )
        assert views([p, t])(t).state == "late"

    def test_a_passed_firm_due_is_late_whatever_else_is_true(self) -> None:
        p = item("project")
        blocker = item(parent=p.id)
        due = TODAY - timedelta(days=7)
        t = item(
            parent=p.id,
            waiting_on_party_id=OAK.id,
            asked_on=TODAY - timedelta(days=3),
            firm_due=due,
            firm_due_set_by_party_id=OAK.id,
            miss_cost="a fee",
        )
        for found in (t, evolve(t, status="on_hold")):
            view = views([p, blocker, found], [link(found, blocker)])(found)
            assert (view.state, view.flags) == ("late", ("firm_due_passed",))
            assert view.note == "Firm due Dec 3 passed. Done, or what now?"

    def test_an_open_decision_past_its_firm_due_is_late(self) -> None:
        p = item("project")
        blocker = item(parent=p.id)
        d = item(
            "decision",
            parent=p.id,
            firm_due=TODAY - timedelta(days=1),
            firm_due_set_by_party_id=OAK.id,
            miss_cost="a fee",
            fallback_option_id=uuid4(),
        )
        assert views([p, blocker, d], [link(d, blocker)])(d).state == "late"
        settled = evolve(d, status="final")
        view = views([p, settled])(settled)
        assert (view.state, view.flags) == ("final", ())


class TestFlags:
    def test_no_news_after_14_days_underway(self) -> None:
        p = item("project")
        t = item(parent=p.id)
        started = [dated(t, "started", TODAY - timedelta(days=20))]
        old = {t.id: NOW - timedelta(days=14), p.id: NOW}
        assert "no_news" in views([p, t], dates=started, changed=old)(t).flags
        fresh = {t.id: NOW - timedelta(days=13), p.id: NOW}
        assert "no_news" not in views([p, t], dates=started, changed=fresh)(t).flags

    def test_date_passed_not_confirmed(self) -> None:
        p = item("project")
        t = item(parent=p.id)
        booked = dated(
            t, "booked", TODAY - timedelta(days=1), confirmed=TODAY - timedelta(days=5)
        )
        assert "not_confirmed" in views([p, t], dates=[booked])(t).flags
        confirmed = dated(t, "booked", TODAY - timedelta(days=1), confirmed=TODAY)
        assert "not_confirmed" not in views([p, t], dates=[confirmed])(t).flags

    def test_a_started_date_is_a_fact_and_never_flags(self) -> None:
        # Underway with its finish ahead: the only passed date is when it started.
        p = item("project")
        t = item(parent=p.id)
        dates = [
            dated(t, "started", TODAY - timedelta(days=5)),
            dated(t, "finish", TODAY + timedelta(days=30)),
        ]
        view = views([p, t], dates=dates)(t)
        assert (view.state, view.flags, view.note) == ("underway", (), None)

    def test_a_passed_start_flags_until_the_work_starts(self) -> None:
        p = item("project")
        t = item(parent=p.id)
        start = dated(t, "start", date(2026, 12, 1))
        view = views([p, t], dates=[start])(t)
        assert view.flags == ("not_confirmed",)
        assert view.note == "Start date Dec 1 passed. Still on? New date?"
        begun = views([p, t], dates=[start, dated(t, "started", date(2026, 12, 2))])
        assert begun(t).flags == ()

    def test_each_flag_names_its_date_and_next_step(self) -> None:
        p = item("project")
        t = item(
            parent=p.id,
            waiting_on_party_id=OAK.id,
            asked_on=date(2026, 11, 2),
            expect_by=date(2026, 12, 1),
        )
        finish = dated(t, "finish", date(2025, 11, 27))
        assert views([p, t], dates=[finish])(t).note == (
            "Finish date Nov 27, 2025 passed. Still on? New date? "
            "Waits on Oak Fence Co, asked Nov 2. Expected by Dec 1, not in yet: "
            "ask again?"
        )
        asked = evolve(t, expect_by=None)
        assert views([p, asked])(asked).note == (
            "Waits on Oak Fence Co, asked Nov 2. No answer yet: ask again?"
        )
        u = item(parent=p.id)
        started = [dated(u, "started", TODAY - timedelta(days=20))]
        quiet = {u.id: datetime(2026, 11, 20, tzinfo=UTC), p.id: NOW}
        assert views([p, u], dates=started, changed=quiet)(u).note == (
            "No news since Nov 20. Still underway?"
        )

    def test_waiting_resurfaces_after_14_days(self) -> None:
        p = item("project")
        t = item(
            parent=p.id,
            waiting_on_party_id=uuid4(),
            asked_on=TODAY - timedelta(days=14),
        )
        assert "waiting_overdue" in views([p, t])(t).flags
        t2 = item(
            parent=p.id,
            waiting_on_party_id=uuid4(),
            asked_on=TODAY - timedelta(days=13),
        )
        assert "waiting_overdue" not in views([p, t2])(t2).flags


class TestProject:
    def test_not_known_with_undated_count(self) -> None:
        p = item("project", target=TODAY + timedelta(days=30))
        a, b, c = item(parent=p.id), item(parent=p.id), item(parent=p.id)
        v = views([p, a, b, c], dates=[dated(a, "finish", TODAY + timedelta(days=5))])(
            p
        )
        assert v.health == "not_known"
        assert v.undated == 2
        assert v.state == "not_started"

    def test_at_risk_when_forecast_past_target(self) -> None:
        p = item("project", target=TODAY + timedelta(days=3))
        a = item(parent=p.id)
        v = views([p, a], dates=[dated(a, "finish", TODAY + timedelta(days=5))])(p)
        assert v.health == "at_risk"
        assert v.forecast == TODAY + timedelta(days=5)

    def test_on_track_and_underway(self) -> None:
        p = item("project", target=TODAY + timedelta(days=30))
        a = item(parent=p.id)
        v = views(
            [p, a],
            dates=[
                dated(a, "finish", TODAY + timedelta(days=5)),
                dated(a, "started", TODAY),
            ],
        )(p)
        assert (v.state, v.health) == ("underway", "on_track")

    @pytest.mark.parametrize(
        ("decision_due", "task_finish", "health"),
        [
            (TODAY - timedelta(days=1), TODAY + timedelta(days=5), "late"),
            (TODAY + timedelta(days=5), TODAY - timedelta(days=1), "late"),
            (TODAY + timedelta(days=5), TODAY + timedelta(days=5), "on_track"),
        ],
        ids=["late-decision", "late-task", "neither"],
    )
    def test_late_by_a_late_decision_or_task(
        self, decision_due: date, task_finish: date, health: str
    ) -> None:
        p = item("project", target=TODAY + timedelta(days=30))
        d = firm_decision(p.id, decision_due)
        t = item(parent=p.id)
        v = views([p, d, t], dates=[dated(t, "finish", task_finish)])(p)
        assert v.health == health

    def test_a_late_decision_behind_a_pending_option_does_not_count(self) -> None:
        p = item("project", target=TODAY + timedelta(days=30))
        d = firm_decision(p.id, TODAY + timedelta(days=5))
        o = item("option", parent=d.id)
        inner = firm_decision(o.id, TODAY - timedelta(days=1))
        t = item(parent=p.id)
        v = views(
            [p, d, o, inner, t], dates=[dated(t, "finish", TODAY + timedelta(days=5))]
        )(p)
        assert v.health == "on_track"


class TestDecideBy:
    def test_from_blocked_work_start_less_lead_time(self) -> None:
        p = item("project")
        d = item("decision", parent=p.id)
        o = item("option", parent=d.id)
        order = item(parent=o.id, lead_time_days=10)
        blocked = item(parent=p.id)
        home = build_home(
            [p, d, o, order, blocked],
            [link(blocked, d)],
            [
                dated(order, "start", TODAY + timedelta(days=30)),
                dated(blocked, "start", TODAY + timedelta(days=25)),
            ],
            {},
        )
        assert decide_by(home, d) == TODAY + timedelta(days=20)

    def test_own_target_counts_and_the_earliest_wins(self) -> None:
        p = item("project")
        d = item("decision", parent=p.id, target=TODAY + timedelta(days=12))
        o = item("option", parent=d.id)
        order = item(parent=o.id)
        later = [dated(order, "start", TODAY + timedelta(days=30))]
        sooner = [dated(order, "start", TODAY + timedelta(days=5))]
        assert decide_by(
            build_home([p, d, o, order], [], later, {}), d
        ) == TODAY + timedelta(days=12)
        assert decide_by(
            build_home([p, d, o, order], [], sooner, {}), d
        ) == TODAY + timedelta(days=5)


class TestStartsAfter:
    def test_task_waiting_on_another_projects_finish(self) -> None:
        p1, p2 = item("project"), item("project")
        later = item(parent=p2.id)
        t = item(parent=p1.id)
        finish = TODAY + timedelta(days=12)
        v = views([p1, p2, later, t], [link(t, p2)], [dated(later, "finish", finish)])
        assert v(t).starts_after == finish


class TestAreas:
    def test_own_then_places_then_parent(self) -> None:
        from src.domain.home_status import areas

        p = item("project", area_key="yard")
        own = item(parent=p.id, area_key="studio")
        placed = item(parent=p.id)
        inherited = item(parent=p.id)
        two_places = item(parent=p.id)
        home = build_home([p, own, placed, inherited, two_places], [], [], {})
        found = areas(home, {placed.id: ["kitchen"], two_places.id: ["a", "b"]})
        assert found[own.id] == "studio"
        assert found[placed.id] == "kitchen"
        assert found[inherited.id] == "yard"
        assert found[two_places.id] == "yard"


def test_a_project_with_only_undated_decisions_is_not_known() -> None:
    p = item("project")
    d = item("decision", parent=p.id)
    v = views([p, d])(p)
    assert (v.health, v.undated) == ("not_known", 0)


def test_a_settled_project_with_no_dated_open_task_is_on_track() -> None:
    p = item("project")
    d = item("decision", parent=p.id, status="final")
    chosen = item("option", parent=d.id, status="decided")
    done = item("task", parent=chosen.id, status="done")
    dropped = item("option", parent=d.id, status="dropped")
    idle = item("task", parent=dropped.id)
    v = views([p, d, chosen, done, dropped, idle])(p)
    assert (v.health, v.undated) == ("on_track", 0)


def test_an_open_option_under_a_decided_decision_is_not_open_work() -> None:
    p = item("project")
    d = item("decision", parent=p.id, status="decided")
    chosen = item("option", parent=d.id, status="decided")
    other = item("option", parent=d.id)
    held = item("task", parent=other.id)
    v = views([p, d, chosen, other, held])(p)
    assert v.health == "on_track"


class TestDayText:
    @pytest.mark.parametrize(
        ("day", "text"),
        [
            (date(2027, 6, 18), "Jun 18"),
            (date(2027, 6, 19), "Jun 19, 2027"),
            (date(2026, 6, 18), "Jun 18"),
            (date(2026, 6, 17), "Jun 17, 2026"),
            (date(2027, 1, 6), "Jan 6"),
            (date(2026, 12, 18), "Dec 18"),
        ],
    )
    def test_names_the_year_only_more_than_six_months_from_today(
        self, day: date, text: str
    ) -> None:
        assert day_text(day, date(2026, 12, 18)) == text

    def test_across_a_years_end_a_near_date_has_no_year(self) -> None:
        assert day_text(date(2026, 12, 31), date(2027, 1, 1)) == "Dec 31"
