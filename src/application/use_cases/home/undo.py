"""Undo: the one step that takes back an agent's write, a person's own, or a filing.

An agent's changes apply at once and reach a person as writes (``by_write``): what one
agent write did to one item is one change, to review and to undo. A write that made its
item as Proposed (before agents' items landed open) reaches the person as a proposal
instead (``proposes``). The item's owner (either person when no one owns it) undoes a
write in one step: an item the agent made drops, as an owner's No drops a Proposed one; any other write gets back the values it replaced;
a capture it filed goes back to its person's Captured list, as it does on that
person's No to a Proposed item (``reopen_capture``). When anything the write set
changed since, Undo writes nothing, and the review shows both values instead of Undo.
Each undo is a change of its own that names the one it reverses; the write's changes
move to ``undone``, and undone writes are counted per token.

A person's own write, to an item, its dates, blockers, and places, or a party, place, or
phase, undoes the same way, from the toast that follows it; no one else undoes it.
An item's position never counts as changed since: its number shifts when another item in
its group moves. The item goes back to the place it had.

A person's filing or dismissal of a capture undoes the same way, from the Captured
section, by either person (``check_capture_actor``): the capture opens again, and an
item the filing made drops.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from itertools import groupby, starmap
from typing import Final, cast
from uuid import UUID

from attrs import define, evolve, fields_dict

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.home_writes import (
    CAPTURE,
    CAPTURE_NOT_YOURS,
    ITEM,
    PHASE,
    ChangeRecorder,
    WriteContext,
    apply_item_changes,
    as_text,
    field_value,
    lock_order,
    patched,
    require_item_for_update,
)
from src.application.use_cases._shared.one_commit import one_commit
from src.application.use_cases.home.decisions import reopen_decision
from src.application.use_cases.home.items import (
    apply_move,
    capture_context,
    reopen_capture,
    reviews,
    unmerge,
)
from src.application.use_cases.home.reads import SETTLED
from src.application.use_cases.home.undo_records import (
    ON_ITEM,
    RECORDS,
    RecordsNow,
    adds_record,
    call_changes,
    merge_of,
    moved_since,
    standing_values,
    undo_merge,
    undo_write,
)
from src.domain.entities.home import (
    ITEM_TYPES,
    Capture,
    Change,
    Item,
    Phase,
    by_write,
    descendants,
    format_ref,
    makes_record,
    owner_of,
    proposes,
)
from src.domain.exceptions import DomainError, ForbiddenError, ValidationError
from src.domain.literals import parse_literal
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

_DATE_FIELDS: Final = frozenset({"asked_on", "expect_by", "target", "firm_due"})
_INT_FIELDS: Final = frozenset({"lead_time_days", "position"})
# An item's fields in the order the item declares them, then its capture.
_FIELD_ORDER: Final = (*fields_dict(Item), "capture", "former_ids")
# Changes an undo of the write does not set back: a filing reopens its capture, and
# former IDs move back only with the unmerge of the item merged in.
_NOT_RESTORED: Final = frozenset({"capture", "former_ids"})
_GONE_FIELD: Final = "This change set a field items no longer have: it cannot be undone"


def parse_field(field: str, text: str | None) -> object:
    """A change log value back as the item field's own type."""
    if text is None:
        return None
    if field in _DATE_FIELDS:
        return date.fromisoformat(text)
    if field in _INT_FIELDS:
        return int(text)
    if field.endswith("_id"):
        return UUID(text)
    return text


async def _change(uow: UnitOfWorkProtocol, change_id: UUID) -> Change:
    return await require_by_id(uow.changes.get_by_id, change_id, "Change")


@define(frozen=True, slots=True)
class Moved:
    """A field an agent's write set that holds another value now."""

    field: str
    agent_value: str | None
    current_value: str | None


