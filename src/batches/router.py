from typing import Optional

from fastapi import APIRouter, Depends, Query

from src.authorization import UserDependency
from src.batches.dao import BatchDAO, BatchUnitDAO
from src.batches.schemas import (
    BatchRequest,
    BatchResponse,
    BatchUnitRequest,
    BatchUnitResponse,
    BatchUnitsResponse,
    BatchUpdateRequest,
    BatchesResponse
)
from src.dao.models import Batch, BatchUnit, User
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep

batch_router = APIRouter(
    prefix='/api/batches',
    tags=['Batches']
)
batch_unit_router = APIRouter(
    prefix='/api/batches/{batch_id}/batch-units',
    tags=['BatchUnits']
)


@batch_router.post("/", response_model=BatchResponse)
async def create_batch(
    session: SessionDep,
    batch_data: BatchRequest,
    sender: User = Depends(UserDependency()) # noqa
) -> Batch:
    return await BatchDAO.create_batch(
        session=session,
        sender_id=sender.id,
        batch_data=batch_data
    )


@batch_router.put("/{batch_id}", response_model=BatchResponse)
async def update_batch(
    session: SessionDep,
    batch_id: int,
    batch_data: BatchUpdateRequest,
    recipient: User = Depends(UserDependency()) # noqa
) -> Batch:
    return await BatchDAO.update_batch(
        session=session,
        batch_id=batch_id,
        recipient_id=recipient.id,
        batch_data=batch_data
    )


@batch_router.get("/", response_model=BatchesResponse)
async def get_batches(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    status: Optional[str] = Query(
        None, description="Фильтр по статусу"
    ),
    workshop_recipient_id: Optional[int] = Query(
        None, description="Фильтр по цеху получателю"
    ),
    workshop_sender_id: Optional[int] = Query(
        None, description="Фильтр по цеху получателю"
    ),
    plan_id: Optional[int] = Query(
        None, description="Фильтр по плану"
    ),
    query: Optional[str] = Query(None, description="Поиск"),
    alphabet_sort: Optional[bool] = Query(
        True, description="""
            Если True, то сортировка в алфавитном порядке,
            если False, то сортировка в обратном алфавитном порядке
        """
    ),
    _=Depends(UserDependency()) # noqa
) -> PagePaginate:
    return await BatchDAO.batch_paginate(
        session=session,
        page=page,
        page_size=page_size,
        search_query=query,
        status=status,
        workshop_sender_id=workshop_sender_id,
        workshop_recipient_id=workshop_recipient_id,
        plan_id=plan_id,
        alphabet_sort=alphabet_sort
    )


@batch_router.delete("/{batch_id}", response_model=BatchResponse)
async def delete_batches(
        batch_id: int,
        _: User = Depends(UserDependency())
) -> Batch:
    return await BatchDAO.delete_batch(
        batch_id=batch_id
    )


@batch_unit_router.post(
    "/",
    response_model=BatchUnitResponse
)
async def create_unit_batch(
        batch_id: int,
        batch_data: BatchUnitRequest,
        _: User = Depends(UserDependency())
) -> BatchUnit:
    return await BatchUnitDAO.create(
        batch_id=batch_id,
        count=batch_data.count,
        container_id=batch_data.container_id,
    )


@batch_unit_router.get(
    '/',
    response_model=BatchUnitsResponse
)
async def get_unit_batches(
        batch_id: int,
        page: int = Query(1, ge=1, description="Номер страницы"),
        page_size: int = Query(
            -1, ge=-1, le=100, description="Количество элементов на странице"
        ),
        _: User = Depends(UserDependency())
) -> PagePaginate:
    return await BatchUnitDAO.batch_unit_paginate(
        page=page,
        page_size=page_size,
        batch_id=batch_id,
    )


@batch_unit_router.get(
    '/{batch_unit_id}',
    response_model=BatchUnitResponse
)
async def get_unit_batch(
        batch_id: int,
        batch_unit_id: int,
        _: User = Depends(UserDependency())
) -> BatchUnit:
    return await BatchUnitDAO.get(
        id=batch_unit_id
    )


@batch_unit_router.put(
    '/{batch_unit_id}',
    response_model=BatchUnitResponse
)
async def update_unit_batch(
        batch_id: int,
        batch_unit_id: int,
        batch_unit_data: BatchUnitRequest,
        _: User = Depends(UserDependency())
) -> BatchUnit:
    return await BatchUnitDAO.update(
        id=batch_unit_id,
        count=batch_unit_data.count,
        container_id=batch_unit_data.container_id,
    )


@batch_unit_router.delete(
    '/{batch_unit_id}',
    response_model=BatchUnitResponse
)
async def delete_unit_batch(
        batch_id: int,
        batch_unit_id: int,
        _: User = Depends(UserDependency())
) -> BatchUnit:
    return await BatchUnitDAO.delete(
        id=batch_unit_id
    )
