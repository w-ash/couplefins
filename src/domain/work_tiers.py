"""Who may change what in the tracker: the "who may change what" table in
docs/backlog/v1.17.x.md, written once.

A change applies at once, is held for the person an agent's token acts for, or is
refused. A person's change applies or is refused; only an agent's is held.

- Fields: an agent sets ``AT_ONCE`` fields at once, never sets ``NEVER`` fields, and
  every other field is held.
- Status: ``STATUS_MOVES`` names each move a plain write may make, from a status (None
  for a new item) to another, with its tier for a person and for an agent. A move not
  named is refused for both: a decision's choice moves with Choose and Reopen, a merge
  with Merge. ``TYPE_MOVES`` names the moves whose tier depends on the item's type.
- A new item: its move to open and each field set on it are tiered as one write. When
  any part is held, the whole item lands Proposed, so it waits for its owner's yes with
  everything the agent gave it.
"""

from collections.abc import Callable, Iterable, Mapping
from typing import Final, Literal

from src.domain.entities.work import ITEM_STATUSES, ItemStatus, ItemType

type Tier = Literal["apply", "hold", "refuse"]
type Writer = Literal["person", "agent"]

AT_ONCE: Final = frozenset({
    "doer_party_id",
    "waiting_on_party_id",
    "asked_on",
    "expect_by",
    "firm_due",
    "firm_due_set_by_party_id",
    "miss_cost",
    "lead_time_days",
    "phase_id",
    "priority",
    "position",
})
NEVER: Final = frozenset({"notes"})

_LIVE: Final[tuple[ItemStatus, ...]] = ("open", "on_hold")
_CHOSEN: Final[tuple[ItemType, ...]] = ("decision", "option")
_PROPOSED_NEW: Final[tuple[ItemType, ...]] = ("project", "decision", "option")
_FROM: Final[tuple[ItemStatus | None, ...]] = (None, *ITEM_STATUSES)
# The statuses a plain write sets; the rest move with Choose, Reopen, and Merge.
_PLAIN: Final[tuple[ItemStatus, ...]] = (
    "proposed",
    "open",
    "on_hold",
    "done",
    "dropped",
)

# (from, to): (a person's tier, an agent's tier). A person moves among the plain
# statuses and makes a new item Proposed, open, or on hold. An agent does what a doer
# does to open work: holds it, takes it up again, or marks it done; its drop is held,
# and it says nothing to a Proposed item (the owner's yes or no) or to closed work.
STATUS_MOVES: Final[
    Mapping[tuple[ItemStatus | None, ItemStatus], tuple[Tier, Tier]]
] = {
    **{(a, b): ("apply", "refuse") for a in _PLAIN for b in _PLAIN if a != b},
    **{(None, b): ("apply", "refuse") for b in _LIVE},
    (None, "proposed"): ("apply", "apply"),
    (None, "open"): ("apply", "apply"),
    **{(a, b): ("apply", "apply") for a in _LIVE for b in (*_LIVE, "done") if a != b},
    **{(a, "dropped"): ("apply", "hold") for a in _LIVE},
}
# Moves whose tier depends on the type: a decision or option is never done (it settles
# with Choose, or is dropped), and an agent's new project, decision, or option is held.
TYPE_MOVES: Final[
    Mapping[tuple[ItemType, ItemStatus | None, ItemStatus], tuple[Tier, Tier]]
] = {
    **{(t, a, "done"): ("refuse", "refuse") for t in _CHOSEN for a in _FROM},
    **{(t, None, "open"): ("apply", "hold") for t in _PROPOSED_NEW},
}


def status_tier(
    writer: Writer, item_type: ItemType, old: ItemStatus | None, new: object
) -> Tier:
    """The tier of a plain write that moves an item from ``old`` to ``new``."""
    if new == old:
        return "apply"
    if new not in ITEM_STATUSES:
        return "refuse"
    tiers = TYPE_MOVES.get((item_type, old, new)) or STATUS_MOVES.get(
        (old, new), ("refuse", "refuse")
    )
    return tiers[1] if writer == "agent" else tiers[0]


# Why a status move is refused: the first that fits, in words a person or agent reads.
_REFUSALS: Final[
    tuple[tuple[Callable[[ItemType, ItemStatus | None, object], bool], str], ...]
] = (
    (
        lambda _t, _a, b: b in {"decided", "final"},
        "Record a decision's choice with Choose",
    ),
    (lambda _t, _a, b: b == "merged", "Merge an item with Merge"),
    (
        lambda _t, a, _b: a in {"decided", "final"},
        "Reopen the decision to change its status",
    ),
    (lambda _t, a, _b: a == "merged", "A merged item stays merged"),
    (
        lambda t, _a, b: b == "done" and t in _CHOSEN,
        "A decision settles with Choose; drop it to close it without a choice",
    ),
    (lambda _t, a, _b: a is None, "A new item starts Proposed, open, or on hold"),
    (
        lambda _t, a, _b: a == "proposed",
        "A Proposed item waits for its owner's yes or no",
    ),
    (lambda _t, a, _b: a in {"done", "dropped"}, "A person reopens closed work"),
)


def status_refusal(item_type: ItemType, old: ItemStatus | None, new: object) -> str:
    """Why a status move is refused."""
    return next(
        (why for fits, why in _REFUSALS if fits(item_type, old, new)),
        f"Not an agent's to set: {old} to {new}",
    )


def field_tier(field: str) -> Tier:
    """An agent's tier for a field other than status."""
    if field in NEVER:
        return "refuse"
    return "apply" if field in AT_ONCE else "hold"


def tier_of(
    item_type: ItemType, old: ItemStatus | None, field: str, value: object
) -> Tier:
    """An agent's tier for one field change of an item at status ``old``."""
    if field == "status":
        return status_tier("agent", item_type, old, value)
    return field_tier(field)


def agent_new_status(
    item_type: ItemType, fields: Iterable[str], proposed: bool = False
) -> ItemStatus:
    """The status an agent's new item lands at: open when its move to open and every
    field it sets apply at once, else Proposed. ``proposed`` says the source does not
    state the work plainly."""
    tiers = [status_tier("agent", item_type, None, "open"), *map(field_tier, fields)]
    return "open" if not proposed and set(tiers) == {"apply"} else "proposed"
