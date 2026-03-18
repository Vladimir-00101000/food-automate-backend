from datetime import date, datetime
from typing import Optional
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Query
)

from src.authorization import UserDependency
from src.base_schemas import StatusSchema
from src.config import cfg
from src.dao.models import (
    Deviation,
    DeviationDomain,
    Inspection,
    User
)
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.inspections.dao import (
    DeviationDAO,
    DeviationDomainDAO,
    InspectionDAO
)
from src.inspections.schemas import (DeviationDomainPaginateResponse,
                                     DeviationDomainRequest,
                                     DeviationDomainResponse, DeviationRequest,
                                     DeviationResponse,
                                     DeviationsPaginateResponse,
                                     InspectionDeleteRequest,
                                     InspectionRequest, InspectionResponse,
                                     InspectionStatisticResponse,
                                     InspectionsPaginateResponse)
from src.minio.minio_client import minio_client

from starlette.responses import StreamingResponse

inspections_router = APIRouter(
    prefix='/api/inspections',
    tags=['Inspection']
)


deviations_router = APIRouter(
    prefix='/api/inspections/{inspection_id}/deviations',
    tags=['Deviation']
)

deviation_domains_router = APIRouter(
    prefix='/api/deviation-domains',
    tags=['DeviationDomain']
)


# ----------Inspections----------
@inspections_router.post("/", response_model=InspectionResponse)
async def create_inspection(
        session: SessionDep,
        data: InspectionRequest,
        current_user: User = Depends(UserDependency([
            cfg.UserRoles.QUALITYCONTROLMANAGER,
            cfg.UserRoles.ADMIN,
            cfg.UserRoles.PRODUCTIONMANAGER
        ]))
) -> Inspection:
    return await InspectionDAO.create(
        user_creator_id=current_user.id,
        created_date=datetime.now(),
        sector=data.sector,
        workshop_manager_id=data.workshop_manager_id,
        session=session
    )


@inspections_router.get(
    "/",
    response_model=InspectionsPaginateResponse
)
async def get_inspections(
    session: SessionDep,
    page: int = Query(
        1,
        ge=1,
        description="Номер страницы"
    ),
    page_size: int = Query(
        -1,
        ge=-1,
        le=100,
        description="Количество элементов на странице"
    ),
    sector: Optional[int] = Query(
        None, description="Фильтр по сектору"
    ),
    query: Optional[str] = Query(None, description="Поиск"),
    selected_date: Optional[date] = Query(
        None, description="Фильтр по дате (формат YYYY-MM-DD)"
    ),
    workshop_manager_id: Optional[int] = Query(
        None, description="Фильтр по менеджеру"
    ),
    date_sort: Optional[bool] = Query(
        True,
        description="""
            Если True, то сортировка по дате (сначала новые),
            если False, то сортировка по дате (сначала старые)
        """
    ),
    archive: Optional[bool] = Query(False, description="Архивный контроль"),
    _: User = Depends(
        UserDependency([
            cfg.UserRoles.QUALITYCONTROLMANAGER,
            cfg.UserRoles.ADMIN,
            cfg.UserRoles.PRODUCTIONMANAGER
        ])
    )
) -> PagePaginate:
    inspections = await InspectionDAO.inspection_paginate(
        page=page,
        page_size=page_size,
        search_query=query,
        sector=sector,
        date_sort=date_sort,
        selected_date=selected_date,
        workshop_manager_id=workshop_manager_id,
        session=session
    )
    if archive:
        now = datetime.now()
        inspections.values = filter(  # noqa
            lambda x: x.created_date < datetime(now.year, now.month, now.day),
            inspections.values
        )

    return inspections


