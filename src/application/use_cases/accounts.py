"""The couple's accounts: each partner's personal accounts, and the joint
accounts whose rows both partners import."""

from collections.abc import Sequence
from uuid import UUID

from attrs import define, evolve

from src.application.use_cases._shared.transactions import (
    delete_transactions_with_links,
    load_rows_to_move,
    manual_accounts,
)
from src.domain.constants import SplitDefaults
from src.domain.dedup import TransactionNaturalKey, natural_key
from src.domain.entities.account import Account, joint_account_id, personal_account_id
from src.domain.entities.transaction import Transaction
from src.domain.entities.upload import Upload
from src.domain.exceptions import NotFoundError, ValidationError
from src.domain.joint import as_joint_row
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class MarkAccountJointResult:
    account: Account
    moved_count: int
    dropped_count: int


def _collapse_twins(
    rows: Sequence[Transaction], uploads: dict[UUID, Upload]
) -> tuple[list[Transaction], list[Transaction]]:
    """Split rows into (kept, dropped). Rows that share a natural key are
    one bank row imported by both partners; the older upload's row is kept."""
    oldest_first = sorted(
        rows, key=lambda tx: (uploads[tx.upload_id].uploaded_at, str(tx.id))
    )
    kept: dict[TransactionNaturalKey, Transaction] = {}
    dropped: list[Transaction] = []
    for tx in oldest_first:
        key = natural_key(tx)
        if key in kept:
            dropped.append(tx)
        else:
            kept[key] = tx
    return list(kept.values()), dropped


async def _assert_no_settlement_legs(
    uow: UnitOfWorkProtocol, rows: Sequence[Transaction], label: str
) -> None:
    links = await uow.settlement_transaction_links.get_by_transaction_ids([
        tx.id for tx in rows
    ])
    if links:
        raise ValidationError(
            f"{len(links)} row(s) under {label} are linked to a settlement; "
            "unlink them first. A joint-account row cannot be a settlement leg."
        )


def _in_personal_account(tx: Transaction, uploader: UUID) -> Transaction:
    """The row as its uploader's: paid by them, household, unsplit unless
    its owner shares carry a split back to the uploader's percentage."""
    return evolve(
        tx,
        account_id=personal_account_id(uploader, tx.account),
        payer_person_id=uploader,
        payer_percentage=(
            tx.owner_shares[uploader]
            if tx.owner_shares is not None
            else SplitDefaults.MAX_PAYER_PERCENTAGE
        ),
        household=True,
        owner_shares=None,
        depositor_person_id=None,
    )


async def list_accounts(uow: UnitOfWorkProtocol) -> list[Account]:
    """Every account, by label: each partner's personal account and the
    joint accounts."""
    return sorted(await uow.accounts.get_all(), key=lambda a: (a.name, a.kind))


async def mark_account_joint(
    uow: UnitOfWorkProtocol, label: str
) -> MarkAccountJointResult:
    """Make a label's account joint and move both partners' rows into it.

    Each row becomes the joint account's (`as_joint_row`), carrying a
    hand-set split into its owner shares. Raise NotFoundError when no
    account has the label, and ValidationError when the label names a
    hand-entered account: imported rows never join it.
    """
    named = [a for a in await uow.accounts.get_all() if a.name == label]
    if not named:
        raise NotFoundError(f"No account named {label!r}")
    if await manual_accounts(uow, named):
        raise ValidationError(
            f"{label!r} is a hand-entered account; imported rows cannot join it"
        )
    joint = Account(
        id=joint_account_id(label), name=label, kind="joint", owner_person_id=None
    )
    persons = await uow.persons.get_all()
    personal_ids = [personal_account_id(p.id, label) for p in persons]
    rows, uploads = await load_rows_to_move(uow, personal_ids)
    await _assert_no_settlement_legs(uow, rows, label)

    moved = [
        as_joint_row(tx, account_id=joint.id, persons=persons, carry_split=True)
        for tx in rows
    ]
    kept, dropped = _collapse_twins(moved, uploads)
    await delete_transactions_with_links(uow, dropped)
    await uow.accounts.add_missing([joint])
    await uow.transactions.rekey_batch(kept)
    await uow.accounts.delete_by_ids(personal_ids)
    await uow.commit()
    return MarkAccountJointResult(
        account=joint, moved_count=len(kept), dropped_count=len(dropped)
    )


async def unmark_account_joint(uow: UnitOfWorkProtocol, label: str) -> int:
    """Return a joint account's rows to the partners who imported them.
    Return the number of rows moved.

    Raise NotFoundError when no joint account has the label, and
    ValidationError when it is a hand-entered account: its rows were
    imported by no one.
    """
    joint_id = joint_account_id(label)
    joint = await uow.accounts.get_by_ids([joint_id])
    if not joint:
        raise NotFoundError(f"No joint account named {label!r}")
    if await manual_accounts(uow, joint):
        raise ValidationError("A hand-entered account cannot be unmarked")
    rows, uploads = await load_rows_to_move(uow, [joint_id])
    uploaders = {upload.person_id for upload in uploads.values()}
    await uow.accounts.add_missing([
        Account(
            id=personal_account_id(pid, label),
            name=label,
            kind="personal",
            owner_person_id=pid,
        )
        for pid in sorted(uploaders, key=str)
    ])
    await uow.transactions.rekey_batch([
        _in_personal_account(tx, uploads[tx.upload_id].person_id) for tx in rows
    ])
    await uow.accounts.delete_by_ids([joint_id])
    await uow.commit()
    return len(rows)
