from typing import List, Optional, Union

from pydantic import BaseModel, Field, field_validator

from src.base_schemas import ProductSchema, TechcardSchema
from src.config import Config as cfg


# ----------REQUESTS----------
class TechcardRequest(BaseModel):
    name: str = Field(description="Наименование тех карты")
    additional_count: int = Field(
        description="Дополнительное количество для техкарты", default=0
    )
    normal_weight: Optional[float] = Field(
        description="Норма, вес", default=None
    )
    customer: cfg.Customers = Field(description="Заказчик", default=None)

    @field_validator('name')
    def validate_name(cls, v: str) -> str:
        if len(v) < 1:
            raise ValueError(
                'Название техкарты должно содержать минимум 1 символ.'
            )
        return v

    @field_validator('normal_weight')
    def validate_normal_weight(cls, v: float) -> float:
        if v > 0:
            return v
        raise ValueError(
            'Норма веса для техкарты должна быть положительной'
        )


class TechcardUpdateRequest(TechcardRequest):
    name: Optional[str] = Field(
        description="Наименование тех карты", default=None
    )
    status: Optional[str] = Field(description="Статус", default=None)
    additional_count: Optional[int] = Field(
        description="Дополнительное количество для техкарты", default=None
    )
    normal_weight: Optional[float] = Field(
        description="Норма, вес", default=None
    )

    @field_validator('status')
    def validate_status(cls, v: str) -> str:
        exist_status = [status for status in cfg.TechcardStatuses]
        if v not in exist_status:
            raise ValueError('Недопустимый статус')
        return v

    @field_validator('normal_weight')
    def validate_normal_weight(cls, v: float) -> float:
        if v > 0:
            return v
        raise ValueError(
            'Норма веса для техкарты должна быть положительной'
        )


class TechcardProductRequest(BaseModel):
    parent_id: Optional[int] = Field(
        description="id родительского продукта по техкарте"
    )
    product_id: int = Field(description="id продукта")
    count: Union[int, float] = Field(
        description="Количество продуктов в ед. измерения"
    )

    @field_validator('count')
    def validate_count(cls, v: Union[int, float]) -> Union[int, float]:
        if v < 0:
            raise ValueError(
                'Количество продуктов должно быть положительным числом'
            )
        return v

    @field_validator('parent_id')
    def validate_parent_id(cls, v: int) -> int:
        if v and v <= 0:
            raise ValueError(
                'id родительского продукта должен быть положительным и '
                'целым числом'
            )
        return v

    @field_validator('product_id')
    def validate_product_id(cls, v: int) -> int:
        if v and v <= 0:
            raise ValueError(
                'id продукта должен быть положительным и целым числом'
            )
        return v


class TechcardProductUpdateRequest(TechcardProductRequest):
    parent_id: Optional[int] = Field(default=None, exclude=True)
    product_id: Optional[int] = Field(default=None, exclude=True)
    count: float = Field(description="Количество продуктов в ед. измерения")


# ----------RESPONSE----------
class TechcardResponse(TechcardSchema):
    pass


class TechcardsResponse(BaseModel):
    values: List[TechcardResponse]
    total: int
    page: int
    pages: int
    page_size: int


class TechcardProductResponse(BaseModel):
    id: int
    parent_id: int | None
    count: float
    product: ProductSchema
    children_count: int = Field(default=0)
    mutable: bool = Field(default=True)
    cost: Optional[float] = Field(default=None)


class TechcardProductUpdateResponse(TechcardProductResponse):
    updated_techcards: Optional[List[str]] = Field(default=None)


class TechcardProductsResponse(TechcardProductResponse):
    sub_techcard_products: List[TechcardProductResponse] = None


class TechcardTechcardProductResponse(TechcardResponse):
    techcard_product: TechcardProductResponse | None = None


class StatusResponse(BaseModel):
    en_name: str


class StatusesResponse(BaseModel):
    techcard_statuses: List[StatusResponse]


class TechcardProductTreeResponse(TechcardProductResponse):
    children: List["TechcardProductTreeResponse"] = Field(default=None)


class TechcardRow(BaseModel):
    count_total: float = Field(description="Общее количество")
    count_expected: float = Field(description="Ожидаемое количество")
    count_made: float = Field(description="Изготовленное количество")
    price_total: float = Field(description="Общая стоимость")
    completion_percentage: float = Field(description="Процент выполнения")
    techcard_name: str = Field(description="Название техкарты")


class TechcardsReport(BaseModel):
    sum_count_total: float = Field(description="Сумма общего")
    sum_count_expected: float = Field(description="Сумма ожидаемого")
    sum_count_made: float = Field(description="Сумма изготовленного")
    sum_price_total: float = Field(description="Сумма общей стоимости")
    sum_completion_percentage: float = Field(description="Процент выполнения")
    rows: List[TechcardRow] = Field(description="Строки с данными")
