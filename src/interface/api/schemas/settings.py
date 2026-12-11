from uuid import UUID

from pydantic import BaseModel, Field

from src.interface.api.schemas.types import Response


class CreateSettlementMerchantRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    merchant_pattern: str = Field(min_length=2, max_length=100)


class SettlementMerchantResponse(Response):
    id: UUID
    name: str
    merchant_pattern: str
