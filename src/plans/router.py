import urllib
from datetime import datetime
from io import BytesIO
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from src.authorization import UserDependency
from src.config import Config as cfg
from src.dao.models import Plan, User
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.minio.minio_client import minio_client
from src.orders.dao import OrderDAO
from src.plans.dao import PlanDAO
from src.plans.excel_report import (
    merge_excel_streams,
    plans_orders_report_excel,
    plans_workshops_report_excel
)
from src.plans.schemas import (
    PlanOrderResponse,
    PlanRequest,
    PlanResponse,
    PlanTableResponse,
    PlanUpdateRequest,
    PlansResponse,
    TimetableResponse,
    TransferPlanUpdateRequest,
    WorkshopsStatsResponse
)
from src.workshops.dao import WorkshopsDAO

from starlette.responses import StreamingResponse


plan_router = APIRouter(prefix='/api/plans', tags=['Plan'])


@plan_router.post("/", response_model=PlanOrderResponse)
async def create_plan(
        session: SessionDep,
        plan_data: PlanRequest,
        creator: User = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Plan:
    return await PlanDAO.create_plan(
        creator_id=creator.id,
        plan_data=plan_data,
        session=session
    )


@plan_router.get(
    "/report/excel",
    summary="Скачать отчёт по планам в Excel"
)
async def get_plans_orders_report_excel(
        session: SessionDep,
        date_start: datetime = Query(..., description="Дата начала отчётного периода"), # noqa
        date_end: datetime = Query(..., description="Дата окончания отчётного периода"), # noqa
        partition: Optional[bool] = Query(True, description="Разбивать ли отчёт по планам"), # noqa
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> StreamingResponse:
    main_page, partition_page = await PlanDAO.plans_order_report_excel(
        date_end=date_end,
        date_start=date_start,
        partition=partition,
        session=session
    )
    start_month = f"{date_start.month:02d}"
    start_day = f"{date_start.day:02d}"
    end_month = f"{date_end.month:02d}"
    end_day = f"{date_end.day:02d}"
    filename = f"заказы-{start_month}-{start_day}-{end_month}-{end_day}.xlsx"

    output = plans_orders_report_excel(
        main_page=main_page,
        partition_page=partition_page
    )
    return StreamingResponse(
        output,
        media_type="application/"
                   "vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition":
                f"attachment; filename*=UTF-8''{urllib.parse.quote(filename)}"
        }
    )


@plan_router.get(
    "/{plan_id}/workshops-report/excel",
    summary="Скачать отчёт по плану в Excel"
)
async def get_plans_workshops_excel(
        session: SessionDep,
        plan_id: int,
        workshop_id: Optional[int] = Query(
            default=None,
            description="id цехов назначения"
        ),
        workshop_partition: Optional[bool] = Query(
            default=True,
            description="Разбиение по цехам назначения"
        ),
        _: User = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER]))  # noqa
) -> StreamingResponse:
    workshops_report = await PlanDAO.workshops_report(
        plan_id=plan_id,
        session=session
    )
    output_workshop_stats = plans_workshops_report_excel(
        workshops_report=workshops_report
    )
    partition = False
    output_prod_dist = await PlanDAO.excel_report(
        workshop_id=workshop_id,
        partition=partition,
        workshop_partition=workshop_partition,
        plan_id=plan_id,
        session=session
    )
    main_page, partition_page = await PlanDAO.plans_order_report_excel(
        session=session,
        partition=partition,
        plan_id=plan_id
    )

    output_order_report = plans_orders_report_excel(
        main_page=main_page,
        partition_page=partition_page
    )

    merged = merge_excel_streams(
        output_workshop_stats,
        output_order_report,
        output_prod_dist
    )

    merged.seek(0)
    wb = load_workbook(merged)
    for ws in wb.worksheets:
        for col_cells in ws.columns:
            max_length = 0
            for cell in col_cells:
                if cell.value is not None:
                    length = len(str(cell.value))
                    if length > max_length:
                        max_length = length
            col_letter = get_column_letter(col_cells[0].column)
            ws.column_dimensions[col_letter].width = max_length + 2

    output_stream = BytesIO()
    wb.save(output_stream)
    output_stream.seek(0)
    plan = await PlanDAO.get(session=session, id=plan_id)
    if workshop_id is not None:
        workshop = await WorkshopsDAO.get(session=session, id=workshop_id)
        filename = (f"Отчет-цеха-"
                    f"{workshop.name}"
                    f"-План"
                    f"-{plan.code}.xlsx")
    else:
        filename = (f"Отчет-цехов"
                    f"-План"
                    f"-{plan.code}.xlsx")
    headers = {
        "Content-Disposition":
            f"attachment; filename*=UTF-8''{urllib.parse.quote(filename)}"
    }
    return StreamingResponse(
        output_stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", # noqa
        headers=headers
    )


