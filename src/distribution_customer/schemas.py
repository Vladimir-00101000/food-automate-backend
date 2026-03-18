from typing import List
from uuid import UUID

from pydantic import BaseModel, Field


# ----------REQUESTS----------
class DistributionCustomerRequest(BaseModel):
    name: str = Field(description="Название распределения заказчика")


class DistributionCustomerUpdateRequest(BaseModel):
    name: str = Field(description="Название распределения заказчика")


# ----------RESPONSE----------
class DistributionCustomerResponse(BaseModel):
    id: UUID
    customer_id: UUID
    name: str


class DistributionsCustomerResponse(BaseModel):
    values: List[DistributionCustomerResponse]
    total: int
    page: int
    pages: int
    page_size: int
