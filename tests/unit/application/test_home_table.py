"""The Home table's rule: views, search, filters, sorts, groups, and pages, with
counts over the whole filtered set."""

from datetime import date
from uuid import UUID

from attrs import define
import pytest

from src.application.use_cases.home.lists import date_buckets
from src.application.use_cases.home.table import (
    Add,
    Empty,
    Filter,
    Group,
    GroupBy,
    ListParams,
    ListSpec,
    Option,
    Row,
    Sort,
    View,
    col,
    matching,
    run_list,
    ungrouped,
)
from src.domain.exceptions import ValidationError


@define(frozen=True)
class Job:
    n: int
    title: str
    who: str | None
    color: str
    done: bool = False
    due: int | None = None


JOBS = [
    Job(1, "Paint the fence", "Alice", "red", due=3),
    Job(2, "Fix the gate", "Bob", "blue", due=1),
    Job(3, "Sand the deck", None, "red"),
    Job(4, "Order posts", "Alice", "blue", done=True, due=2),
    Job(5, "Paint the shed", "Bob", "red", due=5),
]
COLUMNS = (
    col("title", "Job", "title", None, 240),
    col("due", "Due", "date", 92, 80),
    col("who", "Who", "who", 150, 120, 1),
    col("color", "Color", "text", 96, 80, 2),
)


ADD_JOB = Add(label="Add a job", type="task")


def _spec(keep_empty: bool = False) -> ListSpec[Job]:
    def colors(_keys: set[str]) -> list[Group]:
        return [
            Group(key=k, label=k.title(), adds=(ADD_JOB,))
            for k in ("red", "blue", "green")
        ]

    return ListSpec(
        kind="job",
        views=(
            View(
                key="open",
                label="Open",
                holds=lambda j: not j.done,
                sort="order",
                group="color",
                columns=COLUMNS,
                empty=Empty(title="No open jobs."),
            ),
            View(
                key="all",
                label="All",
                holds=lambda _j: True,
                sort="order",
                group="none",
                columns=COLUMNS,
                empty=Empty(title="No jobs."),
                sorts=("order", "due", "late"),
            ),
            View(
                key="done",
                label="Done",
                holds=lambda j: j.done,
                sort="order",
                group="color",
                columns=COLUMNS,
                empty=Empty(title="No done jobs."),
                adds=False,
            ),
        ),
        sorts=(
            Sort(
                key="order", label="Order", direction="ascending", value=lambda j: j.n
            ),
            Sort(key="due", label="Due", direction="ascending", value=lambda j: j.due),
            Sort(
                key="late",
                label="Latest",
                direction="descending",
                value=lambda j: j.due,
                only_in_views=True,
            ),
        ),
        adds=(ADD_JOB,),
        group_bys=(
            GroupBy(
                key="color",
                label="Color",
                of=lambda j: j.color,
                groups=colors,
                keep_empty=keep_empty,
                hides=("who",),
            ),
            ungrouped("Jobs", (ADD_JOB,)),
        ),
        filters=(
            Filter(
                key="who",
                label="Who",
                values=lambda j: [Option(j.who or "none", j.who or "Nobody")],
            ),
            Filter(
                key="color",
                label="Color",
                values=lambda j: [Option(j.color, j.color.title())],
            ),
        ),
        row=lambda j, g: Row(id=_id(j.n), type="job", group_key=g),
        search=lambda j: j.title.casefold(),
    )


def _id(n: int) -> UUID:
    return UUID(int=n)


def _ids(read_rows: tuple[Row, ...]) -> list[int]:
    return [r.id.int for r in read_rows]


def test_a_view_holds_its_records_in_group_order_with_counts() -> None:
    read = run_list(_spec(), JOBS, ListParams())
    assert [(g.key, g.count) for g in read.groups] == [("red", 3), ("blue", 1)]
    assert _ids(read.rows) == [1, 3, 5, 2]
    assert [r.group_key for r in read.rows] == ["red", "red", "red", "blue"]
    assert read.total == 4
    assert [(v.key, v.count) for v in read.controls.views] == [
        ("open", 4),
        ("all", 5),
        ("done", 1),
    ]
    assert read.sorted_words is None


def test_a_grouping_that_keeps_empty_groups_lists_them() -> None:
    read = run_list(_spec(keep_empty=True), JOBS, ListParams())
    assert [(g.key, g.count) for g in read.groups] == [
        ("red", 3),
        ("blue", 1),
        ("green", 0),
    ]


def test_a_search_or_a_filter_on_the_grouping_leaves_empty_groups_out() -> None:
    spec = _spec(keep_empty=True)
    searched = run_list(spec, JOBS, ListParams(q="paint"))
    assert [g.key for g in searched.groups] == ["red"]
    filtered = run_list(spec, JOBS, ListParams(filters=("color:blue",)))
    assert [g.key for g in filtered.groups] == ["blue"]


def test_values_of_one_filter_add_up_and_filters_narrow_each_other() -> None:
    spec = _spec()
    both = run_list(spec, JOBS, ListParams(filters=("who:Alice", "who:none")))
    assert sorted(_ids(both.rows)) == [1, 3]
    narrowed = run_list(spec, JOBS, ListParams(filters=("who:Alice", "color:blue")))
    assert _ids(narrowed.rows) == []
    assert narrowed.empty == Empty(title="No matches")


