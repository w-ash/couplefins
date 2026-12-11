from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, UploadFile
from pydantic import Json

from src.application.runner import execute_use_case
from src.application.use_cases import uploads
from src.application.use_cases.uploads import PreviewCsvCommand, UploadCsvCommand
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import CurrentUser, get_current_user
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


@router.get("/history")
async def upload_history() -> UploadHistoryResponse:
    result = await execute_use_case(uploads.get_upload_history)
    return UploadHistoryResponse.model_validate({"entries": result})


@router.post("/preview")
async def post_upload_preview(
    file: UploadFile,
    current_user: CurrentUser,
) -> PreviewUploadResponse:
    command = PreviewCsvCommand(data=await file.read(), person_id=current_user.id)
    result = await execute_use_case(uploads.preview_csv, command)
    return PreviewUploadResponse.model_validate(result)


@router.post("/", status_code=201)
async def post_upload(
    file: UploadFile,
    current_user: CurrentUser,
    accepted_change_ids: Annotated[
        Json[frozenset[UUID]], Form(default_factory=frozenset)
    ],
) -> UploadSummaryResponse:
    command = UploadCsvCommand(
        data=await file.read(),
        person_id=current_user.id,
        filename=file.filename or "upload.csv",
        accepted_change_ids=accepted_change_ids,
    )

    def on_progress(current: int, total: int, detail: str) -> None:
        event_bus.broadcast_progress("upload", current, total, detail)

    result = await execute_use_case(uploads.upload_csv, command, on_progress)
    event_bus.broadcast("uploads")
    return UploadSummaryResponse.model_validate(result)