@define(frozen=True, slots=True)
class AgentWrite:
    """One agent write to an item, which its reviewer sees as one change.

    ``changes`` are the write's applied changes to the item; ``made`` says the write
    made the item. ``moved`` names what changed since: Undo is offered only when
    nothing did.
    """

    changes: tuple[Change, ...]
    made: bool
    moved: tuple[Moved, ...]
    # False for a party, place, or phase the agent added: nothing is deleted.
    undoable: bool = True


@define(frozen=True, slots=True)
class _Undo:
    """What undoing a write writes: each field's change with the value that comes
    back, the capture the write filed, and the capture a No reopened, to file again.
    Nothing is written when ``moved`` is set."""

    restore: Mapping[str, tuple[Change, object]]
    filed: tuple[Change, Capture] | None
    moved: tuple[Moved, ...]
    refile: tuple[Change, Capture] | None = None


def _sets_gone_field(write: tuple[Change, ...]) -> bool:
    """Whether the write changed a field items no longer have, which no undo sets back.
    A write that made its item undoes by dropping it, so it never does."""
    return not makes_record(write) and any(c.field not in _FIELD_ORDER for c in write)


def _restore(
    write: tuple[Change, ...],
) -> dict[str, tuple[Change, object]]:
    """Each field undo writes, with its change and the value that comes back."""
    if makes_record(write):
        made = next(c for c in write if c.field == "status")
        return {"status": (made, "dropped")}
    # Newest first: a field the write changed twice keeps its newest change, to check
    # against the item, and gets back the value its oldest change replaced.
    restore: dict[str, tuple[Change, object]] = {}
    for c in write:
        if c.field not in _NOT_RESTORED:
            newest = restore[c.field][0] if c.field in restore else c
            restore[c.field] = (newest, parse_field(c.field, c.old_value))
    return restore


async def _undo_of(
    uow: UnitOfWorkProtocol, write: tuple[Change, ...], item: Item
) -> _Undo:
    """Plan the undo of a write to the item. A made item drops, as an owner's No
    drops a Proposed one; any other write gets back the values it replaced. A capture
    the write filed goes back to its person's Captured list."""
    restore = _restore(write)
    moved = [
        Moved(f, c.new_value, now)
        for f, (c, _) in restore.items()
        if f != "position" and (now := as_text(field_value(item, f))) != c.new_value
    ]
    # The change that filed a capture onto the item; a No's reopening of one sets none.
    filing = next(
        (c for c in write if c.field == "capture" and c.new_value is not None), None
    )
    filed = None
    if filing is not None:
        if filing.value_read is None:
            raise ValidationError("This filing names no capture")
        capture = await require_by_id(
            uow.captures.get_by_id, UUID(filing.value_read), "Capture"
        )
        filed = (filing, capture)
        if capture.filed_item_id != item.id:
            moved.append(Moved("capture", filing.new_value, None))
    return _Undo(restore, filed, tuple(moved), await _reopened_by(uow, write, moved))


async def _reopened_by(
    uow: UnitOfWorkProtocol, write: tuple[Change, ...], moved: list[Moved]
) -> tuple[Change, Capture] | None:
    """The capture a No in the write reopened, with that change, to file again on
    undo; a capture filed or dismissed since counts as moved."""
    reopen = next(
        (
            c
            for c in write
            if c.field == "capture"
            and c.new_value is None
            and c.reverses_change_id is not None
        ),
        None,
    )
    if reopen is None or reopen.reverses_change_id is None:
        return None
    filing = await _change(uow, reopen.reverses_change_id)
    if filing.value_read is None:
        return None
    capture = await require_by_id(
        uow.captures.get_by_id, UUID(filing.value_read), "Capture"
    )
    if not capture.is_open:
        moved.append(Moved("capture", None, "filed or dismissed since"))
    return reopen, capture


