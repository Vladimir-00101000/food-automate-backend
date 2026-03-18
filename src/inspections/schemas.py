from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from src.config import cfg


# ----------REQUESTS----------
class InspectionRequest(BaseModel):
    sector: int = Field(description="Сектор проверки")
    workshop_manager_id: int = Field(description="ID мастера")


class InspectionDeleteRequest(BaseModel):
    ids: List[UUID]


class DeviationRequest(BaseModel):
    type: str = Field(description="Тип отклонения")
    deviation_domain_id: UUID = Field(description="ID области отклонения")
    description: str = Field(description="Описание отклонения")
    photo_names: Optional[List[str]] = Field(
        description="Массив названий фотографий", default=None
    )

    @field_validator('type')
    def validate_type(cls, v: str) -> str:
        if v not in cfg.DeviationTypes:
            raise ValueError('Тип должен быть одним из: deviation, remark')
        return v


class DeviationDomainRequest(BaseModel):
    name: str
    description: Optional[str] = Field(description="Описание отклонения")


# ----------RESPONSE----------
class UserInspection(BaseModel):
    id: int
    fio: str
    role: str


class InspectionResponse(BaseModel):
    id: UUID
    user: UserInspection
    workshop_manager: UserInspection
    sector: int
    created_date: datetime


class InspectionsPaginateResponse(BaseModel):
    values: List[InspectionResponse]
    total: int
    page: int
    pages: int
    page_size: int


class DeviationDomainResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str] = Field(description="Описание отклонения")
    count: Optional[int] = Field(
        default=0,
        description="Количество"
    )


class DeviationResponse(BaseModel):
    id: UUID
    type: str
    deviation_domain: DeviationDomainResponse
    inspection: InspectionResponse
    description: str = Field(description="Описание отклонения")
    photo_presign_links: Optional[List[str]] = Field(default=None)


class DeviationsPaginateResponse(BaseModel):
    values: List[DeviationResponse]
    total: int
    page: int
    pages: int
    page_size: int


class DeviationsResponse(BaseModel):
    values: List[DeviationResponse]


class DeviationDomainPaginateResponse(BaseModel):
    values: List[DeviationDomainResponse]
    total: int
    page: int
    pages: int
    page_size: int


class DomainResponse(BaseModel):
    name: str
    deviation: int
    remark: int


class TotalSectorResponse(BaseModel):
    deviation: float
    remark: float
    number_of_checks: int


class SectorResponse(BaseModel):
    sector_name: str
    deviation_domains: list[DomainResponse]
    total: TotalSectorResponse


class InspectionStatisticResponse(BaseModel):
    values: list[SectorResponse]
