from datetime import datetime
from typing import List, Optional

from fastapi import HTTPException, status

from pydantic import BaseModel, Field, field_validator

from src.base_schemas import ProductSchema, WorkshopSchema
from src.config import Config as cfg
from src.plans.schemas import PlanResponse


# ----------REQUESTS----------
class TaskRequest(BaseModel):
    workshop_recipient_id: int = Field(description="Id цеха получателя")
    product_id: int = Field(description="Id продукта, который надо дозаказать")
    plan_id: int = Field(description="Id плана")
    count_total: float = Field(description="Количество")
    workshop_cooking_id: Optional[int] = Field(
        description="Id цеха приготовления", default=None)
    start_datetime: Optional[datetime] = Field(
        description="Время начала", default=None
    )
    end_datetime: Optional[datetime] = Field(
        description="Время окончания", default=None
    )


class TaskUpdateRequest(BaseModel):
    count_total: Optional[float] = Field(
        description="Количество", default=None)
    workshop_cooking_id: Optional[int] = Field(
        description="Id цеха приготовления", default=None)
    start_datetime: Optional[datetime] = Field(
        description="Время начала", default=None
    )
    end_datetime: Optional[datetime] = Field(
        description="Время окончания", default=None
    )
    comment: str = Field(
        description="Комментарий к задаче", default='')


class TaskUpdateReorderRequest(BaseModel):
    product_id: int = Field(description="Id продукта, который надо дозаказать")
    workshop_recipient_id: int = Field(description="Id цеха получателя")
    count_reorder: Optional[float] = Field(
        description="Дозаказать", default=None
    )
    comment: Optional[str] = Field(description="Причина", default='')

    @field_validator('count_reorder')
    def validate_count_reorder(cls, v: float) -> float:
        if v < 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail='Недопустимое количество для дозаказа')
        return v


class TaskUpdateStatusRequest(BaseModel):
    status: Optional[str] = Field(default=None, description="Статус задачи")
    is_started: Optional[bool] = Field(
        default=None, description="Начать задачу"
    )

    @field_validator('status')
    def validate_status(cls, v: str) -> str:
        if v not in [
            cfg.TaskStatuses.PAUSED, cfg.TaskStatuses.WORK,
            cfg.TaskStatuses.CLOSED
        ]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail='Недопустимый статус')
        return v


class TaskUpdatePlanRequest(BaseModel):
    plan_id: int = Field(description="План задачи")


class ProductReorder(BaseModel):
    product_id: int = Field(description="ID продукта")
    count: float = Field(description="Количество продукта")


class TaskReorderRequest(BaseModel):
    products_list: list[ProductReorder] = Field(description="Массив продуктов")
    workshop_recipient_id: int = Field(description="Цех назначения")
    plan_id: int = Field(description="ID плана")


class TaskRearrangeRequest(BaseModel):
    arrangement: List[str] = Field(description="Перестановка")
    workshop_id: int = Field(description="Цех")
    plan_id: int = Field(description="id плана")


# ----------RESPONSE----------
class TimeDistributionProduct(BaseModel):
    id: int
    name: str
    measure: str


class TimeDistributionWorkshop(BaseModel):
    id: int
    name: str


class TimeDistributionTask(BaseModel):
    id: str
    product: TimeDistributionProduct
    workshop: TimeDistributionWorkshop
    distribution: Optional[str] = Field(default=None)
    shipment_date: Optional[datetime] = Field(default=None)
    start_datetime: Optional[datetime] = Field(default=None)


class TimeDistribution(BaseModel):
    task: TimeDistributionTask
    count: float


class TaskResponse(BaseModel):
    id: str
    workshop_recipient: Optional[WorkshopSchema]
    product: ProductSchema
    count_total: float
    count_planned: Optional[float] = Field(default=None)
    count_shipped: float
    count_accepted: float
    count_work: float
    status: str
    plan_id: Optional[int] = Field(default=None)
    plan: Optional[PlanResponse] = Field(default=None)
    distribution: Optional[str] = Field(default=None)
    shipment_date: Optional[datetime] = Field(default=None)
    supply_count_stock: Optional[float] = Field(default=0)
    workshop_cooking_id: int
    workshop_cooking: WorkshopSchema
    start_datetime: Optional[datetime] = Field(default=None)
    fact_start_datetime: Optional[datetime] = Field(default=None)
    end_datetime: Optional[datetime] = Field(default=None)
    is_started: Optional[bool]
    comment: str = Field(default='')
    time_distribution: List[TimeDistribution] = Field(default=None)
    pcg_in_ctn: int = Field(default=None)

    @field_validator(
        'count_total', 'count_shipped', 'count_accepted',
        'count_work'
    )
    def round_quantities(cls, v: float) -> float:
        from src.utils import round_up_three_characters
        return round_up_three_characters(v)


class TaskStatsResponse(BaseModel):
    workshop: Optional[WorkshopSchema]
    count_total: int
    count_finished: int
    count_work: int
    completion_percentage: float


class TasksReorderResponse(BaseModel):
    values: List[TaskResponse]


class DynamicProductMeasuresResponse(BaseModel):
    __annotations__ = {measure.value: float for measure in cfg.ProductMeasure}


class TasksResponse(BaseModel):
    values: List[TaskResponse]
    total: int
    page: int
    pages: int
    page_size: int
    total_stats: Optional[DynamicProductMeasuresResponse] = Field(default=None)
    progress_stats: Optional[DynamicProductMeasuresResponse] = Field(
        default=None)


class TasksStatsResponse(BaseModel):
    values: List[TaskStatsResponse]
    total: int
    page: int
    pages: int
    page_size: int


class TasksDeleteMany(BaseModel):
    tasks_ids: List[str]
