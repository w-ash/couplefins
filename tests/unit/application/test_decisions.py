"""Who settles a decision: ``decided_by`` as a rule, and a decider not recorded."""

import pytest

from src.application.use_cases.work.decisions import landing_status
from src.application.use_cases.work.items import update_item
from src.domain.entities.work import NOT_RECORDED, ItemStatus, WorkItem
from src.domain.exceptions import ValidationError
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_person_context,
    make_work_item,
)
from tests.fixtures.mocks import make_mock_uow


def _decision(decided_by: str | None, status: ItemStatus = "open") -> WorkItem:
    return make_work_item(
        type="decision",
        pick="one",
        status=status,
        owner_person_id=ALICE.id,
        decided_by=decided_by,
    )


@pytest.mark.parametrize(
    ("decided_by", "lands"),
    [
        (None, "final"),
        (NOT_RECORDED, "final"),
        ("both", "decided"),
        (str(ALICE.id), "final"),
        (str(BOB.id), "decided"),
    ],
)
def test_landing_status_when_alice_chooses(decided_by: str | None, lands: str) -> None:
    assert landing_status(_decision(decided_by), ALICE.id) == lands


async def test_a_person_cannot_record_a_decider_as_not_recorded() -> None:
    decision = _decision(None, status="decided")
    uow = make_mock_uow()
    uow.work_items.get_for_update.return_value = decision
    with pytest.raises(ValidationError, match="Only the import"):
        await update_item(
            uow, make_person_context(), decision.id, {"decided_by": NOT_RECORDED}
        )
    uow.work_items.save.assert_not_awaited()
    uow.commit.assert_not_awaited()
