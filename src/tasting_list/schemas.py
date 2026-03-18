from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


# ----------REQUESTS----------
class TastingListRequest(BaseModel):
    techcard_id: int = Field(description="Техкарта")
    appearance: int = Field(description="Внешний вид")
    flavour: int = Field(description="Аромат")
    consinstution: int = Field(description="Консинстеция")
    organoleptics: int = Field(description="Органолептика")
    mismatch_info: Optional[str] = Field(description="Несоответствия")
    weight: Optional[float] = Field(description="Вес", default=None)
    photo_names: Optional[List[str]] = Field(
        description="Массив названий фотографий", default=None
    )


class TastingListUpdateRequest(BaseModel):
    appearance: int = Field(description="Внешний вид")
    flavour: int = Field(description="Аромат")
    consinstution: int = Field(description="Консинстеция")
    organoleptics: int = Field(description="Органолептика")
    mismatch_info: Optional[str] = Field(description="Несоответствия")
    weight: Optional[float] = Field(description="Вес", default=None)


class TastingListDeleteRequest(BaseModel):
    ids: List[UUID]


# ----------RESPONSE----------
class UserTastingList(BaseModel):
    id: int
    fio: str
    role: str


class TechcardTastingList(BaseModel):
    id: int
    name: str
    normal_weight: Optional[int] = Field(default=None)


class TastingListResponse(BaseModel):
    id: str
    techcard: TechcardTastingList
    user: UserTastingList
    created_date: datetime
    appearance: int
    flavour: int
    consinstution: int
    organoleptics: int
    mismatch_info: Optional[str]
    weight: Optional[float] = Field(default=None)
    photo_presign_links: Optional[List[str]] = Field(default=None)


class TastingListsResponse(BaseModel):
    values: List[TastingListResponse]
    total: int
    page: int
    pages: int
    page_size: int
