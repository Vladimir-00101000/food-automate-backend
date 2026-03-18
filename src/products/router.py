from typing import Optional

from fastapi import APIRouter, Depends, Query

from src.authorization import UserDependency
from src.config import Config as cfg
from src.dao.models import Product
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.products.dao import ProductDAO
from src.products.schemas import (
    MeasuresResponse, ProductRequest, ProductResponse, ProductUpdateRequest,
    ProductsResponse
)
from src.workshops.dao import WorkshopsDAO

product_router = APIRouter(prefix='/api/products', tags=['Products'])


@product_router.post("/", response_model=ProductResponse)
async def create_product(
    session: SessionDep,
    product_data: ProductRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Product:
    return await ProductDAO.add_product(
        session=session,
        product_data=product_data
    )


@product_router.put("/{product_id}", response_model=ProductResponse)
async def update_product(
    session: SessionDep,
    product_id: int,
    product_data: ProductUpdateRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Product:

    product = await ProductDAO.update_product(
        session=session,
        product_id=product_id,
        product_data=product_data
    )
    return await ProductDAO.get(session=session, id=product_id)


@product_router.get("/measures", response_model=MeasuresResponse)
async def get_measures(
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> dict:
    return {'product_measures': [{"en_name": measure}
                                 for measure in cfg.ProductMeasure]}


@product_router.get("/", response_model=ProductsResponse)
async def get_products(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    query: Optional[str] = Query(
        None, description="Поисковый запрос"
    ),
    product_type: Optional[str] = Query(
        None, description="Тип продукта"
    ),
    workshop_ids: Optional[str] = Query(
        None, description="Список id цехов"
    ),
    is_billet: Optional[bool] = Query(
        None, description="Заготовка"
    ),
    destination_workshops_ids: Optional[str] = Query(
        None, description="Цех назначения"
    ),
    include_techcard_products: Optional[bool] = Query(
        False, description="Если True, то родственные объекты не выводятся"
    ),
    alphabet_sort: Optional[bool] = Query(
        True, description="""
            Если True, то сортировка в алфавитном порядке,
            если False, то сортировка в обратном алфавитном порядке
        """
    ),
    _=Depends(UserDependency([ # noqa
            cfg.UserRoles.ADMIN, # noqa
            cfg.UserRoles.WORKSHOPMANAGER, # noqa
            cfg.UserRoles.PRODUCTIONMANAGER, # noqa
            cfg.UserRoles.QUALITYCONTROLMANAGER # noqa
        ] # noqa
    )) # noqa
) -> PagePaginate:
    if workshop_ids:
        workshop_ids = [int(n) for n in workshop_ids.split(',')]
    if destination_workshops_ids:
        destination_workshops_ids = [
            int(n) for n in destination_workshops_ids.split(',')
        ]
        set_workshop_ids = set(destination_workshops_ids)
        for destination_workshops_id in destination_workshops_ids:
            workshops = (await WorkshopsDAO.paginate(
                parent_id=destination_workshops_id,
                session=session,
            )).values
            for workshop in workshops:
                set_workshop_ids.add(workshop.id)
        destination_workshops_ids = list(set_workshop_ids)

    result = await ProductDAO.products_paginate(
        page=page,
        page_size=page_size,
        workshop_ids=workshop_ids,
        destination_workshops_ids=destination_workshops_ids,
        search_query=query,
        search_fields=['code', 'name'],
        is_billet=is_billet,
        product_type=product_type,
        alphabet_sort=alphabet_sort,
        include_techcard_products=include_techcard_products,
        session=session
    )

    return result


@product_router.get("/{product_id}", response_model=ProductResponse)
async def get_product(
    session: SessionDep,
    product_id: int,
    compound: Optional[bool] = Query(
        False, description="Возвращать удельный состав или нет"
    ),
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Product:
    return await ProductDAO.get_product(
        session=session,
        product_id=product_id,
        compound=compound
    )


@product_router.delete("/{product_id}", response_model=ProductResponse)
async def delete_product(
    session: SessionDep,
    product_id: int,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Product:
    product = await ProductDAO.get(session=session, id=product_id)

    await ProductDAO.delete_product(session=session, product_id=product_id)

    return product
