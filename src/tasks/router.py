from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from sqlalchemy import select

from src.authorization import UserDependency
from src.base_schemas import StatusSchema
from src.config import Config as cfg
from src.dao.models import Task, User
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.plans.dao import PlanDAO
from src.products.dao import ProductDAO
from src.tasks.dao import TaskDAO
from src.tasks.excel_creator import create_excel_tasks
from src.tasks.schemas import (
    TaskRearrangeRequest, TaskReorderRequest, TaskRequest, TaskResponse,
    TaskUpdatePlanRequest, TaskUpdateReorderRequest, TaskUpdateRequest,
    TaskUpdateStatusRequest, TasksDeleteMany, TasksReorderResponse,
    TasksResponse, TasksStatsResponse
)

task_router = APIRouter(prefix='/api/tasks', tags=['Tasks'])


@task_router.post("/", response_model=TaskResponse)
async def create_task(
    session: SessionDep,
    task_data: TaskRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Task:

    product = await ProductDAO.get(session=session, id=task_data.product_id)
    if product.measure == cfg.ProductMeasure.CTN:
        task_data.count_total = round(task_data.count_total)
    if task_data.workshop_cooking_id is None:
        task_data.workshop_cooking_id = product.workshop.id
    else:
        agreed_workshop_ids = [
            child_workshop.id
            for child_workshop in product.workshop.child_workshops
        ]
        agreed_workshop_ids.append(product.workshop_id)
        if task_data.workshop_cooking_id not in agreed_workshop_ids:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='Продукт не может выполняться в данном цехе'
            )

    plan = await PlanDAO.get(session=session, id=task_data.plan_id)
    tasks = (await TaskDAO.paginate(
        session=session,
        plan_id=task_data.plan_id,
        workshop_recipient_id=task_data.workshop_recipient_id,
        product_id=task_data.product_id
    )).values
    if tasks:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Такая задача уже существует"
        )
    if plan.status == cfg.ProductionStatuses.ARCHIVE:
        task = await TaskDAO.create(
            session=session,
            **task_data.model_dump(),
            count_planned=task_data.count_total,
            count_shipped=0,
            count_accepted=0,
            status=cfg.TaskStatuses.PLANNED
        )
    elif plan.status == cfg.ProductionStatuses.WORK:
        task = await TaskDAO.create(
            session=session,
            **task_data.model_dump(),
            count_planned=task_data.count_total,
            count_shipped=0,
            count_accepted=0,
            status=cfg.TaskStatuses.WORK
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Запрещено создавать задачи по завершенному плану"
        )
    if task.product.workshop.is_queue:
        await TaskDAO.update_schedule_tasks(session=session, plan=plan)

    task.preparing_response()
    return task


@task_router.put("/reorders", response_model=TasksReorderResponse)
async def create_task_reorder(
    session: SessionDep,
    task_data: TaskReorderRequest,
    _=Depends(  # noqa
        UserDependency([
            cfg.UserRoles.ADMIN,
            cfg.UserRoles.WORKSHOPMANAGER,
            cfg.UserRoles.PRODUCTIONMANAGER
        ])
    )
) -> dict[str, list[Task | None]]:
    return await TaskDAO.create_tasks_reorder(
        session=session,
        products_info=task_data.products_list,
        workshop_recipient_id=task_data.workshop_recipient_id,
        plan_id=task_data.plan_id
    )


