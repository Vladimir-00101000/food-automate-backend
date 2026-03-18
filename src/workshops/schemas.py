import re
from datetime import time
from typing import List, Optional, Union

from fastapi import HTTPException, status

from pydantic import BaseModel, Field, field_validator

from src.base_schemas import WorkshopSchema
from src.config import Config as cfg
from src.products.schemas import DbProductResponse
from src.users.schemas import DbUserResponse

password_pattern = re.compile(r'^.{1,}$')


# ----------REQUESTS----------
class WorkshopRequest(BaseModel):
    name: str = Field(description="Название цеха")
    parent_id: Union[int, None] = Field(
        description="id родительского цеха", default=None
    )
    workshop_type: str = Field(description="Тип цеха")
    is_splitting: Optional[bool] = Field(
        description="Флаг разбиения цеха на линии", default=False)
    start_time: Optional[time] = Field(
        description="Время начала работы", default=time(7))
    is_queue: Optional[bool] = Field(
        description="Флаг приоритезации в цехе", default=False)

    @field_validator('workshop_type')
    def validate_workshop_type(cls, v: str) -> str:
        if v not in cfg.WorkshopType:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail='Недопустимый тип цеха')
        return v


class WorkshopUpdate(WorkshopRequest):
    name: Union[str, None] = Field(description="Название цеха", default=None)
    parent_id: Union[int, None] = Field(
        description="id родительского цеха", default=None
    )
    workshop_type: Union[str, None] = Field(
        description="Тип цеха", default=None
    )
    is_splitting: Union[bool, None] = Field(
        description="Флаг разбиения цеха на линии", default=None
    )
    start_time: Union[time, None] = Field(
        description="Время начала работы", default=time(7))
    is_queue: Union[bool, None] = Field(
        description="Флаг приоритезации в цехе", default=None
    )


# ----------RESPONSE----------
class WorkshopResponse(WorkshopSchema):
    pass


class WorkshopsResponse(BaseModel):
    values: List[WorkshopResponse]
    total: int
    page: int
    pages: int
    page_size: int


class FullWorkshopResponse(WorkshopResponse):
    managers: List[DbUserResponse] | None = None
    products: List[DbProductResponse] | None = None
    structure: List[WorkshopResponse] | None = None
