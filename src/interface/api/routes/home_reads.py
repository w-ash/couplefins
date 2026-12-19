"""``/api/v1/home`` reads: one read per Home page, every word and rule from the
server. A list is ``/home/{kind}``, a record ``/home/{kind}/{id}``; a path that names
no kind is not found, as any unknown path is."""

from typing import Annotated, override
from uuid import UUID

from fastapi import APIRouter, Query
from starlette.convertors import Convertor, register_url_convertor

from src.application.runner import execute_use_case
from src.application.use_cases.home.pages import (
    ListKind,
    home_counts,
    home_list,
    home_outline,
    home_pickers,
    needs_you,
)
from src.application.use_cases.home.record import (
    RECORD_KINDS,
    RecordKind,
    home_record,
)
from src.application.use_cases.home.table import LIST_KINDS
from src.interface.api.dependencies import CurrentUser
from src.interface.api.schemas.home_reads import (
    ListQuery,
    ListResponse,
    NeedsYouResponse,
    OutlineResponse,
    PageCountOut,
    PickersResponse,
    RecordResponse,
)

router = APIRouter(tags=["home"])


class _Words(Convertor[str]):
    """A path part that matches only the words of ``regex``."""

    @override
    def convert(self, value: str) -> str:
        return value

    @override
    def to_string(self, value: str) -> str:
        return value


class _ListKinds(_Words):
    regex = "|".join(LIST_KINDS)


class _RecordKinds(_Words):
    regex = "|".join(RECORD_KINDS)


register_url_convertor("list_kind", _ListKinds())
register_url_convertor("record_kind", _RecordKinds())


@router.get("/home/outline", response_model_exclude_defaults=True)
async def get_home_outline(user: CurrentUser) -> OutlineResponse:
    """The open projects by phase, then priority."""
    return OutlineResponse.model_validate(await execute_use_case(home_outline, user.id))


@router.get("/home/needs-you", response_model_exclude_defaults=True)
async def get_needs_you(
    user: CurrentUser, q: Annotated[str | None, Query(max_length=200)] = None
) -> NeedsYouResponse:
    """What needs the reader now, in four sections of one table."""
    return NeedsYouResponse.model_validate(
        await execute_use_case(needs_you, user.id, q)
    )


@router.get("/home/pickers")
async def get_home_pickers(user: CurrentUser) -> PickersResponse:
    """The choices the Home pickers offer."""
    return PickersResponse.model_validate(await execute_use_case(home_pickers, user.id))


@router.get("/home/counts")
async def get_home_counts(user: CurrentUser) -> list[PageCountOut]:
    """Each Home page's count for the menu, and whether it asks for attention."""
    counts = await execute_use_case(home_counts, user.id)
    return [PageCountOut.model_validate(c) for c in counts]


@router.get("/home/{kind:list_kind}", response_model_exclude_defaults=True)
async def get_home_list(
    kind: ListKind, query: Annotated[ListQuery, Query()], user: CurrentUser
) -> ListResponse:
    """One page of a Home list: viewed, searched, filtered, sorted, and grouped."""
    read = await execute_use_case(
        home_list, user.id, kind, query.params(), query.scope()
    )
    return ListResponse.model_validate(read)


@router.get("/home/{kind:record_kind}/{record_id}")
async def get_home_record(
    kind: RecordKind, record_id: UUID, user: CurrentUser
) -> RecordResponse:
    """One record for its panel or page."""
    return RecordResponse.of(
        await execute_use_case(home_record, user.id, kind, record_id)
    )