async def _apply_undo(
    uow: UnitOfWorkProtocol, recorder: ChangeRecorder, item: Item, undo: _Undo
) -> bool:
    """Write the planned undo: False, and nothing written, when anything moved since."""
    if undo.moved:
        return False
    values = await standing_values(
        uow, item.id, {f: value for f, (_, value) in undo.restore.items()}
    )
    reverses = {f: c.id for f, (c, _) in undo.restore.items()}
    if values.keys() & {"type", "parent_id"}:
        item_type = values.pop("type", item.type)
        await apply_move(
            uow,
            recorder,
            item,
            parse_literal(str(item_type), ITEM_TYPES, "type"),
            cast(UUID | None, values.pop("parent_id", item.parent_id)),
            also=values,
            reverses=reverses,
        )
    elif values:
        await apply_item_changes(uow, recorder, item, values, {}, reverses)
    if undo.filed is not None:
        filing, capture = undo.filed
        await uow.captures.save(reopen_capture(recorder, item, filing, capture))
    if undo.refile is not None:
        reopen, capture = undo.refile
        recorder.record(
            ITEM,
            item.id,
            "capture",
            None,
            capture.text,
            value_read=str(capture.id),
            reverses=reopen.id,
        )
        recorder.record(
            CAPTURE, capture.id, "filed_as", None, format_ref(item.ref),
            reverses=reopen.id,
        )  # fmt: skip
        await uow.captures.save(evolve(capture, filed_item_id=item.id))
    return True


def reviews_write(
    person_id: UUID | None,
    write: tuple[Change, ...],
    item: Item,
    items: Mapping[UUID, Item],
) -> bool:
    """Whether the person reviews an agent's write to the item: its owner now does, and
    so does its owner before the write, when the write moved an item that was there or
    changed its owner; either person does where there was no owner."""
    if reviews(person_id, item, items):
        return True
    return not makes_record(write) and _owner_before(write, item, items) in {
        person_id,
        None,
    }


def _owner_before(
    write: tuple[Change, ...], item: Item, items: Mapping[UUID, Item]
) -> UUID | None:
    """The item's owner before the write: its own owner then, else the owner of the
    parent it had then (none for an item with no parent)."""
    old = {c.field: c.old_value for c in write}  # newest first: the oldest stays
    if "owner_person_id" not in old and "parent_id" not in old:
        return owner_of(item, items)
    own = old.get("owner_person_id", as_text(item.owner_person_id))
    if own:
        return UUID(own)
    parent_id = old.get("parent_id", as_text(item.parent_id))
    parent = items.get(UUID(parent_id)) if parent_id else None
    return owner_of(parent, items) if parent else None


async def _reopening(
    uow: UnitOfWorkProtocol, write: tuple[Change, ...]
) -> tuple[Change, ...]:
    """Every applied change of the agent's Reopen the write is part of, else none. Only
    Reopen moves a status from Decided or Final to open."""
    first = write[0]
    if first.actor_kind != "agent" or all(c.field != "status" for c in write):
        return ()
    call = await call_changes(uow, first.actor_kind, first.at, first.token_name)
    applied = tuple(c for c in call if c.state == "applied")
    reopens = any(
        c.field == "status" and c.old_value in SETTLED and c.new_value == "open"
        for c in applied
    )
    return applied if reopens else ()


async def _undo_reopening(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    reopening: tuple[Change, ...],
    items: Mapping[UUID, Item],
) -> bool:
    """Undo an agent's Reopen whole: the decision, its options, and their work get back
    the statuses they had. False, and nothing written, when the choice would not come
    back as it was (``_choice_moved``)."""
    if await _choice_moved(uow, ctx, reopening, items):
        return False
    recorder = ChangeRecorder.start(ctx)
    for c in reopening:
        item = await require_item_for_update(uow, c.record_id)
        await uow.items.save(patched(item, {"status": c.old_value}))
        recorder.record(
            ITEM, item.id, "status", c.new_value, c.old_value, reverses=c.id
        )
    await recorder.save(uow)
    for c in reopening:
        await uow.changes.save(evolve(c, state="undone"))
    await uow.commit()
    return True