@plan_router.get("/", response_model=PlansResponse)
async def get_plans(
        session: SessionDep,
        page: int = Query(1, ge=1, description="Номер страницы"),
        page_size: int = Query(
            -1, ge=-1, le=100, description="Количество элементов на странице"
        ),
        status: Optional[str] = Query(
            None, description="Фильтр по статусу"
        ),
        execution_date: Optional[datetime] = Query(
            None, description="Дата исполнения"
        ),
        alphabet_sort: Optional[bool] = Query(
            True, description="""
                Если True, то сортировка в алфавитном порядке,
                если False, то сортировка в обратном алфавитном порядке
            """
        ),
        include_orders: Optional[bool] = Query(
            True, description="Включить заказы в ответ"
        ),
        _=Depends(UserDependency( # noqa
            [cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER, cfg.UserRoles.PRODUCTIONMANAGER] # noqa
        )) # noqa
) -> PagePaginate:
    return await PlanDAO.paginate(
        page=page,
        page_size=page_size,
        include_nullable=False,
        status=status,
        execution_date=execution_date,
        alphabet_sort=alphabet_sort,
        include_orders=include_orders,
        session=session
    )


@plan_router.get(
    "/{plan_id}/workshop-stats",
    response_model=WorkshopsStatsResponse
)
async def get_workshop_stats(
    session: SessionDep,
    plan_id: int,
    include_prices: Optional[bool] = Query(
        default=False, description="Включать цену"
    ),
    _: User = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> dict:
    return await PlanDAO.get_workshop_stats(
        session=session, include_prices=include_prices, plan_id=plan_id
    )


@plan_router.get("/{plan_id}", response_model=PlanOrderResponse)
async def get_plan(
        session: SessionDep,
        plan_id: int,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Plan:
    plan = await PlanDAO.get_with_order_statistic(
        session=session,
        plan_id=plan_id
    )
    orders = (await OrderDAO.paginate(session=session, plan_id=plan_id)).values
    plan.count_total = sum([order.count for order in orders])
    plan.distribution_count_total = sum(
        distribution.count for order in orders
        if order.distributions for distribution in order.distributions
    )
    return plan


@plan_router.put("/transfer-tasks", response_model=PlanOrderResponse)
async def transfer_tasks(
    session: SessionDep,
    transfer_tasks_data: TransferPlanUpdateRequest,
    modifier: User = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Plan:
    await PlanDAO.transfer_tasks_to_new_plan(
        transfer_tasks_data=transfer_tasks_data,
        session=session
    )
    return await PlanDAO.get(
        session=session,
        id=transfer_tasks_data.new_plan_id
    )


@plan_router.put("/{plan_id}", response_model=PlanOrderResponse)
async def update_plan(
    session: SessionDep,
    plan_id: int,
    plan_data: PlanUpdateRequest,
    modifier: User = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Plan | None:
    plan = await PlanDAO.get(session=session, id=plan_id)
    if plan_data.execution_date:
        if plan.status != cfg.ProductionStatuses.ARCHIVE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Изменить план можно только в статусе запланирован"
            )
    if plan_data.status:
        if (plan.status == cfg.ProductionStatuses.ARCHIVE and
                plan_data.status == cfg.ProductionStatuses.WORK):
             return await PlanDAO.update_plan_status_work( # noqa
                session=session, # noqa
                plan_id=plan_id,
                modifier_id=modifier.id
            ) # noqa
        elif (plan.status == cfg.ProductionStatuses.WORK and
              plan_data.status == cfg.ProductionStatuses.DONE):
            return await PlanDAO.update_plan_status_done(
                session=session,
                plan=plan,
                modifier_id=modifier.id
            )
        elif plan.status != plan_data.status:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Недопустимый переход статуса"
            )
    else:
        return await PlanDAO.update(
            session=session,
            id=plan_id,
            **plan_data.dict(exclude_unset=True)
        )
    return None


@plan_router.get("/minio-report/{report_id}")
async def get_minio_report(
        session: SessionDep,
        report_id: str,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> StreamingResponse:
    file = await minio_client.get(session=session, sesfile_id=report_id)
    _, filename = report_id.split(":", 1)
    return StreamingResponse(
        file,
        media_type="application/vnd.openxmlformats-officedocument."
                   "spreadsheetml.sheet",
        headers={
            # Используем RFC 5987 для поддержки Unicode в заголовках
            "Content-Disposition": f"attachment; filename*=UTF-8''"
                                   f"{urllib.parse.quote(filename)}"
        }
    )


@plan_router.get("/{plan_id}/products-dist", response_model=PlanTableResponse)
async def get_table_plan(
    session: SessionDep,
    plan_id: int,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> dict:
    plan_ids = [plan_id]
    return await PlanDAO.get_products_dist(session=session, plan_ids=plan_ids)


@plan_router.get("/products-distribution/excel", response_model=None) # noqa
async def excel_stub(
        session: SessionDep,
        workshop_id: Optional[int] = Query(default=None, description="ID цеха"), # noqa
        date_start: datetime = Query(description="Дата начала отчетного периода"), # noqa
        date_end: datetime = Query(description="Дата окончания отчетного периода"), # noqa
        partition: Optional[bool] = Query(default=True, description="Разбиение"), # noqa
        workshop_partition: Optional[bool] = Query(default=False, description="Разбиение на цеха назначения"), # noqa
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER]))  # noqa
) -> StreamingResponse:
    output = await PlanDAO.excel_report(
        workshop_id=workshop_id,
        date_start=date_start,
        date_end=date_end,
        partition=partition,
        workshop_partition=workshop_partition,
        session=session
    )
    start_month = f"{date_start.month:02d}"
    start_day = f"{date_start.day:02d}"
    end_month = f"{date_end.month:02d}"
    end_day = f"{date_end.day:02d}"
    filename=(f"Расход-сырья-пф-" # noqa
              f"{start_month}-"
              f"{start_day}-"
              f"{end_month}-"
              f"{end_day}.xlsx")
    return StreamingResponse(
        output,
        media_type="application/"
                   "vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition":
                f"attachment; filename*=UTF-8''{urllib.parse.quote(filename)}"
        }
    )


