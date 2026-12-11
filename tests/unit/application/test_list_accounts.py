from src.application.use_cases.accounts import list_accounts
from src.domain.entities.upload import manual_upload_id
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_account,
    make_joint_account,
    make_upload,
)
from tests.fixtures.mocks import make_mock_uow


async def test_lists_every_account_by_label() -> None:
    """US-ACCOUNT-1: each label seen in uploads, and whether it is joint."""
    uow = make_mock_uow()
    bob_visa = make_account(name="Visa", owner_person_id=BOB.id)
    alice_chase = make_account(name="Chase", owner_person_id=ALICE.id)
    joint = make_joint_account("Joint Checking")
    uow.accounts.get_all.return_value = [bob_visa, joint, alice_chase]

    result = await list_accounts(uow)

    assert [(x.account, x.hand_entered) for x in result] == [
        (alice_chase, False),
        (joint, False),
        (bob_visa, False),
    ]


async def test_marks_a_hand_entered_account() -> None:
    uow = make_mock_uow()
    escrow = make_joint_account("Escrow")
    uow.accounts.get_all.return_value = [escrow]
    uow.uploads.get_by_ids.return_value = [
        make_upload(id=manual_upload_id(escrow.id), importer="manual")
    ]

    [listed] = await list_accounts(uow)

    assert (listed.account, listed.hand_entered) == (escrow, True)


async def test_lists_nothing_before_any_upload() -> None:
    result = await list_accounts(make_mock_uow())

    assert result == []