@task_router.put("/archive-close", response_model=StatusSchema)
async def close_archive_tasks(
    session: SessionDep,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> StatusSchema:
    tasks = (await TaskDAO.paginate(
        session=session, status=cfg.TaskStatuses.ARCHIVE)).values
    tasks_values = [{"id": task.id, "status": cfg.TaskStatuses.CLOSED}
                    for task in tasks]
    await TaskDAO.update_many(session=session, values_list=tasks_values)
    return StatusSchema(status_code=200)


@task_router.put("/rearrange", response_model=TasksResponse)
async def rearrange_tasks(
    session: SessionDep,
    task_data: TaskRearrangeRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> PagePaginate:
    return await TaskDAO.rearrange(
        session=session,
        arrangement=task_data.arrangement,
        workshop_id=task_data.workshop_id,
        plan_id=task_data.plan_id
    )


@task_router.put("/{task_id}", response_model=TaskResponse)
async def update_task(
    session: SessionDep,
    task_id: str,
    task_data: TaskUpdateRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Task:

    task = await TaskDAO.get(session=session, id=task_id)
    if task_data.count_total:
        if task.product.measure == cfg.ProductMeasure.CTN:
            task_data.count_total = round(task_data.count_total)
        if task.status not in [cfg.TaskStatuses.CLOSED,
                               cfg.TaskStatuses.ARCHIVE]:
            if task.status == cfg.TaskStatuses.PLANNED:
                task = await TaskDAO.update(
                    session=session,
                    id=task_id,
                    count_total=task_data.count_total,
                    count_planned=task_data.count_total
                )
            else:
                if (task.count_shipped + task.count_accepted >
                        task_data.count_total):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Количество продукции, которая уже отправлена, "
                               "больше, чем вы пытаетесь установить в задаче."
                    )
                elif task.count_accepted == task_data.count_total:
                    task = await TaskDAO.update(
                        session=session,
                        id=task_id,
                        count_total=task_data.count_total,
                        count_planned=task_data.count_total,
                        status=cfg.TaskStatuses.DONE
                    )
                elif task.status == cfg.TaskStatuses.DONE:
                    task = await TaskDAO.update(
                        session=session,
                        id=task_id,
                        count_total=task_data.count_total,
                        count_planned=task_data.count_total,
                        status=cfg.TaskStatuses.WORK
                    )
                else:
                    task = await TaskDAO.update(
                        session=session,
                        id=task_id,
                        count_total=task_data.count_total,
                        count_planned=task_data.count_total
                    )
            await TaskDAO.update_schedule_tasks(
                session=session,
                plan=task.plan
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Запрещено редактировать завершенные задачи"
            )
    if (task_data.workshop_cooking_id and
            task_data.workshop_cooking_id != task.workshop_cooking_id):
        task = await TaskDAO.update_workshop_cooking_id(
            session=session,
            task=task,
            workshop_cooking_id=task_data.workshop_cooking_id
        )
    if task_data.start_datetime:
        await TaskDAO.update(
            session=session,
            id=task_id,
            start_datetime=task_data.start_datetime
        )
    if task_data.end_datetime:
        await TaskDAO.update(
            session=session,
            id=task_id,
            end_datetime=task_data.end_datetime
        )
    if task_data.comment:
        await TaskDAO.update(
            session=session,
            id=task_id,
            comment=task_data.comment
        )
    if task.product.workshop.is_queue:
        await TaskDAO.update_schedule_tasks(session=session, plan=task.plan)
    task = await TaskDAO.get(session=session, id=task.id)
    task.preparing_response()
    return task


@task_router.put("/", response_model=TaskResponse)
async def update_task_reorder(
    session: SessionDep,
    task_data: TaskUpdateReorderRequest,
    current_user: User = Depends(UserDependency([
        cfg.UserRoles.ADMIN,
        cfg.UserRoles.WORKSHOPMANAGER,
        cfg.UserRoles.PRODUCTIONMANAGER
    ]))
) -> Task:

    task = await TaskDAO.update_task(
        session=session, task_data=task_data, current_user=current_user
    )

    task.preparing_response()
    return task


@task_router.put("/{task_id}/status", response_model=TaskResponse)
async def update_task_status(
    session: SessionDep,
    task_id: str,
    task_data: TaskUpdateStatusRequest,
    user: User = Depends(UserDependency([
        cfg.UserRoles.ADMIN,
        cfg.UserRoles.WORKSHOPMANAGER,
        cfg.UserRoles.PRODUCTIONMANAGER
    ]))
) -> Task:

    task = await TaskDAO.get(session=session, id=task_id)
    if task_data.status:
        if ((task.status == cfg.TaskStatuses.ARCHIVE and task_data.status == cfg.TaskStatuses.CLOSED and user.role == cfg.UserRoles.ADMIN) # noqa
            or (task.status == cfg.TaskStatuses.PAUSED and task_data.status == cfg.TaskStatuses.WORK) # noqa
            or (task.status == cfg.TaskStatuses.WORK and task_data.status == cfg.TaskStatuses.PAUSED)): # noqa
            await TaskDAO.update(
                session=session,
                id=task.id,
                status=task_data.status
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f'Недопустимая смена статуса {task.status}')
        task.status = task_data.status
    elif task_data.is_started is not None:
        data = {
            "id": task.id,
            "is_started": task_data.is_started
        }
        if task_data.is_started:
            data["fact_start_datetime"] = datetime.now().replace(
                second=0, microsecond=0
            )
        else:
            data["fact_runtime"] = (
                task.fact_runtime + (
                    datetime.now().replace(second=0, microsecond=0) -
                    task.fact_start_datetime
                )
            )
        task = await TaskDAO.update(session=session, **data)
    task.preparing_response()
    return task


@task_router.put("/{task_id}/plans", response_model=TaskResponse)
async def update_task_plan(
    session: SessionDep,
    task_id: str,
    task_data: TaskUpdatePlanRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Task:

    task = await TaskDAO.get(session=session, id=task_id)

    if task.status == cfg.TaskStatuses.ARCHIVE:
        await TaskDAO.update(
            session=session,
            id=task.id,
            plan_id=task_data.plan_id
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Недопустимая смена плана')
    task.plan_id = task_data.plan_id
    task.preparing_response()
    return task


@task_router.get("/", response_model=TasksResponse)
async def get_tasks(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    workshop_id: Optional[int] = Query(
        None, description="Фильтр по цеху приготовления"
    ),
    workshop_ids: Optional[str] = Query(
        None, description="Фильтр по цехам приготовления"
    ),
    workshop_recipient_id: Optional[int] = Query(
        None, description="Фильтр по цеху назначения"
    ),
    on_going: Optional[bool] = Query(None, description="Тип план"),
    statuses: Optional[str] = Query(
        None, description="Фильтр по статусу"
    ),
    status: Optional[str] = Query(
        None, description="Фильтр по статусу"
    ),
    plan_id: Optional[int] = Query(
        None, description="Фильтр по плану"
    ),
    without_plan: Optional[bool] = Query(
        True, description="Включить задачи без плана"
    ),
    query: Optional[str] = Query(None, description="Поиск"),
    alphabet_sort: Optional[bool] = Query(
        True, description="""
            Если True, то сортировка в алфавитном порядке,
            если False, то сортировка в обратном алфавитном порядке
        """
    ),
    shipment_date: Optional[datetime] = Query(
        None, description="Дата отгрузки"
    ),
    distribution: Optional[str] = Query(
        None, description="Распределительный центр"
    ),
    _=Depends(UserDependency()) # noqa
) -> Any:
    if statuses:
        statuses = statuses.split(',')
    if workshop_ids is not None:
        workshop_ids = [int(n) for n in workshop_ids.split(',') if n]
    tasks_info = await TaskDAO.tasks_paginate(
        session=session,
        page=page,
        page_size=page_size,
        search_query=query,
        workshop_cooking_ids=workshop_ids,
        workshop_cooking_id=workshop_id,
        workshop_recipient_id=workshop_recipient_id,
        statuses=statuses,
        status=status,
        on_going=on_going,
        plan_id=plan_id,
        without_plan=without_plan,
        alphabet_sort=alphabet_sort,
        shipment_date=shipment_date,
        distribution=distribution
    )
    tasks_info.values.sort(
        key=lambda task: (task.start_datetime is None, task.start_datetime)
    )
    total_stats = {measure.value: 0 for measure in cfg.ProductMeasure}
    progress_stats = {measure.value: 0 for measure in cfg.ProductMeasure}
    for task in tasks_info.values:
        task.preparing_response()
        if task.product.workshop_id != task.workshop_recipient_id:
            total_stats[task.product.measure] += task.count_planned
            progress_stats[task.product.measure] += (task.count_accepted +
                                                     task.count_shipped)
    tasks_info.total_stats = total_stats
    tasks_info.progress_stats = progress_stats

    return tasks_info


@task_router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    session: SessionDep,
    task_id: str,
    time_distribution: Optional[bool] = Query(
        False, description="Распределение по времени"
    ),
    _=Depends(UserDependency()) # noqa
) -> Task:
    task = await TaskDAO.get_task(
        session=session,
        task_id=task_id,
        time_distribution=time_distribution
    )
    task.preparing_response()
    return task


@task_router.get("/excel", response_model=None)
async def get_tasks_to_excel(
    session: SessionDep,
    workshop_id: Optional[int] = Query(
        None, description="Фильтр по цеху приготовления"
    ),
    workshop_ids: Optional[str] = Query(
        None, description="Фильтр по цехам приготовления"
    ),
    workshop_recipient_id: Optional[int] = Query(
        None, description="Фильтр по цеху назначения"
    ),
    on_going: Optional[bool] = Query(None, description="Тип план"),
    statuses: Optional[str] = Query(
        None, description="Фильтр по статусу"
    ),
    status: Optional[str] = Query(
        None, description="Фильтр по статусу"
    ),
    plan_id: Optional[int] = Query(
        None, description="Фильтр по плану"
    ),
    without_plan: Optional[bool] = Query(
        True, description="Включить задачи без плана"
    ),
    query: Optional[str] = Query(None, description="Поиск"),
    alphabet_sort: Optional[bool] = Query(
        True, description="""
        Если True, то сортировка в алфавитном порядке,
        если False, то сортировка в обратном алфавитном порядке
    """
    ),
    shipment_date: Optional[datetime] = Query(
        None, description="Дата отгрузки"
    ),
    distribution: Optional[str] = Query(
        None, description="Распределительный центр"
    ),
    _=Depends(UserDependency())  # noqa
) -> StreamingResponse:
    if statuses:
        statuses = statuses.split(',')
    if workshop_ids:
        workshop_ids = [int(n) for n in workshop_ids.split(',')]

    result = await TaskDAO.tasks_paginate(
        session=session,
        search_query=query,
        workshop_cookind_ids=workshop_ids,
        workshop_cooking_id=workshop_id,
        workshop_recipient_id=workshop_recipient_id,
        statuses=statuses,
        status=status,
        on_going=on_going,
        plan_id=plan_id,
        without_plan=without_plan,
        alphabet_sort=alphabet_sort,
        shipment_date=shipment_date,
        distribution=distribution
    )

    output = create_excel_tasks(result)

    # Генерируем имя файла с текущей датой и временем
    filename = f"tasks_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    # Возвращаем Excel файл как ответ
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument."
                   "spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


# Слишком тяжелый запрос, нужно переписать с выбором конкретных полей
@task_router.get("/{plan_id}/stats", response_model=TasksStatsResponse)
async def get_tasks_stats(
    session: SessionDep,
    plan_id: int,
    _=Depends(UserDependency([ # noqa
        cfg.UserRoles.PRODUCTIONMANAGER, cfg.UserRoles.ADMIN
    ]))
) -> PagePaginate:
    result = await TaskDAO.get_tasks_stats(session=session, plan_id=plan_id)
    return result


@task_router.delete("/{task_id}", response_model=TaskResponse)
async def delete_task(
    session: SessionDep,
    task_id: str,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Task:
    task = await TaskDAO.get(session=session, id=task_id)
    await TaskDAO.delete(session=session, id=task_id)
    if task.product.workshop.is_splitting:
        await TaskDAO.update_schedule_tasks(session=session, plan=task.plan)
    task.preparing_response()
    return task


@task_router.delete("/", response_model=TasksResponse)
async def delete_task_many(
    session: SessionDep,
    tasks_data: TasksDeleteMany,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> PagePaginate:
    query = select(Task).where(Task.id.in_(tasks_data.tasks_ids))
    tasks = await TaskDAO.paginate(session=session, base_query=query)
    await TaskDAO.delete_many(session=session, ids=tasks_data.tasks_ids)
    [task.preparing_response() for task in tasks.values]
    return tasks
