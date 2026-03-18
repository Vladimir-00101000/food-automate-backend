import os
from datetime import datetime
from typing import Optional

from fastapi import (APIRouter, Depends, HTTPException, Query, UploadFile,
                     status as status_error)

from src.authorization import UserDependency
from src.config import Config as cfg
from src.dao.models import Distribution, Order, User
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.orders.dao import DistributionDAO, OrderDAO
from src.orders.excel_parser import get_info_from_file
from src.orders.schemas import (DistributionInfo, DistributionOrderResponse,
                                DistributionOrderUpdateRequest,
                                DistributionOrdersResponse, OrderRequest,
                                OrderResponse, OrderTechcardResponse,
                                OrderUpdateRequest, OrdersFromFileResponse,
                                OrdersResponse)
from src.orders.utils import distributions_validate, get_orders_from_hierarhy
from src.utils import upload_file


order_router = APIRouter(prefix='/api/orders', tags=['Orders'])


@order_router.post("/", response_model=OrderTechcardResponse)
async def create_order(
    sessions: SessionDep,
    order_data: OrderRequest,
    creator: User = Depends(UserDependency([
        cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER
    ]))
) -> Order:
    if order_data.distributions:
        distributions_validate(order_data.customer, order_data.distributions)

    if order_data.techcard_id and order_data.product_id:
        order_data.product_id = None

    return await OrderDAO.create(
        session=sessions,
        creator_id=creator.id,
        modifier_id=creator.id,
        **order_data.dict()
    )


@order_router.post("/files", response_model=OrdersFromFileResponse)
async def create_orders_from_file(
    session: SessionDep,
    file: UploadFile,
    plan_id: int = Query(description="Id плана"),
    customer_id: str = Query(description="Идентификатор заказчика"),
    distribution_center: Optional[str] = Query(
        None, description="Распределительный центр"
    ),
    creator: User = Depends(UserDependency([
        cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER
    ]))
) -> dict:
    if customer_id in [cfg.Providers.PEREKRESTOK, cfg.Providers.SAMOKAT]:
        if distribution_center is None:
            raise HTTPException(
                status_code=status_error.HTTP_409_CONFLICT,
                detail="Для данного заказчика необходимо передать РЦ"
            )
    file_path = upload_file(file)
    try:
        file_info = get_info_from_file(
            file_path,
            customer_id,
            distribution_center
        )
    except Exception as e:
        raise HTTPException(
            status_code=status_error.HTTP_409_CONFLICT,
            detail="Произошла ошибка при обработке файла\n"
                   "Проверьте, что структура файла правильная"
        )
    finally:
        os.remove(file_path)

    orders = await OrderDAO.create_orders_from_file(
        session=session,
        file_info=file_info,
        customer_id=customer_id,
        plan_id=plan_id,
        creator=creator
    )
    orders = get_orders_from_hierarhy(orders)

    return {"values": orders}


@order_router.get("/", response_model=OrdersResponse)
async def get_orders(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    status: Optional[str] = Query(
        None, description="Фильтр по статусу"
    ),
    customer: Optional[str] = Query(
        None, description="Заказчик"
    ),
    plan_id: Optional[int] = Query(
        None, description="id плана"
    ),
    alphabet_sort: Optional[bool] = Query(
        True, description="""
            Если True, то сортировка в алфавитном порядке,
            если False, то сортировка в обратном алфавитном порядке
        """
    ),
    shipment_dates: Optional[str] = Query(
        None, description="Дата отгрузки"
    ),
    distributions: Optional[str] = Query(
        None, description="Фильтр по распределительным центрам"
    ),
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> PagePaginate | dict:
    if distributions:
        distributions = [n for n in distributions.split(',')]
    if shipment_dates:
        shipment_dates = [
            datetime.strptime(n, "%Y-%m-%d")
            for n in shipment_dates.split(',')
        ]
    orders = await OrderDAO.order_paginate(
        session=session,
        page=page,
        page_size=page_size,
        include_nullable=False,
        status=status,
        customer=customer,
        alphabet_sort=alphabet_sort,
        plan_id=plan_id,
        distributions=distributions,
        shipment_dates=shipment_dates
    )
    return orders


@order_router.get("/{order_id}", response_model=OrderTechcardResponse)
async def get_order(
    session: SessionDep,
    order_id: int,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Order:
    return await OrderDAO.get(session=session, id=order_id)


@order_router.put("/{order_id}", response_model=OrderTechcardResponse)
async def update_order(
    session: SessionDep,
    order_id: int,
    order_data: OrderUpdateRequest,
    modifier: User = Depends(UserDependency([
        cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER
    ]))
) -> Order:
    return await OrderDAO.update(
        session=session,
        id=order_id,
        modifier_id=modifier.id,
        **order_data.dict(exclude_unset=True)
    )


@order_router.delete("/{order_id}", response_model=OrderResponse)
async def delete_order(
    session: SessionDep,
    order_id: int,
    current_user: User = Depends(UserDependency([
        cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER
    ]))
) -> Order:
    return await OrderDAO.delete(
        session=session, order_id=order_id, modifier_id=current_user.id
    )


@order_router.post("/{order_id}/distribution",
                   response_model=DistributionOrderResponse)
async def create_distribution_order(
    session: SessionDep,
    order_id: int,
    distribution_order_data: DistributionInfo,
    current_user: User = Depends(UserDependency([
        cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER
    ]))
) -> Distribution:
    order = await OrderDAO.get(session=session, id=order_id)
    distributions_validate(order.customer, [distribution_order_data])  # noqa
    return await DistributionDAO.create(
        session=session,
        order=order,
        modifier_id=current_user.id,
        **distribution_order_data.dict()
    )


@order_router.put("/{order_id}/distribution/{distribution_id}",
                  response_model=DistributionOrderResponse)
async def update_distribution_order(
    session: SessionDep,
    order_id: int,
    distribution_id: int,
    distribution_order_data: DistributionOrderUpdateRequest,
    current_user: User = Depends(UserDependency([
        cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER
    ]))
) -> Distribution:
    return await DistributionDAO.update(
        session=session, distribution_id=distribution_id, order_id=order_id,
        modifier_id=current_user.id, count=distribution_order_data.count
    )


@order_router.delete("/{order_id}/distribution/{distribution_id}",
                     response_model=DistributionOrderResponse)
async def delete_distribution_order(
    session: SessionDep,
    order_id: int,
    distribution_id: int,
    current_user: User = Depends(UserDependency([
        cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER
    ]))
) -> Distribution:
    return await DistributionDAO.delete(
        session=session,
        distribution_id=distribution_id,
        order_id=order_id,
        modifier_id=current_user.id
    )


@order_router.delete("/", response_model=DistributionOrdersResponse)
async def delete_multiple_distribution_orders(
    session: SessionDep,
    distribution_ids: Optional[str] = Query(
        None, description="ids распределительных заказов"
    ),
    current_user: User = Depends(UserDependency([
        cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER
    ]))
) -> PagePaginate:
    if distribution_ids is not None:
        distribution_ids = [int(n) for n in distribution_ids.split(',') if n]
    distributions = await DistributionDAO.delete_many_orders(
        session=session,
        distribution_ids=distribution_ids,
        modifier_id=current_user.id
    )
    return distributions
