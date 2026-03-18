from datetime import datetime
from typing import Dict, List, Optional, Union

from pydantic import BaseModel, Field, field_validator

from src.base_schemas import ProductSchema, WorkshopSchema
from src.config import Config as cfg
from src.orders.schemas import OrderTechcardResponse


# ----------REQUESTS----------
class PlanRequest(BaseModel):
    execution_date: datetime = Field(description="Дата исполнения")
    daily_plan_number: int = Field(description="Номер смены")

    @field_validator('daily_plan_number')
    def validate_daily_plan_number(cls, v: int) -> int:
        if v not in [1, 2]:
            raise ValueError('Недопустимый номер смены')
        return v


class PlanUpdateRequest(BaseModel):
    status: Optional[str] = Field(description="Статус", default=None)
    execution_date: Optional[datetime] = Field(
        description="Дата исполнения", default=None
    )

    @field_validator('status')
    def validate_status(cls, v: str) -> str:
        if v not in cfg.ProductionStatuses:
            raise ValueError('Недопустимый статус')
        return v


class TransferPlanUpdateRequest(BaseModel):
    old_plan_id: int = Field(description="Завершаемый план", default=None)
    new_plan_id: int = Field(description="Сгенерированы", default=None)


# ----------RESPONSE----------
class PlanResponse(BaseModel):
    id: int
    code: str
    status: str
    created_date: datetime
    execution_date: datetime
    creator_id: Optional[int] = Field(default=None)
    launcher_id: Optional[int] = Field(default=None)


class DestWorkshopSchema(BaseModel):
    workshop: Optional[WorkshopSchema] = Field(default=None)
    count_fact: float
    count_planned: float


class PlanTable(BaseModel):
    workshop: WorkshopSchema
    product: ProductSchema
    plan_count: float
    fact_count: float
    workshops_dest: Optional[List[DestWorkshopSchema]] = Field(default=None)


class PlanTableResponse(BaseModel):
    values: List[PlanTable]


class PlannedStatistic(BaseModel):
    order: str
    percent: int
    cost: Optional[float]


class Statistic(BaseModel):
    planned_statistic: List[PlannedStatistic]
    acceptance_workshop_cost: Optional[float]


class OrderTechcardsAccepted(BaseModel):
    order: str
    techcards_accepted: float


class PlanOrderResponse(PlanResponse):
    count_total: Optional[float] = Field(default=None)
    distribution_count_total: Optional[int] = Field(default=None)
    destination_distribution: Dict[int, int] = Field(
        default_factory=dict,
        description="Словарь { workshop_id: total_count }"
    )

    orders: Optional[List[OrderTechcardResponse]] = Field(default=[])
    orders_techcards_accepted: Optional[List[OrderTechcardsAccepted]]\
        = Field(default=None)
    orders_count: Optional[int] = Field(default=None)
    minio_report_id: Optional[str] = Field(default=None)


class PlansResponse(BaseModel):
    values: List[PlanOrderResponse]
    total: int
    page: int
    pages: int
    page_size: int


class WorkshopStatsResponse(BaseModel):
    workshop: Optional[WorkshopSchema]
    count_total: Union[float, str]
    count_finished: Union[float, str]
    count_work: Union[float, str]
    completion_percentage: Union[float, str]
    excess_expense: Union[float, str]
    planned_expense: Union[float, str]
    actual_expense: Union[float, str]
    units_done: Union[float, str]
    fact_unit: Union[float, str]


class WorkshopsStatsResponse(BaseModel):
    values: List[WorkshopStatsResponse]
    sum_count_total: Union[float, str]
    sum_count_work: Union[float, str]
    sum_count_finished: Union[float, str]
    sum_plan_expenses: Union[float, str]
    sum_fact_expenses: Union[float, str]
    fraction_expenses: Union[float, str]
    total_product_count: float
    total_product_count_done: float
    product_count_percent: float


class WorkshopDest(BaseModel):
    workshop_id: int
    count_planned: int
    count_fact: int


class ProductDist(BaseModel):
    plan_id: int
    workshop_id: int
    product_id: int
    measure: str
    plan_count: int
    fact_count: int
    workshops_dest: List[WorkshopDest]


class TimetableItem(BaseModel):
    product: str
    workshop_cooking_id: int
    workshop_recipient_id: int
    count: float
    sending_time: Optional[datetime]


class TimetableResponse(BaseModel):
    items: List[TimetableItem]
