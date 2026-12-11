from uuid import UUID

from attrs import asdict
from pydantic import BaseModel

from src.application.use_cases.accounts import ListedAccount
from src.domain.entities.account import AccountKind


class AccountResponse(BaseModel):
    id: UUID
    name: str
    kind: AccountKind
    # None on a joint account.
    owner_person_id: UUID | None
    # Holds only rows entered by hand: never marked joint or unmarked.
    hand_entered: bool

    @classmethod
    def from_listed(cls, listed: ListedAccount) -> AccountResponse:
        return cls.model_validate({
            **asdict(listed.account),
            "hand_entered": listed.hand_entered,
        })


class AccountsResponse(BaseModel):
    accounts: list[AccountResponse]


class MarkAccountJointRequest(BaseModel):
    """A source account label to mark joint, as the import file names it."""

    label: str
