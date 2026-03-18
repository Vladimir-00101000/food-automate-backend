from typing import Optional

from fastapi import APIRouter, Depends, Query

from src.authorization import UserDependency
from src.config import Config as cfg
from src.dao.models import Workshop
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.workshops.dao import WorkshopsDAO
from src.workshops.schemas import (
    FullWorkshopResponse, WorkshopRequest, WorkshopResponse, WorkshopUpdate,
    WorkshopsResponse
)

# ----------WORKSHOP----------
workshop_router = APIRouter(prefix='/api/workshops', tags=['Workshops'])


@workshop_router.post("/", response_model=WorkshopResponse)
async def create_workshop(
        session: SessionDep,
        workhsop_data: WorkshopRequest,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Workshop:
    return await WorkshopsDAO.create(
        session=session,
        **workhsop_data.dict(exclude_unset=True)
    )


@workshop_router.get("/", response_model=WorkshopsResponse)
async def get_workshops(
        session: SessionDep,
        page: int = Query(1, ge=1, description="Номер страницы"),
        page_size: int = Query(
            -1, ge=-1, le=100, description="Количество элементов на странице"
        ),
        query: Optional[str] = Query(
            None, description="Поисковый запрос"
        ),
        alphabet_sort: Optional[bool] = Query(
            True, description="""
                Если True, то сортировка в алфавитном порядке,
                если False, то сортировка в обратном алфавитном порядке
            """
        ),
        _=UserDependency([ # noqa
            cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER, cfg.UserRoles.PRODUCTIONMANAGER # noqa
        ]) # noqa
) -> PagePaginate:
    result = await WorkshopsDAO.workshop_paginate(
        session=session,
        page=page,
        page_size=page_size,
        include_nullable=False,
        search_query=query,
        search_fields=['name'],
        alphabet_sort=alphabet_sort
    )
    return result


@workshop_router.put("/{workshop_id}", response_model=WorkshopResponse)
async def update_workshop(
        session: SessionDep,
        workshop_id: int,
        workhsop_data: WorkshopUpdate,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Workshop:
    return await WorkshopsDAO.update_workshop(
        session=session,
        workshop_id=workshop_id,
        workshop_data=workhsop_data
    )


@workshop_router.delete("/{workshop_id}", response_model=WorkshopResponse)
async def delete_workshop(
        session: SessionDep,
        workshop_id: int,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Workshop:
    return await WorkshopsDAO.delete_workshop(
        session=session,
        workshop_id=workshop_id
    )


@workshop_router.get(
    "/{workshop_id}", response_model=FullWorkshopResponse
)
async def get_workshop(
        session: SessionDep,
        workshop_id: int,
        managers: bool = True,
        products: bool = True,
        structure: bool = True,
        _=UserDependency( # noqa
            [cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER] # noqa
        ) # noqa
) -> Workshop:
    workshop = await WorkshopsDAO.get(session=session, id=workshop_id)

    if structure:
        workshop.structure = (await WorkshopsDAO.paginate(
            session=session,
            parent_id=workshop_id
        )).values

    if hasattr(workshop, 'workshopmappings'):
        workshop.managers = [
            mapping.user for mapping in workshop.workshopmappings
        ]

    if not managers:
        workshop.managers = []
    if not products:
        workshop.products = []
    if not structure:
        workshop.structure = []

    return workshop
