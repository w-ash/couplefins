from uuid import UUID

from fastapi import APIRouter, Depends, Form, UploadFile
from pydantic import TypeAdapter, ValidationError as PydanticValidationError

from src.application.runner import execute_use_case
from src.application.use_cases import uploads
from src.application.use_cases.uploads import PreviewCsvCommand, UploadCsvCommand
from src.domain.entities.person import Person
from src.domain.exceptions import ValidationError
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import get_current_user
from src.interface.api.schemas.uploads import (
    PreviewUploadResponse,
    UploadHistoryResponse,
    UploadSummaryResponse,
)

router = APIRouter(
    prefix="/uploads",
    tags=["uploads"],
    dependencies=[Depends(get_current_user)],
)

_change_ids_adapter = TypeAdapter(list[str])


@router.get("/history")
async def upload_history() -> UploadHistoryResponse:
    result = await execute_use_case(uploads.get_upload_history)
    return UploadHistoryResponse.model_validate({"entries": result})


@router.post("/preview")
async def post_upload_preview(
    file: UploadFile,
    current_user: Person = Depends(get_current_user),
) -> PreviewUploadResponse:
    command = PreviewCsvCommand(data=await file.read(), person_id=current_user.id)
    result = await execute_use_case(uploads.preview_csv, command)
    return PreviewUploadResponse.from_result(result)


@router.post("/", status_code=201)
async def post_upload(
    file: UploadFile,
    current_user: Person = Depends(get_current_user),
    accepted_change_ids: str = Form(default="[]"),
) -> UploadSummaryResponse:
    try:
        raw_ids = _change_ids_adapter.validate_json(accepted_change_ids)
        change_ids = frozenset(UUID(id_str) for id_str in raw_ids)
    except (PydanticValidationError, ValueError) as exc:
        raise ValidationError("Invalid accepted_change_ids") from exc

    command = UploadCsvCommand(
        data=await file.read(),
        person_id=current_user.id,
        filename=file.filename or "upload.csv",
        accepted_change_ids=change_ids,
    )

    def on_progress(current: int, total: int, detail: str) -> None:
        event_bus.broadcast_progress("upload", current, total, detail)

    result = await execute_use_case(uploads.upload_csv, command, on_progress)
    event_bus.broadcast("uploads")
    return UploadSummaryResponse.from_result(result)
