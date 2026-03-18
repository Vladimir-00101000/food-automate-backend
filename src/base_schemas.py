from datetime import datetime, time
from typing import List, Optional, Union
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class Labour(BaseModel):
    workshop_id: int = Field(description="Цех выполнения")
    labour: float = Field(description="Время выполнения")


class StatusSchema(BaseModel):
    status_code: int


class BaseWorkshopSchema(BaseModel):
    id: int
    name: str
    parent_id: int | None
    workshop_type: str
    is_splitting: bool = Field(default=False)
    is_queue: bool = Field(default=False)
    start_time: time = Field(default=time(7))


class WorkshopSchema(BaseWorkshopSchema):
    parent_workshop: Optional[BaseWorkshopSchema] = Field(default=None)


class BaseProductSchema(BaseModel):
    id: int
    name: str
    code: Union[str, None]
    workshop_id: int
    measure: str
    price: Union[float, None]
    is_billet: bool
    workshop_storage_id: Optional[int]


class ProductSchema(BaseProductSchema):
    workshop: WorkshopSchema
    workshop_storage: Optional[WorkshopSchema]
    labour_hour: Optional[float] = Field(default=0)
    labour_hours: Optional[List[Labour]] = Field(
        description="Список времен выполнения по цехам", default=None)
    importance: Optional[int] = Field(default=None)
    importance_line: Optional[WorkshopSchema] = Field(default=None)
    kg: Optional[float] = Field(default=None)
    psc: Optional[float] = Field(default=None)
    ctn: Optional[float] = Field(default=None)
    pcg: Optional[float] = Field(default=None)
    l: Optional[float] = Field(default=None)
    m: Optional[float] = Field(default=None)

    @field_validator('price')
    def round_quantities(cls, v: Union[float, None]) -> Union[float, None]:
        if v is not None:
            return round(v, 2)
        return v


class TechcardSchema(BaseModel):
    id: int
    name: str
    created_date: datetime
    modified_date: datetime
    user_creator_id: Optional[int] = Field(default=None)
    user_modifier_id: Optional[int] = Field(default=None)
    status: str
    additional_count: Optional[int]
    normal_weight: Optional[float]
    customer: Optional[str] = Field(default=None)
    code: Optional[str] = Field(default=None)


class ProductTechcardSchema(BaseModel):
    id: int
    parent_id: int | None
    count: float
    techcard: TechcardSchema


class InventorySchema(BaseModel):
    id: UUID
    date: datetime
