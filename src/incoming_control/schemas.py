from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from src.base_schemas import ProductSchema


# ----------REQUESTS----------
class PalletCheckRequest(BaseModel):
    type_id: int = Field(description="ID типа проверки")
    status: bool = Field(description="Статус проверки")
    mismatch_info: Optional[str] = Field(
        description="Информация о несоответствии", default=None
    )


class PalletCheckUpdateRequest(BaseModel):
    id: int = Field(description="ID проверки")
    status: bool = Field(description="Статус проверки")
    mismatch_info: Optional[str] = Field(
        description="Информация о несоответствии", default=None
    )


class IncomingControlRequest(BaseModel):
    product_id: int = Field(description="ID продукта")
    arrival_date: datetime = Field(description="Дата прибытия")
    pallet_number: str = Field(description="Номер поставки")
    vet_san_cert_number: str = Field(
        description="Номер ветеринарно-санитарного сертификата"
    )
    count: float = Field(description="Количество")
    temperature: float = Field(description="Температура")
    pallet_checks: Optional[list[PalletCheckRequest]] = Field(
        description="Массив проверок", default=None)

    @field_validator('count')
    def validate_count(cls, v: float) -> float:
        if v < 0:
            raise ValueError(
                'Количество должно быть положительным числом'
            )
        return v


class IncomingControlUpdateRequest(BaseModel):
    arrival_date: Optional[datetime] = Field(
        description="Дата прибытия", default=None
    )
    pallet_number: Optional[str] = Field(
        description="Номер паллета", default=None
    )
    vet_san_cert_number: Optional[str] = Field(
        description="Номер ветеринарно-санитарного сертификата", default=None
    )
    count: Optional[float] = Field(description="Количество", default=None)
    temperature: Optional[float] = Field(
        description="Температура", default=None
    )
    pallet_checks: Optional[list[PalletCheckUpdateRequest]] = Field(
        description="Массив проверок", default=None)

    @field_validator('count')
    def validate_count(cls, v: float) -> float:
        if v < 0:
            raise ValueError(
                'Количество должно быть положительным числом'
            )
        return v


class IncomingControlDeleteRequest(BaseModel):
    ids: List[int]


# ----------RESPONSE----------
class PalletCheckTypeResponse(BaseModel):
    id: int
    name: str


class PalletCheckTypesResponse(BaseModel):
    values: List[PalletCheckTypeResponse]
    total: int
    page: int
    pages: int
    page_size: int


class PalletCheckResponse(BaseModel):
    id: int
    type_id: int
    incoming_control_id: int
    status: bool
    mismatch_info: Optional[str] = None
    check_type: Optional[PalletCheckTypeResponse] = None


class IncomingControlResponse(BaseModel):
    id: int
    user_creator_id: Optional[int] = Field(default=None)
    product_id: int
    product: ProductSchema
    arrival_date: datetime
    pallet_number: str
    vet_san_cert_number: str
    count: float
    temperature: float
    created_date: datetime
    pallet_checks: Optional[List[PalletCheckResponse]] = Field(default=None)


class IncomingControlsResponse(BaseModel):
    values: List[IncomingControlResponse]
    total: int
    page: int
    pages: int
    page_size: int
