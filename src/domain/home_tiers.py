"""Which status moves a plain write makes: one table for people and agents.

Every write that keeps the rules applies at once, whoever makes it; a move not in the
table is refused for everyone. ``STATUS_MOVES`` names each move a plain write may
make, from a status (None for a new item) to another. A decision's choice moves with
Choose and Reopen, a merge with Merge. ``TYPE_REFUSED`` names the moves refused for a
type: a decision or option is never done (it settles with Choose, or is dropped).
An item is done only when nothing under it is unfinished (``done_refusal``).
"""

from collections.abc import Callable, Iterable
from typing import Final

from src.domain.entities.home import (
    ITEM_STATUSES,
    UNFINISHED_STATUSES,
    Item,
    ItemStatus,
    ItemType,
)

_CHOSEN: Final[tuple[ItemType, ...]] = ("decision", "option")
# The statuses a plain write sets; the rest move with Choose, Reopen, and Merge.
_PLAIN: Final[tuple[ItemStatus, ...]] = (
    "proposed",
    "open",
    "on_hold",
    "done",
    "dropped",
)
_NEW: Final[tuple[ItemStatus, ...]] = ("proposed", "open", "on_hold")

# (from, to): the moves among the plain statuses, and the statuses a new item starts at.
STATUS_MOVES: Final[frozenset[tuple[ItemStatus | None, ItemStatus]]] = frozenset({
    *((a, b) for a in _PLAIN for b in _PLAIN if a != b),
    *((None, b) for b in _NEW),
})
TYPE_REFUSED: Final[frozenset[tuple[ItemType, ItemStatus]]] = frozenset(
    (t, "done") for t in _CHOSEN
)


def may_move(item_type: ItemType, old: ItemStatus | None, new: object) -> bool:
    """Whether a plain write may move an item from ``old`` to ``new``."""
    if new == old:
        return True
    if new not in ITEM_STATUSES:
        return False
    return (item_type, new) not in TYPE_REFUSED and (old, new) in STATUS_MOVES


# Why a status move is refused: the first that fits, in words a person or agent reads.
_REFUSALS: Final[
    tuple[tuple[Callable[[ItemType, ItemStatus | None, object], bool], str], ...]
] = (
    (
        lambda _t, _a, b: b in {"decided", "final"},
        "Record a decision's choice with Choose (choose_option for an agent)",
    ),
    (lambda _t, _a, b: b == "merged", "Merge an item with Merge"),
    (
        lambda _t, a, _b: a in {"decided", "final"},
        "Reopen the decision to change its status (reopen_decision for an agent, "
        "only when an owner asks for it)",
    ),
    (lambda _t, a, _b: a == "merged", "A merged item stays merged"),
    (
        lambda t, _a, b: b == "done" and t in _CHOSEN,
        "A decision settles with Choose; drop it to close it without a choice",
    ),
    (lambda _t, a, _b: a is None, "A new item starts Proposed, open, or on hold"),
)


def status_refusal(item_type: ItemType, old: ItemStatus | None, new: object) -> str:
    """Why a status move is refused."""
    return next(
        (why for fits, why in _REFUSALS if fits(item_type, old, new)),
        f"No such status move: {old} to {new}",
    )


def done_refusal(under: Iterable[Item]) -> str | None:
    """Why an item with ``under`` below it may not be done; None when it may."""
    open_under = sum(1 for i in under if i.status in UNFINISHED_STATUSES)
    if not open_under:
        return None
    return (
        f"{open_under} item(s) under this one are still open; finish or drop them first"
    )