@plan_router.delete("/{plan_id}", response_model=PlanResponse)
async def delete_plan(
        session: SessionDep,
        plan_id: int,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Plan:
    plan = await PlanDAO.get(id=plan_id, session=session)
    if plan.status == cfg.ProductionStatuses.WORK:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Можно удалять заказ только с статусом "
                   f"{cfg.ProductionStatuses.ARCHIVE.value}."
        )
    await PlanDAO.delete(id=plan_id, session=session)
    return plan


@plan_router.get(
    "/{plan_id}/timetable",
    response_model=TimetableResponse,
)
async def get_timetable(
        plan_id: int,
        search: Optional[str] = Query(
            None,
            description="Поиск по названию продукта"
        ),
        workshop_cooking_id: Optional[int] = Query(
            None,
            description="id цеха-отправителя"
        ),
        workshop_recipient_id: Optional[int] = Query(
            None,
            description="id цеха-получателя"
        ),
        return_none: bool = Query(
            True,
            description=(
                "Вернуть записи без времени подачи "
                "(True — да, False — нет)"
            ),
        ),
        _=Depends(UserDependency([ # noqa
            cfg.UserRoles.ADMIN,
            cfg.UserRoles.WORKSHOPMANAGER
        ]))
) -> TimetableResponse:
    return await PlanDAO.get_plan_timetable(
        plan_id=plan_id,
        search=search,
        workshop_cooking_id=workshop_cooking_id,
        workshop_recipient_id=workshop_recipient_id,
        return_none=return_none,
    )
