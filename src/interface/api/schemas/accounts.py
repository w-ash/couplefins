from uuid import UUID

from pydantic import BaseModel

from src.domain.entities.account import AccountKind
from src.interface.api.schemas.types import Response


class AccountResponse(Response):
    id: UUID
    name: str
    kind: AccountKind
    # None on a joint account.
    owner_person_id: UUID | None


class AccountsResponse(BaseModel):
    accounts: list[AccountResponse]


class MarkAccountJointRequest(BaseModel):
    """A source account label to mark joint, as the import file names it."""

    label: str
