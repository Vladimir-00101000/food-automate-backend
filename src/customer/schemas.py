from typing import List
from uuid import UUID

from pydantic import BaseModel, Field


# ----------REQUESTS----------
class CustomerRequest(BaseModel):
    name: str = Field(description="Название заказчика")


class UpdateCustomerRequest(BaseModel):
    name: str = Field(description="Название заказчика")


# ----------RESPONSE----------
class CustomerResponse(BaseModel):
    id: UUID
    name: str


class CustomersResponse(BaseModel):
    values: List[CustomerResponse]
    total: int
    page: int
    pages: int
    page_size: int
