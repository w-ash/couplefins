from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import Response

from src.application.runner import execute_use_case
from src.application.use_cases import adjustments, persons
from src.application.use_cases.adjustments import ExportAdjustmentsCommand
from src.application.use_cases.persons import SetupCoupleCommand
from src.domain.exceptions import ForbiddenError
from src.infrastructure.auth.password import hash_password_async
from src.interface.api.dependencies import CurrentUser
from src.interface.api.schemas.persons import (
    AdjustmentPreviewResponse,
    PersonResponse,
    SetupCoupleRequest,
    UpdatePersonRequest,
)
from src.interface.api.schemas.types import Month, Year

router = APIRouter(prefix="/persons", tags=["persons"])


@router.get("/")
async def get_persons(
    _current_user: CurrentUser,
) -> list[PersonResponse]:
    result = await execute_use_case(persons.list_persons)
    return [PersonResponse.from_domain(p) for p in result]


@router.post("/setup", status_code=201)
async def setup_couple(body: SetupCoupleRequest) -> list[PersonResponse]:
    command = SetupCoupleCommand(
        name1=body.name1,
        name2=body.name2,
        password1=body.password1,
        password2=body.password2,
    )
    result = await execute_use_case(
        persons.setup_couple, command, hash_password=hash_password_async
    )
    return [PersonResponse.from_domain(p) for p in result]


@router.patch("/{person_id}")
async def update_person(
    person_id: UUID,
    body: UpdatePersonRequest,
    current_user: CurrentUser,
) -> PersonResponse:
    if person_id != current_user.id:
        raise ForbiddenError("You can only update your own profile")
    person = await execute_use_case(
        persons.update_person,
        person_id,
        adjustment_account=body.adjustment_account,
        theme_preference=body.theme_preference,
        chat_voice=body.chat_voice,
    )
    return PersonResponse.from_domain(person)


@router.get("/{person_id}/adjustments/{year}/{month}")
async def preview_adjustments(
    person_id: UUID,
    year: Year,
    month: Month,
    _current_user: CurrentUser,
) -> AdjustmentPreviewResponse:
    command = ExportAdjustmentsCommand(person_id=person_id, year=year, month=month)
    result = await execute_use_case(adjustments.preview_adjustments, command)
    return AdjustmentPreviewResponse.from_result(result)


@router.get("/{person_id}/export/{year}/{month}")
async def export_adjustments(
    person_id: UUID,
    year: Year,
    month: Month,
    _current_user: CurrentUser,
) -> Response:
    command = ExportAdjustmentsCommand(person_id=person_id, year=year, month=month)
    result = await execute_use_case(adjustments.export_adjustments, command)
    return Response(
        content=result.csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{result.filename}"'},
    )
