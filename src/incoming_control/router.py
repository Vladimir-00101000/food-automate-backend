from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query

from src.authorization import UserDependency
from src.base_schemas import StatusSchema
from src.config import Config as cfg
from src.dao.models import IncomingControl, User
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.incoming_control.dao import IncomingControlDAO, PalletCheckTypeDAO
from src.incoming_control.schemas import (
    IncomingControlDeleteRequest, IncomingControlRequest,
    IncomingControlResponse, IncomingControlUpdateRequest,
    IncomingControlsResponse, PalletCheckTypesResponse
)

incoming_control_router = APIRouter(
    prefix='/api/incoming-control', tags=['IncomingControl']
)
pallet_check_router = APIRouter(
    prefix='/api/pallet-check', tags=['PalletCheck']
)


@incoming_control_router.post("/", response_model=IncomingControlResponse)
async def create_incoming_control(
        session: SessionDep,
        incoming_control_data: IncomingControlRequest,
        creator: User = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.QUALITYCONTROLMANAGER])) # noqa
) -> IncomingControl:
    return await IncomingControlDAO.create_incoming_control(
        incoming_control_data=incoming_control_data,
        creator=creator,
        session=session
    )


@incoming_control_router.get("/", response_model=IncomingControlsResponse)
async def get_incoming_controls(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    created_date: Optional[datetime] = Query(
        None, description="Дата создания"
    ),
    user_creator_id: Optional[int] = Query(
        None, description="Фильтр по плану"
    ),
    query: Optional[str] = Query(None, description="Поиск по продукту"),
    archive: Optional[bool] = Query(False, description="Архивный контроль"),
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.QUALITYCONTROLMANAGER])) # noqa
) -> PagePaginate:
    incoming_controls = await IncomingControlDAO.incoming_control_paginate(
        page=page,
        page_size=page_size,
        query=query,
        created_date=created_date,
        user_creator_id=user_creator_id,
        session=session
    )
    if archive:
        now = datetime.now()
        incoming_controls.values = filter(  # noqa
            lambda x: x.created_date < datetime(now.year, now.month, now.day),
            incoming_controls.values
        )

    return incoming_controls


@incoming_control_router.get(
    "/{incoming_control_id}", response_model=IncomingControlResponse
)
async def get_incoming_control(
        session: SessionDep,
        incoming_control_id: int,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.QUALITYCONTROLMANAGER])) # noqa
) -> IncomingControl:
    return await IncomingControlDAO.get(
        id=incoming_control_id,
        session=session
    )


@incoming_control_router.put(
    "/{incoming_control_id}", response_model=IncomingControlResponse
)
async def update_incoming_control(
    session: SessionDep,
    incoming_control_id: int,
    incoming_control_data: IncomingControlUpdateRequest,
    modifier: User = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.QUALITYCONTROLMANAGER])) # noqa
) -> IncomingControl:
    return await IncomingControlDAO.update_incoming_control(
        incoming_control_id=incoming_control_id,
        incoming_control_data=incoming_control_data,
        session=session
    )


@incoming_control_router.delete(
    "/{incoming_control_id}", response_model=IncomingControlResponse
)
async def delete_incoming_control(
    session: SessionDep,
    incoming_control_id: int,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.QUALITYCONTROLMANAGER])) # noqa
) -> IncomingControl:
    return await IncomingControlDAO.delete(
        id=incoming_control_id,
        session=session
    )


@incoming_control_router.delete("/", response_model=StatusSchema)
async def delete_many_incoming_control(
    session: SessionDep,
    incoming_control_data: IncomingControlDeleteRequest,
    _: User = Depends(
        UserDependency([
            cfg.UserRoles.QUALITYCONTROLMANAGER,
            cfg.UserRoles.ADMIN
        ])
    )
) -> StatusSchema:
    await IncomingControlDAO.delete_many(
        ids=incoming_control_data.ids,
        session=session
    )
    return StatusSchema(status_code=200)


@pallet_check_router.get("/type", response_model=PalletCheckTypesResponse)
async def get_pallet_check_type(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.QUALITYCONTROLMANAGER])) # noqa
) -> PagePaginate:

    return await PalletCheckTypeDAO.paginate(
        page=page,
        page_size=page_size,
        session=session
    )
