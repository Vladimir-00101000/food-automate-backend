from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from src.base_schemas import ProductSchema, WorkshopSchema
from src.utils import round_up_three_characters


# ----------REQUESTS----------
class BatchRequest(BaseModel):
    task_id: str = Field(description="ID задачи")
    count_sent: float = Field(description="Количество")


class BatchUpdateRequest(BaseModel):
    count_sent: Optional[float] = Field(
        description="Количество отправлено", default=0
    )
    count_received: Optional[float] = Field(
        description="Количество принято", default=0
    )
    count_rejected: Optional[float] = Field(
        description="Количество отклонено", default=0
    )
    comment: Optional[str] = Field(description="Комментарий", default='')


# ----------RESPONSE----------
class BatchResponse(BaseModel):
    id: int
    product: ProductSchema
    workshop_sender_id: int
    workshop_sender: Optional[WorkshopSchema]
    workshop_recipient: Optional[WorkshopSchema]
    sender_id: int
    recipient_id: Optional[int]
    count_sent: float
    count_received: Optional[float] = Field(default=None)
    count_rejected: Optional[float] = Field(default=None)
    status: str
    comment: Optional[str] = Field(default=None)
    plan_id: Optional[int] = Field(default=None)
    distribution: Optional[str] = Field(default=None)

    @field_validator('count_sent', 'count_received')
    def round_quantities(cls, v: float) -> float:
        if v:
            return round_up_three_characters(v)
        return v


class BatchesResponse(BaseModel):
    values: List[BatchResponse]
    total: int
    page: int
    pages: int
    page_size: int


class BatchUnitRequest(BaseModel):
    count: float = Field(description="Количество")
    container_id: int = Field(description="Контейнер")


class BatchUnitResponse(BaseModel):
    count: float = Field(description="Количество")
    container_id: int = Field(description="Контейнер")
    batch_id: int = Field(description="Партия")


class BatchUnitsResponse(BaseModel):
    values: List[BatchUnitResponse]
    total: int
    page: int
    pages: int
    page_size: int
