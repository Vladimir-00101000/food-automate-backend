from datetime import datetime
from uuid import UUID

from pydantic import (BaseModel, Field)

from src.base_schemas import (BaseProductSchema, BaseWorkshopSchema,
                              InventorySchema, WorkshopSchema)


# ----------REQUESTS----------
class InventoryRequest(BaseModel):
    date: datetime = Field(description="Дата инвентаризации")


class ProductInventory(BaseModel):
    product_id: int
    count: float


class InventoryUpdateRequest(BaseModel):
    workshop_id: int = Field(description="ID цеха")
    products: list[ProductInventory] = Field(description="Массив продуктов")


# ----------RESPONSE----------
class InventoryStatusResponse(BaseModel):
    id: UUID
    workshop: WorkshopSchema
    status: str


class InventoryResponse(BaseModel):
    id: UUID
    date: datetime
    inventory_statuses: list[InventoryStatusResponse]


class InventoriesResponse(BaseModel):
    values: list[InventorySchema]
    total: int
    page: int
    pages: int
    page_size: int


class InventoryHistory(BaseModel):
    inventory_id: str
    workshop: BaseWorkshopSchema
    product: BaseProductSchema
    count: float


class InventoryHistoryResponse(BaseModel):
    values: list[InventoryHistory]