async def _choice_moved(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    reopening: tuple[Change, ...],
    items: Mapping[UUID, Item],
) -> bool:
    """Whether the choice a Reopen opened would not come back as it was: something it
    opened has another status, someone chose since, or the outcome or what is under the
    decision changed (an item added, moved, given another type, or erased). A change
    taken back since counts for nothing."""
    opened = {c.record_id: items[c.record_id] for c in reopening}
    if any(opened[c.record_id].status != c.new_value for c in reopening):
        return True
    under = {d.id for i in opened for d in descendants(i, items.values())}
    since = [
        c
        for c in await uow.changes.list_for_records([*(opened.keys() | under)])
        if c.record_kind == ITEM and c.at > reopening[0].at
    ]
    if any(
        c.field == "status"
        and c.state == "applied"
        and (
            c.new_value in SETTLED
            if c.record_id in opened
            # Another decision under this one reopened since may have opened, too, work
            # and options this Reopen did.
            else c.old_value in SETTLED and c.new_value == "open"
        )
        for c in since
    ):
        return True
    # An item added since and dropped again stands in no choice's way.
    taken_back = {
        c.record_id
        for c in since
        if c.field == "ref" and items[c.record_id].status == "dropped"
    }
    newest: dict[tuple[UUID, str], Change] = {}
    oldest: dict[tuple[UUID, str], Change] = {}
    for c in since:  # newest first
        if (
            c.field in {"type", "parent_id", "outcome"}
            and c.record_id not in taken_back
        ):
            newest.setdefault((c.record_id, c.field), c)
            oldest[c.record_id, c.field] = c
    if any(c.new_value != oldest[key].old_value for key, c in newest.items()):
        return True
    options = [c for c in reopening if opened[c.record_id].type == "option"]
    if any(c.old_value == "decided" for c in options):
        return False
    # No chosen option is left: it was erased since, or the choice was only in words.
    return any(
        c.field == "deleted" and c.at > reopening[0].at
        for c in await uow.changes.list_by_actor_between(
            "agent", reopening[0].at, ctx.at
        )
    )


async def _undo_choice(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    write_at: Change,
    decision: Item,
    items: Mapping[UUID, Item],
) -> bool:
    """Undo a choice by reopening its decision, and mark every change the
    choice made (on the decision, its options, and their work) undone. False, and
    nothing written, when the decision's status changed since the choice."""
    key = (write_at.at, write_at.token_name)
    newest_status = next(
        (
            c
            for c in await uow.changes.list_for_records([decision.id])
            if c.field == "status"
            and c.state == "applied"
            # An undo brought an older change back: that one stands.
            and c.reverses_change_id is None
        ),
        None,
    )
    if newest_status is None or (newest_status.at, newest_status.token_name) != key:
        return False
    await reopen_decision(uow, ctx, decision.id)
    touched = [decision.id, *(d.id for d in descendants(decision.id, items.values()))]
    for c in await uow.changes.list_for_records(touched):
        if c.state == "applied" and (c.at, c.token_name) == key:
            await uow.changes.save(evolve(c, state="undone"))
    await uow.commit()
    return True


async def _chosen_in(
    uow: UnitOfWorkProtocol,
    write: tuple[Change, ...],
    item: Item,
    items: Mapping[UUID, Item],
) -> Item | None:
    """The decision whose choice the write is part of (on the decision or one of its
    options), else None. A choice undoes by reopening its decision. A person's move from
    Decided to Final is no choice of their own: the other person's stands under it."""
    parent = items.get(item.parent_id) if item.parent_id else None
    decision = item if item.type == "decision" else parent
    if decision is None or decision.type != "decision":
        return None
    first = write[0]
    chose = any(
        c.field == "status"
        and c.new_value in {"decided", "final"}
        and not (c.actor_kind == "person" and c.old_value == "decided")
        and c.state == "applied"
        and (c.at, c.token_name) == (first.at, first.token_name)
        for c in await uow.changes.list_for_records([decision.id])
    )
    return decision if chose else None


