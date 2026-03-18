from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from src.base_schemas import ProductSchema, WorkshopSchema
from src.supplies.schemas import SupplyResponse
from src.users.schemas import UserResponse
from src.utils import round_up_three_characters


# ----------RESPONSE----------
class BatchDeviationResponse(BaseModel):
    id: int
    plan_code: Optional[str] = Field(default=None)
    product: ProductSchema
    workshop_sender: WorkshopSchema
    workshop_recipient: WorkshopSchema
    sender_id: int
    recipient_id: Optional[int]
    count_sent: float
    count_received: Optional[float] = Field(default=None)
    status: str
    comment: Optional[str] = Field(default=None)

    @field_validator('count_sent', 'count_received')
    def round_quantities(cls, v: float) -> float:
        if v:
            return round_up_three_characters(v)
        return v


class SupplyDeviationResponse(BaseModel):
    id: int
    supply: SupplyResponse
    workshop_manager: UserResponse
    created_date: datetime
    count_before: float
    count_after: float

    @field_validator('count_before', 'count_after')
    def round_quantities(cls, v: float) -> float:
        if v:
            return round_up_three_characters(v)
        return v


class JournalResponse(BaseModel):
    batch_deviations: List[BatchDeviationResponse]
    supply_deviations: List[SupplyDeviationResponse]
