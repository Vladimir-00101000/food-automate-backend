from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from src.base_schemas import ProductSchema
from src.config import Config as cfg
from src.techcards.schemas import TechcardResponse


# ----------REQUESTS----------

class DistributionInfo(BaseModel):
    name: str = Field(description="Наименование РЦ")
    shipment_date: datetime = Field(description="Дата отгрузки")
    count: int = Field(description="Количество брокеража")


class OrderRequest(BaseModel):
    plan_id: int = Field(description="Id плана")
    techcard_id: Optional[int] = Field(description="Id техкарты", default=None)
    product_id: Optional[int] = Field(description="Id продукта", default=None)
    count: float = Field(description="Количество техкарт")
    customer: str = Field(description="Заказчик")
    distributions: Optional[list[DistributionInfo]] = Field(
        description="Массив распределительных центров", default=None)

    @field_validator('customer')
    def validate_customer(cls, v: str) -> str:
        if v not in cfg.Providers:
            raise ValueError('Недопустимый заказчик')
        return v

    @field_validator('count')
    def validate_count(cls, v: int) -> int:
        if v < 1:
            raise ValueError('Недопустимое количество')
        return v


class OrderUpdateRequest(BaseModel):
    count: Optional[float] = Field(
        description="Количество техкарт", default=None
    )


class DistributionOrderUpdateRequest(BaseModel):
    count: Optional[int] = Field(description="Количество брокеража")

    @field_validator('count')
    def validate_count(cls, v: int) -> int:
        if v < 0:
            raise ValueError('Недопустимое количество')
        return v


# ----------RESPONSE----------
class DistributionResponseInfo(DistributionInfo):
    id: int


class OrderResponse(BaseModel):
    id: Optional[int] = Field(default=None)
    plan_id: int
    techcard_id: Optional[int] = Field(default=None)
    product_id: Optional[int] = Field(default=None)
    count: float
    customer: str
    status: str
    created_date: Optional[datetime] = Field(default=None)
    modified_date: Optional[datetime] = Field(default=None)
    shipment_date: Optional[datetime] = Field(default=None)
    creator_id: Optional[int] = Field(default=None)
    modifier_id: Optional[int] = Field(default=None)
    distributions: Optional[list[DistributionResponseInfo]] = Field(
        default=None)


class OrderTechcardResponse(OrderResponse):
    techcard: Optional[TechcardResponse]
    product: Optional[ProductSchema]
    distributions: list[DistributionResponseInfo]


class CombineOrderResponse(OrderResponse):
    distributions: list[DistributionResponseInfo]


class CombineOrdersResponse(BaseModel):
    values: List[CombineOrderResponse]


class OrdersResponse(BaseModel):
    values: List[OrderTechcardResponse]
    total: int
    page: int
    pages: int
    page_size: int


class OrderInfoFromFile(BaseModel):
    value: Optional[int | float | str]
    error: bool
    message: Optional[str]


class OrderFromFile(BaseModel):
    name: OrderInfoFromFile
    count: OrderInfoFromFile
    measure: OrderInfoFromFile
    excel_line: int
    order: OrderTechcardResponse | None = None
    reason: str
    matched: Optional[bool]


class OrdersFromFileResponse(BaseModel):
    values: List[OrderFromFile]


class DistributionOrderResponse(BaseModel):
    id: int
    order_id: int
    name: str
    count: int
    created_date: datetime
    shipment_date: datetime


class DistributionOrdersResponse(BaseModel):
    values: List[DistributionOrderResponse]
    total: int
    page: int
    pages: int
    page_size: int