def _applied_on_items(changes: list[Change]) -> list[Change]:
    return [c for c in changes if c.state == "applied" and c.record_kind == ITEM]


async def undo_change(
    uow: UnitOfWorkProtocol, ctx: WriteContext, change_id: UUID
) -> bool:
    """Undo the write that made the change, as one change: False, and nothing written,
    when anything it set changed since. An agent's write: the item's owner undoes it,
    or its owner before the write (``reviews_write``); the capture's person may also
    undo a write that only filed their capture. A person's own write: they undo it,
    whoever owns the item. A party merge undoes whole, from any
    change it made, by either person (``undo_merge``), and so does an agent's Reopen, by
    the reviewer of any item it opened (``_undo_reopening``). A
    person's filing or dismissal of a capture (the change on the capture): as
    ``check_capture_actor`` allows."""
    if ctx.actor.kind != "person":
        raise ForbiddenError("A person undoes a change")
    # No party merges, or has its merge undone, from here on, and no item is placed.
    await lock_order(uow)
    change = await _change(uow, change_id)
    if change.record_kind == CAPTURE and change.actor_kind == "person":
        return await _undo_handling(uow, ctx, change)
    person = ctx.actor.person_id
    own = (change.actor_kind, change.person_id) == ("person", person)
    if not (own or change.actor_kind == "agent") or change.state != "applied":
        raise ValidationError(
            "Only an agent's applied change, or your own, can be undone"
        )
    merge = await merge_of(uow, change)
    if merge or change.record_kind in ON_ITEM | RECORDS:
        return await (
            undo_merge(uow, ctx, merge)
            if merge
            else _undo_other(uow, ctx, change, own=own)
        )
    if change.record_kind != ITEM:
        raise ValidationError("This change cannot be undone here")
    item = await require_item_for_update(uow, change.record_id)
    items = {i.id: i for i in await uow.items.list_all()}
    write = await _write_of(uow, item, change)
    if _sets_gone_field(write):
        raise ValidationError(_GONE_FIELD)
    undo = await _undo_of(uow, write, item)
    only_filed = undo.filed[1] if undo.filed and not undo.restore else None
    if not (own or reviews_write(person, write, item, items)) and (
        only_filed is None or only_filed.person_id != person
    ):
        raise ForbiddenError(
            "The item's owner undoes an agent's change on it"
            if only_filed is None
            else f"{CAPTURE_NOT_YOURS}, filed onto an item you do not own"
        )
    decision = await _chosen_in(uow, write, item, items)
    if decision is not None:
        return await _undo_choice(uow, ctx, write[0], decision, items)
    if reopening := await _reopening(uow, write):
        return await _undo_reopening(uow, ctx, reopening, items)
    if not await _reverse(uow, ctx, item, write, undo):
        return False
    await uow.commit()
    return True


async def _reverse(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    item: Item,
    write: tuple[Change, ...],
    undo: _Undo,
) -> bool:
    """Write the planned undo of a write to the item, a merge's through ``unmerge``, and
    mark the write's changes undone. False, and nothing written, when anything moved
    since; refuse an unmerge. The caller commits."""
    if _unmerges(write):
        raise ValidationError("An unmerge is not undone: merge again")
    recorder = ChangeRecorder.start(ctx)
    # The kept item's former-ID change stays applied: it undoes with the unmerge of
    # the item merged into it, which finds it by that state.
    undone = [c for c in write if c.field != "former_ids"]
    if any(c.field == "merged_into_id" for c in write):
        formers = await _merge_formers(uow, item, write)
        unmerged = (
            None if undo.moved else await unmerge(uow, recorder, item, write, formers)
        )
        if unmerged is None:
            return False
        rest = _Undo(
            {f: r for f, r in undo.restore.items() if f not in _MERGE_FIELDS},
            None,
            (),
        )
        await _apply_undo(uow, recorder, unmerged, rest)
        undone += [formers] if formers else []
    elif not await _apply_undo(uow, recorder, item, undo):
        return False
    await recorder.save(uow)
    for c in undone:
        await uow.changes.save(evolve(c, state="undone"))
    return True


