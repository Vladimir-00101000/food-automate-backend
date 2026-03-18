from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class InvoiceRequest(BaseModel):
    date: datetime = Field(description="Дата накладной")
    photos: List[str] = Field(description="Список названий фотографий")
    workshop_recipient_id: int = Field(
        description="ID мастерской, к которой относится накладная")

    @field_validator("date", mode="before")
    def strip_time(cls, v): # noqa
        dt = v if isinstance(v, datetime) else datetime.fromisoformat(v)
        return dt.replace(hour=0, minute=0, second=0, microsecond=0)


class InvoiceResponse(BaseModel):
    id: UUID
    date: datetime = Field(
        description="Дата накладной"
    )
    user_id: int = Field(
        default=None,
        description="ID пользователя, создавшего накладную"
    )
    workshop_recipient_id: int = Field(
        description="ID мастерской, к которой относится накладная"
    )
    photos: Optional[List[str]] = Field(
        default=None,
        description="Список названий фотографий"
    )


class InvoicesPaginateResponse(BaseModel):
    values: List[InvoiceResponse]
    total: int
    page: int
    pages: int
    page_size: int
