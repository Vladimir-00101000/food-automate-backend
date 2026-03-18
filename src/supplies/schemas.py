from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from src.base_schemas import ProductSchema
from src.base_schemas import WorkshopSchema
from src.config import Config as cfg
from src.utils import round_up_three_characters


# ----------REQUESTS----------
class SupplyRequest(BaseModel):
    product_id: int = Field(description="Продукт")
    workshop_id: int = Field(description="Цех")
    count_stock: float = Field(description="Количество на складе")
    price: Optional[float] = Field(description="Стоимость", default=None)
    distribution: Optional[str] = Field(description="Распределительный центр",
                                        default=None)
    shipment_date: Optional[datetime] = Field(description="Дата отгрузки",
                                              default=None)

    @field_validator('distribution')
    def validate_distribution(cls, v: str) -> str:
        flag = False
        for distribution in cfg.DistributionCenters:
            if v in distribution:
                flag = True
        if not flag:
            raise ValueError('Недопустимый заказчик')
        return v


class SupplyUpdateRequest(BaseModel):
    add_count_stock: Optional[float] = Field(
        description="Добавить продукт", default=0
    )
    subtract_count_stock: Optional[float] = Field(
        description="Удалить продукт со склада", default=0
    )
    price: Optional[float] = Field(description="Стоимость", default=None)
    count: Optional[float] = Field(description="Количество", default=None)


class SupplyUpdateMaterialRequest(BaseModel):
    product_id: int = Field(description="Id продукта")
    workshop_id: int = Field(description="Id цеха")
    price: float = Field(description="Общая стоимость")
    count: float = Field(description="Количество")
    vat: int = Field(description="НДС")

    @field_validator('vat')
    def validate_vat(cls, v: int) -> int:
        if v not in [0, 10, 20]:
            raise ValueError('Недопустимое значение НДС')
        return v


class SupplyUpdateShipmentRequest(BaseModel):
    product_id: int = Field(description="Id продукта")
    workshop_id: int = Field(description="Id цеха")
    count: int = Field(description="Количество")


class SupplyUpdateShipmentByIdRequest(BaseModel):
    count: int = Field(description="Количество")


# ----------RESPONSE----------
class SupplyResponse(BaseModel):
    id: int
    product: ProductSchema
    workshop_id: int
    workshop: WorkshopSchema
    count_stock: float
    count_expected: float = Field(default=0)
    count_shipped: float = Field(default=0)
    distribution: Optional[str] = Field(default=None)
    shipment_date: Optional[datetime] = Field(default=None)

    @field_validator('count_stock', 'count_expected', 'count_shipped')
    def round_quantities(cls, v: float) -> float:
        return round_up_three_characters(v)


class SuppliesResponse(BaseModel):
    values: List[SupplyResponse]
    total: int
    page: int
    pages: int
    page_size: int
