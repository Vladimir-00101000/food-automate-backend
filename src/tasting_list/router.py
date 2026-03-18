from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.authorization import UserDependency
from src.base_schemas import StatusSchema
from src.config import cfg
from src.dao.models import TastingList, User
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.minio.minio_client import minio_client
from src.tasting_list.dao import TastingListDAO
from src.tasting_list.schemas import (
    TastingListDeleteRequest, TastingListRequest, TastingListResponse,
    TastingListUpdateRequest, TastingListsResponse
)

tasting_list_router = APIRouter(
    prefix='/api/tasting-list',
    tags=['TastingList']
)


@tasting_list_router.post("/", response_model=TastingListResponse)
async def create_tasting_list(
    session: SessionDep,
    tasting_list_data: TastingListRequest,
    current_user: User = Depends(UserDependency([
        cfg.UserRoles.QUALITYCONTROLMANAGER
    ]))
) -> TastingList:
    photo_names = tasting_list_data.photo_names
    delattr(tasting_list_data, 'photo_names')
    tasting_list = await TastingListDAO.create_tasting_list(
        tasting_list_data=tasting_list_data,
        current_user=current_user,
        session=session
    )
    if photo_names:
        presigned_links = await minio_client.put_presign_links(
            bucket=cfg.MinIOBucketNames.QuantityControl.value,
            path=f'tasting-list/{tasting_list.id}',
            photo_names=photo_names
        )
        tasting_list.photo_presign_links = presigned_links

    return tasting_list


@tasting_list_router.put(
    "/{tasting_list_id}",
    response_model=TastingListResponse
)
async def update_tasting_list(
    session: SessionDep,
    tasting_list_data: TastingListUpdateRequest,
    tasting_list_id: str,
    current_user: User = Depends(
        UserDependency([
            cfg.UserRoles.QUALITYCONTROLMANAGER
        ])
    ),
) -> TastingList:
    return await TastingListDAO.update_tasting_list(
        tasting_list_data=tasting_list_data,
        tasting_list_id=tasting_list_id,
        current_user=current_user,
        session=session
    )


@tasting_list_router.get("/", response_model=TastingListsResponse)
async def get_tasting_lists(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    techcard_id: Optional[int] = Query(
        None, description="Фильтр по техкарте"
    ),
    user_creator_id: Optional[int] = Query(
        None, description="Фильтр по пользователю"
    ),
    created_date: Optional[datetime] = Query(
        None, description="Дата создания"
    ),
    query: Optional[str] = Query(None, description="Поиск"),
    alphabet_sort: Optional[bool] = Query(
        True, description="""
            Если True, то сортировка в алфавитном порядке по имени техкарты,
            если False, то сортировка в обратном алфавитном порядке
        """
    ),
    archive: Optional[bool] = Query(False, description="Архивный контроль"),
    _=Depends(UserDependency()) # noqa
) -> PagePaginate:
    tasting_lists = await TastingListDAO.tasting_list_paginate(
        page=page,
        page_size=page_size,
        search_query=query,
        techcard_id=techcard_id,
        user_creator_id=user_creator_id,
        created_date=created_date,
        alphabet_sort=alphabet_sort,
        session=session
    )
    if archive:
        now = datetime.now()
        tasting_lists.values = filter(  # noqa
            lambda x: x.created_date < datetime(now.year, now.month, now.day),
            tasting_lists.values
        )

    return tasting_lists


@tasting_list_router.get(
    "/{tasting_list_id}",
    response_model=TastingListResponse
)
async def get_tasting_list(
    session: SessionDep,
    tasting_list_id: str,
    _=Depends(UserDependency()) # noqa
) -> TastingList:
    tasting_list = await TastingListDAO.get_by_id(
        tasting_list_id=tasting_list_id,
        session=session
    )
    presign_links = await minio_client.get_presign_links(
        bucket=cfg.MinIOBucketNames.QuantityControl.value,
        path=f'tasting-list/{tasting_list_id}'
    )
    tasting_list.photo_presign_links = presign_links
    return tasting_list


@tasting_list_router.delete(
    "/{tasting_list_id}",
    response_model=TastingListResponse
)
async def delete_tasting_list(
    session: SessionDep,
    tasting_list_id: UUID,
    _: User = Depends(
        UserDependency([
            cfg.UserRoles.QUALITYCONTROLMANAGER
        ])
    )
) -> TastingList:
    tasting_list = await TastingListDAO.delete_tasting_list(
        tasting_list_id=tasting_list_id,
        session=session
    )
    await minio_client.delete_minio_photo(
        bucket=cfg.MinIOBucketNames.QuantityControl.value,
        path=f'tasting-list/{tasting_list_id}'
    )
    return tasting_list


@tasting_list_router.delete("/", response_model=StatusSchema)
async def delete_many_tasting_list(
    session: SessionDep,
    tasting_list_data: TastingListDeleteRequest,
    _: User = Depends(
        UserDependency([
            cfg.UserRoles.QUALITYCONTROLMANAGER,
            cfg.UserRoles.ADMIN
        ])
    )
) -> StatusSchema:
    await TastingListDAO.delete_many(
        ids=tasting_list_data.ids,
        session=session
    )
    for tasting_list_id in tasting_list_data.ids:
        await minio_client.delete_minio_photo(
            bucket=cfg.MinIOBucketNames.QuantityControl.value,
            path=f'tasting-list/{tasting_list_id}'
        )
    return StatusSchema(status_code=200)