def _unmerges(write: Iterable[Change]) -> bool:
    """Whether the write took its item out of a merge, which no undo reverses."""
    return any(c.field == "merged_into_id" and c.new_value is None for c in write)


# The fields a merge sets on the item it absorbs; ``unmerge`` undoes them.
_MERGE_FIELDS: Final = frozenset({"status", "merged_into_id"})


async def _merge_formers(
    uow: UnitOfWorkProtocol, absorbed: Item, merge: tuple[Change, ...]
) -> Change | None:
    """The survivor's change that took the absorbed item's former IDs in the merge."""
    into = next(c for c in merge if c.field == "merged_into_id")
    ref = format_ref(absorbed.ref)
    return next(
        (
            c
            for c in await uow.changes.list_for_records([UUID(into.new_value or "")])
            if c.field == "former_ids"
            and c.state == "applied"
            and (c.at, c.actor_kind, c.token_name)
            == (into.at, into.actor_kind, into.token_name)
            and (c.new_value or "").split("\n")[0] == ref
        ),
        None,
    )


async def _write_of(
    uow: UnitOfWorkProtocol, item: Item, change: Change
) -> tuple[Change, ...]:
    """The applied changes to the item that one write made with the change."""
    return next(
        w
        for w in by_write(
            _applied_on_items(await uow.changes.list_for_records([item.id]))
        )
        if (w[0].at, w[0].actor_kind, w[0].person_id, w[0].token_name)
        == (change.at, change.actor_kind, change.person_id, change.token_name)
    )


async def _undo_handling(
    uow: UnitOfWorkProtocol, ctx: WriteContext, change: Change
) -> bool:
    """Undo a person's filing or dismissal of a capture: the capture opens again, and
    an item the filing made drops. Refuse a change that no longer stands."""
    capture = await require_by_id(uow.captures.get_by_id, change.record_id, "Capture")
    recorder = ChangeRecorder.start(
        capture_context(ctx, capture, await uow.persons.get_by_id(capture.person_id))
    )
    if (
        capture.is_open
        or handling(await uow.changes.list_for_records([capture.id])) != change
    ):
        raise ValidationError("This capture was reopened since: nothing to undo")
    if capture.filed_item_id is None:
        recorder.record(
            CAPTURE,
            capture.id,
            "dismissed",
            capture.dismissed_reason,
            None,
            reverses=change.id,
        )
        await uow.captures.save(evolve(capture, dismissed_reason=None))
    else:
        item = await require_item_for_update(uow, capture.filed_item_id)
        write = await _write_of(uow, item, change)
        if not await _apply_undo(uow, recorder, item, await _undo_of(uow, write, item)):
            return False
    await recorder.save(uow)
    await uow.commit()
    return True


def handling(changes: Iterable[Change]) -> Change | None:
    """The change that filed or dismissed a capture, from the capture's changes newest
    first; None for a capture never filed or dismissed."""
    return next(
        (
            c
            for c in changes
            if c.record_kind == CAPTURE
            and c.field in {"filed_as", "dismissed"}
            and c.new_value is not None
        ),
        None,
    )


def in_field_order(write: Iterable[Change]) -> tuple[Change, ...]:
    """A write to an item, its fields in the order the item declares them; a field
    items no longer have comes last."""
    return tuple(
        sorted(
            write,
            key=lambda c: (
                _FIELD_ORDER.index(c.field)
                if c.field in _FIELD_ORDER
                else len(_FIELD_ORDER)
            ),
        )
    )