def test_a_filters_options_count_what_the_other_filters_keep() -> None:
    read = run_list(_spec(), JOBS, ListParams(filters=("color:red",)))
    who = next(f for f in read.controls.filters if f.key == "who")
    assert [(o.value, o.count) for o in who.options] == [
        ("Alice", 1),
        ("Bob", 1),
        ("none", 1),
    ]
    color = next(f for f in read.controls.filters if f.key == "color")
    assert [(o.value, o.count) for o in color.options] == [("blue", 1), ("red", 3)]
    assert color.active == ("red",)


def test_records_with_no_value_for_the_sort_go_last_either_way() -> None:
    spec = _spec()
    up = run_list(spec, JOBS, ListParams(view="all", sort="due"))
    assert _ids(up.rows) == [2, 4, 1, 5, 3]
    assert up.sorted_words == "Sorted by Due"
    down = run_list(spec, JOBS, ListParams(view="all", sort="late"))
    assert _ids(down.rows) == [5, 1, 4, 2, 3]


def test_a_page_is_cut_from_the_whole_order_and_counts_cover_the_whole_set() -> None:
    spec = _spec()
    first = run_list(spec, JOBS, ListParams(limit=2))
    assert _ids(first.rows) == [1, 3]
    assert first.next_cursor == "2"
    assert [(g.key, g.count) for g in first.groups] == [("red", 3), ("blue", 1)]
    assert first.total == 4
    rest = run_list(spec, JOBS, ListParams(limit=2, cursor=first.next_cursor))
    assert _ids(rest.rows) == [5, 2]
    assert rest.next_cursor is None


def test_a_column_is_sortable_when_its_key_is_an_offered_sort() -> None:
    open_view = run_list(_spec(), JOBS, ListParams())
    assert {c.key for c in open_view.columns if c.sortable} == {"due"}
    assert [s.key for s in open_view.controls.sorts] == ["order", "due"]
    all_view = run_list(_spec(), JOBS, ListParams(view="all"))
    assert [s.key for s in all_view.controls.sorts] == ["order", "due", "late"]


def test_empty_is_one_line_and_no_matches_when_narrowed() -> None:
    searched = run_list(_spec(), JOBS, ListParams(q="zzz"))
    assert searched.empty == Empty(title="No matches")
    assert searched.q == "zzz"
    assert searched.rows == ()
    nothing = run_list(_spec(), [], ListParams())
    assert nothing.empty == Empty(title="No open jobs.", adds=(ADD_JOB,))


@pytest.mark.parametrize(
    ("params", "adds"),
    [
        (ListParams(), True),
        (ListParams(sort="due"), True),
        (ListParams(view="done"), False),
        (ListParams(q="the"), False),
        (ListParams(filters=("color:red",)), False),
    ],
)
def test_a_list_adds_only_where_the_new_record_shows(
    params: ListParams, adds: bool
) -> None:
    read = run_list(_spec(), JOBS, params)
    assert read.groups
    assert {bool(g.adds) for g in read.groups} == {adds}
    empty = run_list(_spec(), [], params).empty
    assert bool(empty.adds) == adds


def test_grouped_marks_the_group_column_and_its_extras() -> None:
    by_color = run_list(_spec(), JOBS, ListParams())
    assert {c.key for c in by_color.columns if c.grouped} == {"color", "who"}
    ungrouped_read = run_list(_spec(), JOBS, ListParams(view="all"))
    assert not any(c.grouped for c in ungrouped_read.columns)


def test_no_grouping_is_one_group_with_an_add_row() -> None:
    read = run_list(_spec(), JOBS, ListParams(view="all"))
    [group] = read.groups
    assert (group.key, group.label, group.count, group.adds) == (
        "none",
        "Jobs",
        5,
        (ADD_JOB,),
    )
    assert [g.label for g in read.controls.group_bys] == ["Color", "None"]


def test_matching_keeps_the_given_order() -> None:
    found = matching(_spec(), list(reversed(JOBS)), ListParams(filters=("who:Bob",)))
    assert [j.n for j in found] == [5, 2]


@pytest.mark.parametrize(
    "params",
    [
        ListParams(view="later"),
        ListParams(sort="nowhere"),
        ListParams(sort="late"),
        ListParams(group="size"),
        ListParams(filters=("size:big",)),
        ListParams(filters=("who",)),
        ListParams(cursor="next"),
        ListParams(limit=0),
    ],
    ids=[
        "view",
        "sort",
        "sort kept for a view",
        "group",
        "filter",
        "filter without value",
        "cursor",
        "limit",
    ],
)
def test_a_request_the_list_does_not_offer_is_refused(params: ListParams) -> None:
    with pytest.raises(ValidationError):
        run_list(_spec(), JOBS, params)


def test_by_date_buckets_run_monday_to_sunday() -> None:
    buckets = date_buckets(date(2026, 12, 17))
    assert [(k, label, start, end) for k, label, start, end in buckets[:5]] == [
        ("this_week", "This week", date(2026, 12, 17), date(2026, 12, 20)),
        ("next_week", "Next week", date(2026, 12, 21), date(2026, 12, 27)),
        ("rest_of_month", "Later in December", date(2026, 12, 28), date(2026, 12, 31)),
        ("month_1", "January", date(2027, 1, 1), date(2027, 1, 31)),
        ("month_2", "February", date(2027, 2, 1), date(2027, 2, 28)),
    ]
    assert buckets[5][:3] == ("later", "Later", date(2027, 3, 1))