@inspections_router.get("/stat", response_model=InspectionStatisticResponse)
async def get_inspection_stat(
        session: SessionDep,
        date_start: Optional[datetime] = Query(
            None, description="Фильтр по дате начала"
        ),
        date_end: Optional[datetime] = Query(
            None, description="Фильтр по дате конца"
        ),
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> dict:
    values = await InspectionDAO.get_stat(
        date_start=date_start,
        date_end=date_end,
        session=session
    )
    return {"values": values}


@inspections_router.get("/{inspection_id}", response_model=InspectionResponse)
async def get_inspection(
        session: SessionDep,
        inspection_id: UUID,
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> Inspection:
    return await InspectionDAO.get(
        session=session,
        id=inspection_id
    )


@inspections_router.put(
    "/{inspection_id}",
    response_model=InspectionResponse
)
async def update_inspection(
        session: SessionDep,
        inspection_id: UUID,
        data: InspectionRequest,
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> Inspection:
    return await InspectionDAO.update(
        id=inspection_id,
        sector=data.sector,
        workshop_manager_id=data.workshop_manager_id,
        session=session
    )


@inspections_router.delete(
    "/{inspection_id}",
    response_model=InspectionResponse
)
async def delete_inspection(
        session: SessionDep,
        inspection_id: UUID,
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> Inspection:
    inspection = await InspectionDAO.delete(
        id=inspection_id,
        session=session
    )
    await minio_client.delete_minio_photo(
        bucket=cfg.MinIOBucketNames.QuantityControl.value,
        path=f'inspection/{inspection_id}'
    )
    return inspection


@inspections_router.delete("/", response_model=StatusSchema)
async def delete_many_inspections(
    session: SessionDep,
    inspection_data: InspectionDeleteRequest,
    _: User = Depends(
        UserDependency([
            cfg.UserRoles.QUALITYCONTROLMANAGER,
            cfg.UserRoles.ADMIN,
            cfg.UserRoles.PRODUCTIONMANAGER
        ])
    )
) -> StatusSchema:
    await InspectionDAO.delete_many(
        ids=inspection_data.ids,
        session=session
    )
    for inspection_id in inspection_data.ids:
        await minio_client.delete_minio_photo(
            bucket=cfg.MinIOBucketNames.QuantityControl.value,
            path=f'inspection/{inspection_id}'
        )
    return StatusSchema(status_code=200)


# ----------Deviations----------
@deviations_router.post(
    "/",
    response_model=DeviationResponse
)
async def create_deviation(
        session: SessionDep,
        data: DeviationRequest,
        inspection_id: UUID,
        _: User = Depends(UserDependency([
            cfg.UserRoles.QUALITYCONTROLMANAGER,
            cfg.UserRoles.ADMIN,
            cfg.UserRoles.PRODUCTIONMANAGER
        ]))
) -> Deviation:
    deviation = await DeviationDAO.create(
        inspection_id=inspection_id,
        type=data.type,
        deviation_domain_id=data.deviation_domain_id,
        description=data.description,
        session=session
    )
    if data.photo_names:
        presigned_links = await minio_client.put_presign_links(
            bucket=cfg.MinIOBucketNames.QuantityControl.value,
            path=f'inspection/{inspection_id}/{deviation.id}',
            photo_names=data.photo_names
        )
        deviation.photo_presign_links = presigned_links
    return deviation


@deviations_router.get(
    "/",
    response_model=DeviationsPaginateResponse
)
async def get_deviations(
        session: SessionDep,
        inspection_id: UUID,
        page: int = Query(
            1,
            ge=1,
            description="Номер страницы"
        ),
        page_size: int = Query(
            -1,
            ge=-1,
            le=100,
            description="Количество элементов на странице"
        ),
        deviation_domain_id: UUID = Query(
            None, description="Фильтр по области отклонения"
        ),
        query: Optional[str] = Query(None, description="Поиск"),
        type_sort: Optional[bool] = Query(
            True,
            description="""
                Если True, то сортировка по типу Z->A,
                если False, то сортировка по типу A->Z
            """
        ),
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> PagePaginate:
    return await DeviationDAO.deviation_paginate(
        page=page,
        page_size=page_size,
        search_query=query,
        inspection_id=inspection_id,
        deviation_domain_id=deviation_domain_id,
        type_sort=type_sort,
        session=session
    )


@deviations_router.get(
    "/{deviation_id}",
    response_model=DeviationResponse
)
async def get_deviation(
        session: SessionDep,
        inspection_id: UUID,
        deviation_id: UUID,
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> Deviation:
    deviation = await DeviationDAO.get(
        id=deviation_id,
        session=session
    )
    presign_links = await minio_client.get_presign_links(
        bucket=cfg.MinIOBucketNames.QuantityControl.value,
        path=f'inspection/{inspection_id}/{deviation_id}'
    )
    deviation.photo_presign_links = presign_links
    return deviation


@deviations_router.put(
    "/{deviation_id}",
    response_model=DeviationResponse
)
async def update_deviation(
        session: SessionDep,
        inspection_id: UUID,
        deviation_id: UUID,
        data: DeviationRequest,
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> Deviation:
    return await DeviationDAO.update(
        id=deviation_id,
        type=data.type,
        deviation_domain_id=data.deviation_domain_id,
        description=data.description,
        session=session
    )


@deviations_router.delete(
    "/{deviation_id}",
    response_model=DeviationResponse
)
async def delete_deviation(
        session: SessionDep,
        inspection_id: UUID,
        deviation_id: UUID,
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> Deviation:
    deviation = await DeviationDAO.delete(
        id=deviation_id,
        session=session
    )
    await minio_client.delete_minio_photo(
        bucket=cfg.MinIOBucketNames.QuantityControl.value,
        path=f'inspection/{inspection_id}/{deviation_id}'
    )
    return deviation


@deviation_domains_router.get(
    "/{deviation_domain_id}",
    response_model=DeviationDomainResponse
)
async def get_deviation_domain(
        session: SessionDep,
        deviation_domain_id: UUID,
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> DeviationDomain:
    return await DeviationDomainDAO.get(
        id=deviation_domain_id,
        session=session
    )


@deviation_domains_router.get(
    "/",
    response_model=DeviationDomainPaginateResponse
)
async def get_deviation_domains(
        session: SessionDep,
        page: int = Query(
            1,
            ge=1,
            description="Номер страницы"
        ),
        page_size: int = Query(
            -1,
            ge=-1,
            le=100,
            description="Количество элементов на странице"
        ),
        query: Optional[str] = Query(None, description="Поиск"),
        inspection_id: Optional[UUID] = Query(
            None,
            description="Если показывать количество, то для какой инспекции"
        ),
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> PagePaginate:
    return await DeviationDomainDAO.deviation_domain_paginate(
        page=page,
        page_size=page_size,
        search_query=query,
        inspection_id=inspection_id,
        session=session
    )


@deviation_domains_router.post(
    "/",
    response_model=DeviationDomainResponse
)
async def create_deviation_domain(
        session: SessionDep,
        data: DeviationDomainRequest,
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> DeviationDomain:
    return await DeviationDomainDAO.create(
        name=data.name,
        description=data.description,
        session=session
    )


@deviation_domains_router.put(
    "/{deviation_domain_id}",
    response_model=DeviationDomainResponse
)
async def update_deviation_domain(
        session: SessionDep,
        deviation_domain_id: UUID,
        deviation_domain_data: DeviationDomainRequest,
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> DeviationDomain:
    return await DeviationDomainDAO.update(
        id=deviation_domain_id,
        name=deviation_domain_data.name,
        description=deviation_domain_data.description,
        session=session
    )


@deviation_domains_router.delete(
    "/{deviation_domain_id}",
    response_model=DeviationDomainResponse
)
async def delete_deviation_domain(
        session: SessionDep,
        deviation_domain_id: UUID,
        _: User = Depends(
            UserDependency([
                cfg.UserRoles.QUALITYCONTROLMANAGER,
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> DeviationDomain:
    return await DeviationDomainDAO.delete(
        id=deviation_domain_id,
        session=session
    )


@inspections_router.get("/stats/excel")
async def get_inspection_stats(
    session: SessionDep,
    date_start: datetime = Query(..., description="Дата начала отчёта"),
    date_end: datetime = Query(default=None, description="Дата окончания"),
    sector: Optional[int] = Query(None, description="Сектор"),
    _: User = Depends(
        UserDependency([
            cfg.UserRoles.QUALITYCONTROLMANAGER,
            cfg.UserRoles.ADMIN,
            cfg.UserRoles.PRODUCTIONMANAGER
        ])
    )
) -> StreamingResponse:
    if date_start is not None:
        date_start = date_start.replace(
            hour=0, minute=0, second=0, microsecond=0
        )

    if date_end is not None:
        date_end = date_end.replace(
            hour=23, minute=59, second=59, microsecond=999999
        )

    output = await DeviationDAO.excel_stats_report(
        date_start=date_start,
        date_end=date_end,
        sector=sector,
        session=session
    )
    return StreamingResponse(
        output,
        media_type="application/"
                   "vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="reportrew.xlsx"'
        }
    )