def reviews_agent_write(
    person_id: UUID, write: tuple[Change, ...], items: Mapping[UUID, Item]
) -> bool:
    """Whether the person reviews an agent's write: one to an item they review (an
    item's fields, its dates, blockers, and places), or to a party, place, or phase,
    which either person reviews. A write that made its item as Proposed is a proposal,
    not an agent change (``proposes``)."""
    kind, record_id = write[0].record_kind, write[0].record_id
    if kind == ITEM:
        return (
            record_id in items
            and not proposes(write)
            and any(c.field != "former_ids" for c in write)
            and reviews_write(person_id, write, items[record_id], items)
        )
    if kind in ON_ITEM:
        return record_id in items and reviews(person_id, items[record_id], items)
    return kind in RECORDS


def reviewed_writes(
    person_id: UUID, agents: Iterable[Change], items: Mapping[UUID, Item]
) -> list[tuple[Change, ...]]:
    """The applied agent writes this person reviews (``reviews_agent_write``), in
    the order of ``agents``, each one change (``by_write``), an item's fields in the
    item's order."""
    return [
        in_field_order(w) if w[0].record_kind == ITEM else w
        for w in by_write(c for c in agents if c.state == "applied")
        if reviews_agent_write(person_id, w, items)
    ]


async def agent_write(
    uow: UnitOfWorkProtocol,
    write: tuple[Change, ...],
    items: Mapping[UUID, Item],
    now: RecordsNow,
) -> AgentWrite:
    """An agent's write, with what it set that changed since (``moved``)."""
    first = write[0]
    if first.record_kind == ITEM and first.record_id in items:
        if _sets_gone_field(write) or _unmerges(write):
            return AgentWrite(write, made=False, moved=(), undoable=False)
        item = items[first.record_id]
        return AgentWrite(
            write, makes_record(write), (await _undo_of(uow, write, item)).moved
        )
    moved = tuple(starmap(Moved, await moved_since(uow, write, now)))
    made = adds_record(write)
    return AgentWrite(write, made, moved, undoable=not made)


async def agent_changes_for(
    uow: UnitOfWorkProtocol,
    person_id: UUID,
    agents: Sequence[Change],
    items: Mapping[UUID, Item],
) -> list[AgentWrite]:
    """The agent writes this person reviews (``reviewed_writes``), newest first, with
    what each set that changed since, from every agent change (newest first) and every
    item."""
    now = RecordsNow(uow, batch=True)
    return [
        await agent_write(uow, w, items, now)
        for w in reviewed_writes(person_id, agents, items)
    ]


async def _undo_other(
    uow: UnitOfWorkProtocol, ctx: WriteContext, change: Change, *, own: bool
) -> bool:
    """Undo a write to an item's dates, blockers, or places, or to a party, place, or
    phase (``undo_records``): the person's ``own``, or an agent's, for the item's
    reviewer, or either person."""
    write = next(
        w
        for w in by_write(
            c
            for c in await uow.changes.list_for_records([change.record_id])
            if c.state == "applied" and c.record_kind == change.record_kind
        )
        if (w[0].at, w[0].actor_kind, w[0].person_id, w[0].token_name)
        == (change.at, change.actor_kind, change.person_id, change.token_name)
    )
    if change.record_kind in ON_ITEM:
        item = await require_item_for_update(uow, change.record_id)
        items = {i.id: i for i in await uow.items.list_all()}
        if not (own or reviews(ctx.actor.person_id, item, items)):
            raise ForbiddenError("The item's owner undoes an agent's change on it")
    return await undo_write(uow, ctx, write)


_CHANGED_SINCE: Final = "Changed since this batch, so nothing was undone"


@define(frozen=True, slots=True)
class BatchUndo:
    """What ``undo_batch`` took back: each record's part of the batch, in the order the
    batch first changed it, and the phases the batch added, which stay."""

    parts: tuple[tuple[Change, ...], ...]
    left: tuple[UUID, ...]


