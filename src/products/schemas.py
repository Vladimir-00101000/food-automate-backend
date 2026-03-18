import re
from typing import List, Optional, Union

from pydantic import BaseModel, ConfigDict, Field,field_validator, model_validator # noqa


from src.base_schemas import Labour, ProductSchema, ProductTechcardSchema
from src.config import Config as cfg


# ----------REQUESTS----------
class ProductRequest(BaseModel):
    name: str = Field(description="Наименование продукта")
    measure: str = Field(description="Единица измерения")
    workshop_id: int = Field(description="id цеха")
    code: Optional[str] = Field(
        description="Код товара", default=cfg.product_code_tag
    )
    is_billet: Optional[bool] = Field(description="Заготовка", default=False)
    workshop_storage_id: Optional[int] = Field(
        description="id цеха", default=None
    )
    labour_hours: Optional[List[Labour]] = Field(
        description="Список времен выполнения по цехам", default=None)
    importance: Optional[int] = Field(
        description="Приоритет", default=None
    )
    importance_line_id: Optional[int] = Field(
        description="Приоритетная линия", default=None
    )
    kg: Optional[float] = Field(
        description="Соотношение в кг", default=None
    )
    psc: Optional[float] = Field(
        description="Соотношение в шт", default=None
    )
    ctn: Optional[float] = Field(
        description="Соотношение в коробах", default=True
    )
    pcg: Optional[float] = Field(
        description="Соотношение в упаковках", default=True
    )
    l: Optional[float] = Field(
        description="Соотношение в л", default=True
    )
    m: Optional[float] = Field(
        description="Соотношение в м", default=True
    )

    @field_validator('code')
    def validate_code(cls, v: str) -> str:
        if v is None:
            return cfg.product_code_tag
        pattern = r'^НФ-\d{8}$'
        if re.match(pattern, v):
            raise ValueError('Неправильный формат кода')
        return v

    @field_validator('measure')
    def validate_measure(cls, v: str) -> str:
        exist_measures = [measure for measure in cfg.ProductMeasure]
        if v not in exist_measures:
            raise ValueError('Недопустимая единица измерения')
        return v

    @field_validator('workshop_id', 'workshop_storage_id')
    def validate_workshop_id(cls, v: int) -> int:
        if v < 1:
            raise ValueError('Недопустимая единица измерения')
        return v

    @model_validator(mode='after')
    def validate_billet_storage(self) -> 'ProductRequest':
        if self.is_billet and not self.workshop_storage_id:
            self.workshop_storage_id = self.workshop_id
        elif not self.is_billet and self.workshop_storage_id:
            self.workshop_storage_id = None
        return self


class ProductUpdateRequest(BaseModel):
    name: Optional[str] = Field(
        description="Наименование продукта", default=None
    )
    measure: Optional[str] = Field(
        description="Единица измерения", default=None
    )
    workshop_id: Optional[int] = Field(description="id цеха", default=None)
    is_billet: Optional[bool] = Field(description="Заготовка", default=None)
    workshop_storage_id: Optional[int] = Field(
        description="id цеха", default=None
    )
    labour_hours: Optional[List[Labour]] = Field(
        description="Список времен выполнения по цехам", default=None)
    importance: Optional[int] = Field(
        description="Приоритет", default=None
    )
    importance_line_id: Optional[int] = Field(
        description="Приоритетная линия", default=None
    )
    kg: Optional[float] = Field(
        description="Соотношение в кг", default=None
    )
    psc: Optional[float] = Field(
        description="Соотношение в шт", default=None
    )
    ctn: Optional[float] = Field(
        description="Соотношение в коробах", default=True
    )
    pcg: Optional[float] = Field(
        description="Соотношение в упаковках", default=True
    )
    l: Optional[float] = Field(
        description="Соотношение в л", default=True
    )
    m: Optional[float] = Field(
        description="Соотношение в м", default=True
    )

    @field_validator('measure')
    def validate_measure(cls, v: str) -> str:
        exist_measures = [measure for measure in cfg.ProductMeasure]
        if v not in exist_measures:
            raise ValueError('Недопустимая единица измерения')
        return v

    @field_validator('workshop_id', 'workshop_storage_id')
    def validate_workshop_id(cls, v: int) -> int:
        if v < 1:
            raise ValueError('Недопустимая единица измерения')
        return v


# ----------RESPONSE----------
class ChildProductResponse(BaseModel):
    id: int
    name: str
    code: Union[str, None]
    measure: str
    workshop_id: int
    workshop_storage_id: int
    price: Union[float, None]
    is_billet: bool
    labour_hour: Optional[float] = Field(default=0)
    importance: Optional[int] = Field(default=None)


class CompositeProductResponse(BaseModel):
    product: ChildProductResponse
    count: float


class ProductResponse(ProductSchema):
    techcard_products: Optional[List[ProductTechcardSchema]] = Field(
        default=None
    )
    child_products: Optional[List[CompositeProductResponse]] = Field(
        default=[]
    )


class ProductsResponse(BaseModel):
    values: List[ProductResponse]
    total: int
    page: int
    pages: int
    page_size: int


class DbProductResponse(BaseModel):
    id: int
    name: str
    code: str
    measure: str


class MeasureResponse(BaseModel):
    en_name: str


class MeasuresResponse(BaseModel):
    product_measures: List[MeasureResponse]