async def undo_batch(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    change_id: UUID,
    items: Mapping[UUID, Item],
    phases: Mapping[UUID, Phase],
) -> BatchUndo:
    """Undo the whole agent call that made the change, all or nothing, with the undo a
    reviewer's Undo writes. The call's changes undo newest first, one run of
    consecutive changes to one record at a time, so each undo meets the state its
    changes left. A phase the call added stays: nothing is deleted. Refuse, and write
    nothing, when anything the call set changed since, or when any part of it is
    undone. ``items`` and ``phases`` are every item and phase, read under
    ``lock_order``, which the caller holds; the caller commits."""
    change = await _change(uow, change_id)
    made = await call_changes(uow, change.actor_kind, change.at, change.token_name)
    if change.actor_kind != "agent" or any(
        c.record_kind not in {ITEM, PHASE} for c in made
    ):
        raise ValidationError("This id names no batch")
    writes = by_write(reversed(made))
    added = tuple(w[0].record_id for w in writes if adds_record(w))
    parts = [w for w in writes if w[0].record_id not in added]

    def named(write: tuple[Change, ...]) -> str:
        record_id = write[0].record_id
        if write[0].record_kind == ITEM:
            return format_ref(items[record_id].ref)
        return f"phase {phases[record_id].name}"

    async def moved(
        write: tuple[Change, ...], held: Mapping[UUID, Item], now: RecordsNow
    ) -> list[str]:
        """What the write, newest first, set that holds another value now."""
        return [
            f"{named(write)} {m.field}: batch {m.agent_value or 'none'}, "
            f"now {m.current_value or 'none'}"
            for m in (await agent_write(uow, write, held, now)).moved
        ]

    undone = [w for w in parts if any(c.state != "applied" for c in w)]
    if undone:
        raise ValidationError(
            "This batch is undone already"
            if all(c.state != "applied" for w in parts for c in w)
            else "Part of this batch was undone on the review page: "
            + ", ".join(map(named, undone))
        )
    now = RecordsNow(uow, batch=True)
    since = [s for w in parts for s in await moved(w[::-1], items, now)]
    if since:
        raise ValidationError(f"{_CHANGED_SINCE}: {'; '.join(since)}")
    batch = one_commit(uow)
    runs = groupby((c for c in made if c.record_id not in added), lambda c: c.record_id)
    for _, changes in runs:
        run = tuple(changes)
        try:
            done = await _undo_run(batch, ctx, run)
        except DomainError as e:
            raise type(e)(f"{named(run)}: {e}") from e
        if not done:
            # A write since the check, or a merge ``unmerge`` refuses.
            now_items = {i.id: i for i in await uow.items.list_all()}
            since = await moved(run, now_items, RecordsNow(uow))
            merge = "'s merge (what it merged into, or its parent, merged since)"
            raise ValidationError(
                f"{_CHANGED_SINCE}: {'; '.join(since) or named(run) + merge}"
            )
    return BatchUndo(tuple(parts), added)


async def _undo_run(
    uow: UnitOfWorkProtocol, ctx: WriteContext, run: tuple[Change, ...]
) -> bool:
    """Undo a run of one record's changes, newest first: a phase's (``undo_write``), or
    an item's (``_reverse``)."""
    if run[0].record_kind == PHASE:
        return await undo_write(uow, ctx, run)
    item = await require_item_for_update(uow, run[0].record_id)
    return await _reverse(uow, ctx, item, run, await _undo_of(uow, run, item))


async def undo_counts(uow: UnitOfWorkProtocol) -> dict[str, int]:
    """Undone agent writes per token name."""
    writes = by_write(
        c for c in await uow.changes.list_by_state("undone") if c.actor_kind == "agent"
    )
    return dict(Counter(w[0].token_name or "?" for w in writes))
