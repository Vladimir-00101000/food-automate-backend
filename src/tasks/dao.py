from copy import deepcopy
from datetime import datetime
from typing import List, Optional

from asyncpg.pgproto.pgproto import timedelta

from fastapi import HTTPException, status

from sqlalchemy import Select, desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.config import Config as cfg
from src.dao.base import BaseDAO
from src.dao.models import (Order, Plan, Product, Task, TaskLogger, User,
                            Workshop)
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.products.dao import ProductDAO
from src.tasks.schemas import ProductReorder, TaskUpdateReorderRequest
from src.tasks.utils import (
    find_similar_tasks, insert_new_task, match_tasks, merge_new_task,
    serialize_create_task, serialize_update_task, time_to_timedelta
)
from src.techcards.techcard_tree import TechcardProductNode


class TaskDAO(BaseDAO[Task]):
    model = Task
    options = [
        selectinload(Task.product).selectinload(Product.workshop).selectinload(
            Workshop.parent_workshop),
        selectinload(Task.product).selectinload(Product.labour_hours),
        selectinload(Task.product).selectinload(
            Product.workshop_storage).selectinload(Workshop.parent_workshop),
        selectinload(Task.product).selectinload(
            Product.importance_line).selectinload(Workshop.parent_workshop),
        selectinload(Task.workshop_cooking).selectinload(
            Workshop.parent_workshop),
        selectinload(Task.workshop_recipient).selectinload(
            Workshop.parent_workshop),
        selectinload(Task.plan).selectinload(Plan.orders).selectinload(
            Order.distributions),
        selectinload(Task.plan).selectinload(Plan.orders).selectinload(
            Order.techcard),
        selectinload(Task.plan).selectinload(Plan.orders).selectinload(
            Order.product),
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_tasks_time_distribution(
            cls,
            session: SessionDep | AsyncSession,
            task: Task
    ) -> List:
        query = text("""
            SELECT DISTINCT ON (t.id, t2.id)
                t.id,
                t2.id AS parent_task_id,
                p.id AS product_id,
                p.name AS product_name,
                p.measure,
                w.id AS workshop_id,
                w.name AS workshop_name,
                t2.count_total,
                t2.start_datetime,
                t2.distribution,
                t2.shipment_date,
                CASE
                    WHEN tp2.count = 0 THEN NULL
                    ELSE tp.count / tp2.count
                END AS coefficient
            FROM tasks t
            JOIN techcardproducts tp ON t.product_id = tp.product_id
            JOIN techcardproducts tp2 ON tp.parent_id = tp2.id
            JOIN tasks t2 ON t2.product_id = tp2.product_id
            JOIN products p ON t2.product_id = p.id
            JOIN workshops w ON t2.workshop_cooking_id = w.id
            WHERE t.id::text = :task_id AND t2.plan_id = :plan_id
            ORDER BY t.id, t2.id
        """).bindparams(task_id=task.id, plan_id=task.plan_id)

        result = await session.execute(query)
        tasks_time_distribution = result.mappings().all()

        time_distribution = []

        for task in tasks_time_distribution:
            if task['coefficient'] is None:
                continue

            time_distribution_data = {
                "task": {
                    "id": str(task['parent_task_id']),
                    "product": {
                        "id": task['product_id'],
                        "name": task['product_name'],
                        "measure": task['measure']
                    },
                    "workshop": {
                        "id": task['workshop_id'],
                        "name": task['workshop_name']
                    },
                    "distribution": task['distribution'],
                    "shipment_date": task['shipment_date'],
                    "start_datetime": task['start_datetime']
                },
                "count": round(task['coefficient'] * task['count_total'])
            }

            time_distribution.append(time_distribution_data)

        return time_distribution

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_sgp_product_count(
            cls,
            session: SessionDep | AsyncSession
    ) -> dict:
        query = text("""\
        SELECT t.product_id, t2.count FROM techcardproducts \
        t JOIN techcardproducts t2 ON t2.parent_id = t.id \
        WHERE t.parent_id IS null;""")

        result = await session.execute(query)
        sgp_product_count_db = result.mappings().all()

        sgp_product_count = {}

        for row in sgp_product_count_db:
            sgp_product_count[row['product_id']] = round(1 / row['count'])

        return sgp_product_count

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_task(
        cls,
        session: SessionDep | AsyncSession,
        task_id: str,
        time_distribution: bool = False,
    ) -> Task:
        from src.supplies.dao import SupplyDAO
        task = await cls.get(session=session, id=task_id)
        if (task.workshop_cooking.workshop_type ==
                cfg.WorkshopType.DELIVERYWORKSHOP):
            supplies = (await SupplyDAO.paginate(
                session=session,
                workshop_id=task.workshop_cooking_id,
                product_id=task.product_id,
                distribution=task.distribution,
                shipment_date=task.shipment_date
            )).values
            if supplies:
                task.supply_count_stock = supplies[0].count_stock
        if time_distribution:
            time_distribution = await cls.get_tasks_time_distribution(
                session=session,
                task=task
            )
            time_distribution.sort(
                key=lambda x: x['task']['start_datetime']
                if x['task']['start_datetime'] is not None
                else datetime.max
            )
            task.time_distribution = time_distribution
        return task

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def tasks_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            alphabet_sort: bool = True,
            base_query: Optional[Select] = None,
            **filters: dict
    ) -> PagePaginate:
        from src.plans.dao import PlanDAO
        from src.supplies.dao import SupplyDAO
        # Удаляем None значения из фильтров
        filters = {k: v for k, v in filters.items() if v is not None}

        if base_query is not None:
            query = base_query
        else:
            query = select(cls.model)

        if 'on_going' in filters:
            if filters['on_going']:
                plans = (await PlanDAO.paginate(
                    session=session,
                    status=cfg.ProductionStatuses.WORK
                )).values
                if plans:
                    plan_ids = [plan.id for plan in plans]
                    query = query.where(cls.model.plan_id.in_(plan_ids))
                else:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail='Не существует планов в работе'
                    )
        if 'statuses' in filters:
            query = query.where(cls.model.status.in_(filters['statuses']))
            del filters['statuses']

        query = query.join(Product, cls.model.product_id == Product.id)

        if search_query:
            query_text = f"%{search_query.strip().lower()}%"
            query = query.where(func.lower(Product.name).like(query_text))

        if 'workshop_cooking_ids' in filters:
            # Фильтруем только по workshop_id продукта
            query = query.where(
                Task.workshop_cooking_id.in_(filters['workshop_cooking_ids']))
            del filters['workshop_cooking_ids']
            if 'workshop_cooking_id' in filters:
                del filters['workshop_cooking_id']
        elif 'workshop_cooking_id' in filters:
            # Фильтруем только по workshop_cooking_id
            query = query.where(
                Task.workshop_cooking_id == filters['workshop_cooking_id'])
            del filters['workshop_cooking_id']
        if alphabet_sort:
            query = query.order_by(func.lower(Product.name))
        else:
            query = query.order_by(desc(func.lower(Product.name)))

        # workshop_recipient_id остается в filters и будет обработан в базовом
        # методе paginate через стандартную фильтрацию

        tasks = await cls.paginate(
            session=session,
            page=page,
            page_size=page_size,
            include_nullable=False,
            base_query=query,
            **filters
        )
        supplies = None
        for task in tasks.values:
            if (task.workshop_cooking.workshop_type ==
                    cfg.WorkshopType.DELIVERYWORKSHOP):
                if not supplies:
                    supplies = (await SupplyDAO.paginate(
                        session=session,
                        workshop_id=task.workshop_cooking_id,
                    )).values
                for supply in supplies:
                    if (supply.product_id == task.product_id and
                            supply.distribution == task.distribution and
                            supply.shipment_date == task.shipment_date):
                        task.supply_count_stock = supply.count_stock
                        break
        sgp_product_count = await cls.get_sgp_product_count(
            session=session
        )
        for task in tasks.values:
            if task.product_id in sgp_product_count:
                task.pcg_in_ctn = sgp_product_count[task.product_id]
        return tasks

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_task(
            cls,
            session: SessionDep | AsyncSession,
            task_data: TaskUpdateReorderRequest,
            current_user: User
    ) -> Task:
        product = await ProductDAO.get(
            session=session,
            id=task_data.product_id
        )
        if product.measure == cfg.ProductMeasure.CTN:
            task_data.count_reorder = round(task_data.count_reorder)
        query = (select(cls.model)
                 .where(cls.model.status.in_([cfg.TaskStatuses.WORK,
                                              cfg.TaskStatuses.PAUSED,
                                              cfg.TaskStatuses.DONE])))
        tasks = (await cls.paginate(
            session=session,
            base_query=query,
            product_id=task_data.product_id,
            workshop_recipient_id=task_data.workshop_recipient_id
        )).values
        if not tasks:
            task = await cls.create(
                session=session,
                count_total=task_data.count_reorder,
                workshop_cooking_id=product.workshop_id,
                count_shipped=0,
                count_accepted=0,
                status=cfg.TaskStatuses.WORK,
                product_id=task_data.product_id,
                workshop_recipient_id=task_data.workshop_recipient_id
            )
        else:
            task = tasks[0]
            if task.status in [cfg.TaskStatuses.WORK, cfg.TaskStatuses.DONE]:
                await cls.update(
                    session=session,
                    id=task.id,
                    status=cfg.TaskStatuses.WORK,
                    count_total=task.count_total + task_data.count_reorder
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f'Недопустимый дозаказ из задачи в статусе '
                           f'{task.status}')
        await TaskLoggerDAO.create(
            session=session,
            task_id=task.id,
            user_id=current_user.id,
            action=cfg.TaskAction.REORDER,
            comment=task_data.comment
        )
        return task

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def get_cur_plan_tasks_structure(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int = None,
            planned_tasks: list = None,
            include_schedule: bool = False,
            include_product_importance: bool = False,
            **values: object
    ) -> dict[tuple[int, Optional[int], int, Optional[str], Optional[datetime]], dict]:  # noqa

        if planned_tasks is None:
            planned_tasks = (await cls.paginate(
                session=session,
                plan_id=plan_id,
                **values
            )).values

        # Dictionary formation {(workshop_recipient_id, product_id): {}}}
        plan_tasks = dict()
        for planned_task in planned_tasks:
            key = (
                planned_task.product_id, planned_task.workshop_recipient_id,
                planned_task.workshop_cooking_id,
                planned_task.distribution, planned_task.shipment_date
            )
            plan_tasks[key] = {
                'id':
                    planned_task.id,
                'plan_id':
                    planned_task.plan_id,
                'count_planned':
                    planned_task.count_planned,
                'count_total':
                    planned_task.count_total,
                'count_accepted':
                    planned_task.count_accepted,
                'count_shipped':
                    planned_task.count_shipped,
                'status':
                    planned_task.status,
                'workshop_recipient_id':
                    planned_task.workshop_recipient_id,
                'product_id':
                    planned_task.product_id,
                'workshop_cooking_id':
                    planned_task.workshop_cooking_id,
                'start_datetime':
                    planned_task.start_datetime,
                'end_datetime':
                    planned_task.end_datetime,
                'distribution':
                    planned_task.distribution,
                'importance':
                    planned_task.importance
            }
            if include_schedule:
                labour_hours = {
                    labour_hour.workshop_id: labour_hour.labour
                    for labour_hour in planned_task.product.labour_hours
                    if labour_hour.labour > 0
                }
                if (plan_tasks[key]['importance'] is None or
                        include_product_importance):
                    plan_tasks[key]['importance'] = (
                        planned_task.product.importance
                    )
                plan_tasks[key]['labour_hours'] = labour_hours
                plan_tasks[key]['importance_line_id'] = (
                    planned_task.product.importance_line_id
                )
                plan_tasks[key]['runtime'] = 0
                if planned_task.workshop_cooking_id in labour_hours:
                    plan_tasks[key]['runtime'] = (
                        planned_task.count_total /
                        labour_hours[planned_task.workshop_cooking_id]
                    )

        return plan_tasks

    @staticmethod
    async def process_techcard_product(
            tree: TechcardProductNode,
            coef: float,
            is_billet: bool
    ) -> dict:
        order_tasks = dict()

        async def process_node(
                node: TechcardProductNode,
                current_coef: float
        ) -> None:
            tp = node.techcard_product

            # Обрабатываем текущий узел
            if (tp.product.workshop.workshop_type !=
                    cfg.WorkshopType.DELIVERYWORKSHOP):
                t_key = None
                if is_billet:
                    if tp.product.is_billet:
                        t_key = (
                            tp.product_id,
                            tp.product.workshop_storage_id,
                            tp.product.workshop_id,
                            None, None
                        )
                    else:
                        t_key = (
                            tp.product_id,
                            tp.parent_techcard_product.product.workshop_id,
                            tp.product.workshop_id,
                            None, None
                        )
                elif (not tp.product.is_billet and
                      tp.parent_techcard_product.product.workshop.workshop_type !=  # noqa
                      cfg.WorkshopType.DELIVERYWORKSHOP):
                    t_key = (
                        tp.product_id,
                        tp.parent_techcard_product.product.workshop_id,
                        tp.product.workshop_id,
                        None, None
                    )
                if t_key:
                    if order_tasks.get(t_key):
                        if tp.product.measure == cfg.ProductMeasure.CTN:
                            order_tasks[t_key] += round(current_coef *
                                                        tp.count)
                        else:
                            order_tasks[t_key] += current_coef * tp.count
                    else:
                        if tp.product.measure == cfg.ProductMeasure.CTN:
                            order_tasks[t_key] = round(current_coef *
                                                       tp.count)
                        else:
                            order_tasks[t_key] = current_coef * tp.count

            # Если продукт заготовочный, останавливаем обход этой ветви
            if tp.product.is_billet:
                return

            # Рекурсивно обрабатываем дочерние элементы только для
            # не заготовочных продуктов
            for child in node.children:
                await process_node(child, current_coef)

        # Запускаем рекурсивную обработку с корневого узла
        await process_node(tree, coef)

        return order_tasks

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def get_order_tasks_structure(
        cls,
        session: SessionDep | AsyncSession,
        count: float,
        techcard_id: Optional[int] = None,
        product_id: Optional[int] = None,
        distribution: Optional[str] = None,
        shipment_date: Optional[datetime] = None,
    ) -> dict[tuple[int, Optional[int], int, Optional[str], Optional[datetime]], float]:  # noqa

        from src.techcards.dao import TechcardProductDAO

        order_tasks = dict()

        if distribution:
            main_techcard_product = (await TechcardProductDAO.paginate(
                session=session,
                parent_id=None,
                techcard_id=techcard_id
            )).values[0]

            t_key = (
                main_techcard_product.child_techcard_products[0].product_id,
                main_techcard_product.product.workshop_id,
                main_techcard_product.child_techcard_products[0].product.workshop_id,  # noqa
                distribution,
                shipment_date
            )
            order_tasks[t_key] = (
                count *
                main_techcard_product.child_techcard_products[0].count
            )
            if (main_techcard_product.child_techcard_products[0].product.measure ==  # noqa
                    cfg.ProductMeasure.CTN):
                order_tasks[t_key] = round(order_tasks[t_key])
            order_tasks[t_key] = (
                count * main_techcard_product.child_techcard_products[0].count
            )
            t_key = (
                main_techcard_product.product_id,
                None,
                main_techcard_product.product.workshop_id,
                distribution,
                shipment_date
            )
            order_tasks[t_key] = count
            if (main_techcard_product.product.measure ==
                    cfg.ProductMeasure.CTN):
                order_tasks[t_key] = round(order_tasks[t_key])
        elif techcard_id:
            is_billet = False
            main_techcard_product = (await TechcardProductDAO.paginate(
                session=session,
                parent_id=None,
                techcard_id=techcard_id
            )).values[0]
            tree = await TechcardProductDAO.get_tree(
                session=session,
                techcard_product=main_techcard_product
            )
            order_tasks = await TaskDAO.process_techcard_product(
                tree, count, is_billet
            )

        elif product_id:
            is_billet = True
            techcard_products = (await TechcardProductDAO.paginate(
                session=session,
                product_id=product_id
            )).values[0]
            tree = await TechcardProductDAO.get_tree(
                session=session,
                techcard_product=techcard_products
            )
            order_tasks = await TaskDAO.process_techcard_product(
                tree,
                count / techcard_products.count,
                is_billet=is_billet
            )

        return order_tasks

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def get_tasks_stats(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int,
    ) -> PagePaginate:
        workshops = await session.execute(
            select(
                Workshop.id,
                Workshop.name,
                Workshop.parent_id,
                Workshop.workshop_type,
                Workshop
            ).distinct()
        )
        workshops = {
            workshop.id: workshop for workshop in workshops.all()
        }
        base_query = select(Task).where(Task.status.in_(
            [cfg.TaskStatuses.DONE.value, cfg.TaskStatuses.WORK.value]
        ))
        result = await cls.tasks_paginate(
            session=session,
            base_query=base_query,
            plan_id=plan_id
        )
        totals = {workshop_id: {
            "count_total": 0,
            "count_finished": 0,
            "count_work": 0,
            "workshop": workshop
        } for workshop_id, workshop in workshops.items()}
        for task in result.values:
            task.preparing_response()
            workshop_id = task.product.workshop.id
            totals[workshop_id]["count_total"] += 1
            totals[workshop_id]["count_work"] += (
                1 if task.status == cfg.TaskStatuses.WORK else 0
            )
            totals[workshop_id]["count_finished"] += (
                1 if task.status == cfg.TaskStatuses.DONE else 0
            )
        result.values = [
            {
                "workshop": value["workshop"],
                "count_total": value["count_total"],
                "count_work": value["count_work"],
                "count_finished": value["count_finished"],
                "completion_percentage": round(
                    (value["count_finished"] / value["count_total"]) * 100
                    if value["count_total"] > 0 else 0,
                    2
                )
            }
            for value in totals.values()
        ]
        return result

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def rearrange(
            cls,
            session: SessionDep | AsyncSession,
            arrangement: List[str],
            workshop_id: int,
            plan_id: int
    ) -> PagePaginate:
        base_query = select(Task).where(Task.status.in_(
            (cfg.TaskStatuses.WORK,
             cfg.TaskStatuses.DONE,
             cfg.TaskStatuses.PLANNED)
        ))
        tasks = (await TaskDAO.paginate(
            session=session,
            base_query=base_query,
            workshop_cooking_id=workshop_id,
            plan_id=plan_id
        )).values
        if not tasks:
            return PagePaginate()
        cur_datetime = tasks[0].plan.execution_date
        start_time = tasks[0].product.workshop.start_time
        cur_datetime += time_to_timedelta(start_time)
        tasks = list((await cls.get_cur_plan_tasks_structure(
            session=session,
            planned_tasks=tasks,
            include_schedule=True
        )).values())
        tasks.sort(key=lambda task: -task['importance'])
        tasks_dict = {task['id']: task for task in tasks}
        arrangement_tasks = [
            tasks_dict[task_id]
            for task_id in arrangement if task_id in tasks_dict
        ]
        new_arrangement_tasks = []
        ind = 0
        for task in tasks:
            if task['id'] in arrangement:
                new_arrangement_tasks.append(arrangement_tasks[ind])
                ind += 1
            else:
                new_arrangement_tasks.append(task)
        update_tasks = []
        imp = len(new_arrangement_tasks)
        for new_arrangement_task in new_arrangement_tasks:
            new_arrangement_task['importance'] = imp
            imp -= 1
            new_arrangement_task['start_datetime'] = deepcopy(cur_datetime)
            cur_datetime += timedelta(hours=new_arrangement_task['runtime'])
            cur_datetime = cur_datetime.replace(second=0, microsecond=0)
            new_arrangement_task['end_datetime'] = deepcopy(cur_datetime)
            cur_datetime += timedelta(minutes=4)
            update_tasks.append({
                'id': new_arrangement_task['id'],
                'start_datetime': new_arrangement_task['start_datetime'],
                'end_datetime': new_arrangement_task['end_datetime'],
                'importance': new_arrangement_task['importance']
            })
        await TaskDAO.update_many(
            session=session,
            values_list=update_tasks
        )
        tasks_info = await TaskDAO.paginate(
            session=session,
            base_query=base_query,
            workshop_cooking_id=workshop_id,
            plan_id=plan_id
        )
        tasks_info.values.sort(
            key=lambda task: (task.start_datetime is None, task.start_datetime)
        )
        for task in tasks_info.values:
            task.preparing_response()
        return tasks_info

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def get_schedule_tasks_structure(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int,
            split_workshops: dict
    ) -> dict:
        schedule_tasks_structure = {}
        for split_workshop_id, split_workshop in split_workshops.items():
            new_tasks = await cls.get_cur_plan_tasks_structure(
                session=session,
                plan_id=plan_id,
                workshop_cooking_id=split_workshop_id,
                include_schedule=True,
                include_product_importance=True
            )
            schedule_tasks_structure[split_workshop_id] = {
                'new_tasks': list(new_tasks.values()),
                'lines': {}
            }
            lines_struct = schedule_tasks_structure[split_workshop_id]['lines']
            for line_workshop_id in split_workshop:
                cur_tasks = await cls.get_cur_plan_tasks_structure(
                    session=session,
                    plan_id=plan_id,
                    workshop_cooking_id=line_workshop_id,
                    include_schedule=True,
                    include_product_importance=True
                )
                runtimes = [task['runtime'] for task in cur_tasks.values()]
                cur_tasks = list(cur_tasks.values())
                cur_tasks.sort(key=lambda x: -x['importance'])
                lines_struct[line_workshop_id] = {
                    'tasks': cur_tasks,
                    'sum_runtime': sum(runtimes)
                }
        return schedule_tasks_structure

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_schedule_tasks(
            cls,
            session: SessionDep | AsyncSession,
            plan: Plan,
            split_workshops: Optional[dict] = None
    ) -> None:
        from src.workshops.dao import WorkshopsDAO
        if split_workshops is None:
            split_workshops = await WorkshopsDAO.get_split_structure(
                session=session
            )
        schedule_tasks_structure = await cls.get_schedule_tasks_structure(
            session=session,
            plan_id=plan.id,
            split_workshops=split_workshops
        )
        create_task_ids, update_task_ids, delete_task_ids = [], [], []
        for workshop_tasks_structure in schedule_tasks_structure.values():
            new_tasks = workshop_tasks_structure['new_tasks']
            lines_info = workshop_tasks_structure['lines']
            for new_task in new_tasks:
                delete_task_ids.append(new_task['id'])
                line_workshop_ids = find_similar_tasks(lines_info, new_task)
                if line_workshop_ids:
                    merge_new_task(
                        lines_info, new_task, line_workshop_ids,
                        update_task_ids, delete_task_ids
                    )
                else:
                    create_task_ids.append(new_task['id'])
                    insert_new_task(lines_info, new_task)

        create_tasks, update_tasks = [], []
        for workshop_id, workshop_tasks_structure in (
                schedule_tasks_structure.items()
        ):
            lines_info = workshop_tasks_structure['lines']
            for line_workshop_id, line_info in lines_info.items():
                cur_datetime = plan.execution_date
                start_time = (
                    split_workshops[workshop_id][line_workshop_id].start_time
                )
                cur_datetime += time_to_timedelta(start_time)
                imp = len(line_info['tasks'])
                for line_task in line_info['tasks']:
                    line_task['importance'] = imp
                    imp -= 1
                    line_task['start_datetime'] = deepcopy(cur_datetime)
                    cur_datetime += timedelta(hours=line_task['runtime'])
                    cur_datetime = cur_datetime.replace(
                        second=0, microsecond=0
                    )
                    line_task['end_datetime'] = deepcopy(cur_datetime)
                    cur_datetime += timedelta(minutes=4)
                    line_task['workshop_cooking_id'] = line_workshop_id
                    if line_task['id'] in create_task_ids:
                        create_tasks.append(serialize_create_task(
                            line_task, line_workshop_id
                        ))
                    elif line_task['id'] not in delete_task_ids:
                        update_tasks.append(serialize_update_task(
                            line_task, line_workshop_id
                        ))
        await TaskDAO.delete_many(
            session=session,
            ids=delete_task_ids
        )
        await TaskDAO.update_many(
            session=session,
            values_list=update_tasks
        )
        await TaskDAO.create_many(
            session=session,
            values_list=create_tasks
        )
        queue_workshops = (await WorkshopsDAO.paginate(
            session=session, is_queue=True
        )).values
        queue_workshops = [
            qw for qw in queue_workshops
            if not qw.parent_workshop or not qw.parent_workshop.is_splitting
        ]
        update_tasks = []
        for queue_workshop in queue_workshops:
            cur_datetime = plan.execution_date
            start_time = queue_workshop.start_time
            cur_datetime += time_to_timedelta(start_time)
            cur_tasks = list((await cls.get_cur_plan_tasks_structure(
                session=session,
                plan_id=plan.id,
                workshop_cooking_id=queue_workshop.id,
                include_schedule=True
            )).values())
            cur_tasks.sort(key=lambda task: -task['importance'])
            for cur_task in cur_tasks:
                cur_task['start_datetime'] = deepcopy(cur_datetime)
                cur_datetime += timedelta(hours=cur_task['runtime'])
                cur_datetime = cur_datetime.replace(second=0, microsecond=0)
                cur_task['end_datetime'] = deepcopy(cur_datetime)
                cur_datetime += timedelta(minutes=4)
                update_tasks.append({
                    'id': cur_task['id'],
                    'start_datetime': cur_task['start_datetime'],
                    'end_datetime': cur_task['end_datetime'],
                })
        await TaskDAO.update_many(
            session=session,
            values_list=update_tasks
        )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_workshop_cooking_id(
            cls,
            session: SessionDep | AsyncSession,
            task: Task,
            workshop_cooking_id: int
    ) -> Task:
        from src.workshops.dao import WorkshopsDAO
        workshop_cooking = await WorkshopsDAO.get(
            session=session,
            id=workshop_cooking_id
        )
        if (task.workshop_cooking.parent_workshop and
                task.workshop_cooking.parent_workshop.is_splitting and
                task.workshop_cooking.parent_id == workshop_cooking.parent_id):
            old_workshop_cooking_id = task.workshop_cooking_id
            new_tasks = (await cls.paginate(
                session=session,
                product_id=task.product_id,
                workshop_cooking_id=workshop_cooking_id,
                workshop_recipient_id=task.workshop_recipient_id,
                plan_id=task.plan_id,
                distribution=task.distribution,
                shipment_date=task.shipment_date
            )).values
            if new_tasks:
                new_count_total = new_tasks[0].count_total + task.count_total
                new_count_planned = (
                    new_tasks[0].count_planned + task.count_planned
                )
                new_count_shipped = (
                    new_tasks[0].count_shipped + task.count_shipped
                )
                new_count_accepted = (
                    new_tasks[0].count_accepted + task.count_accepted
                )
                new_status = new_tasks[0].status
                if new_tasks[0].status == cfg.TaskStatuses.DONE:
                    if (new_count_total >
                            new_count_accepted + new_count_shipped):
                        new_status = cfg.TaskStatuses.WORK
                new_task = await cls.update(
                    session=session,
                    id=new_tasks[0].id,
                    status=new_status,
                    count_accepted=new_count_accepted,
                    count_shipped=new_count_shipped,
                    count_planned=new_count_planned,
                    count_total=new_count_total
                )
                from src.batches.dao import BatchDAO
                batches = (await BatchDAO.paginate(
                    session=session,
                    task_id=task.id,
                )).values
                batches_update = [
                    {'id': batch.id, 'task_id': new_tasks[0].id}
                    for batch in batches
                ]
                await BatchDAO.update_many(
                    session=session,
                    values_list=batches_update
                )
                await cls.delete(session=session, id=task.id)
            else:
                new_task = await cls.update(
                    session=session,
                    id=task.id,
                    workshop_cooking_id=workshop_cooking_id
                )
            from src.workshops.dao import WorkshopsDAO
            split_workshops = await WorkshopsDAO.get_split_structure(
                session=session
            )
            start_time = (
                split_workshops[task.product.workshop_id][
                    task.workshop_cooking_id].start_time
            )
            update_tasks = []
            for workshop_id in (old_workshop_cooking_id, workshop_cooking_id):
                cur_datetime = (
                    task.plan.execution_date + time_to_timedelta(start_time)
                )
                cur_tasks = list((await cls.get_cur_plan_tasks_structure(
                    session=session,
                    plan_id=task.plan_id,
                    workshop_cooking_id=workshop_id,
                    include_schedule=True
                )).values())
                cur_tasks.sort(key=lambda cur_task: -cur_task['importance'])
                imp = len(cur_tasks)
                for cur_task in cur_tasks:
                    cur_task['importance'] = imp
                    imp -= 1
                    cur_task['start_datetime'] = deepcopy(cur_datetime)
                    cur_datetime += timedelta(hours=cur_task['runtime'])
                    cur_datetime = cur_datetime.replace(
                        second=0, microsecond=0
                    )
                    cur_task['end_datetime'] = deepcopy(cur_datetime)
                    cur_datetime += timedelta(minutes=4)
                    update_tasks.append({
                        'id': cur_task['id'],
                        'start_datetime': cur_task['start_datetime'],
                        'end_datetime': cur_task['end_datetime'],
                        'importance': cur_task['importance']
                    })
            await TaskDAO.update_many(
                session=session,
                values_list=update_tasks
            )
            return new_task
        else:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='Продукт не может выполняться в данном цехе'
            )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_plan_tasks(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int,
            delta: float,
            modifier_id: int,
            techcard_id: Optional[int] = None,
            product_id: Optional[int] = None,
            distribution: Optional[str] = None,
            shipment_date: Optional[datetime] = None
    ) -> None:
        from src.plans.dao import PlanDAO
        from src.workshops.dao import WorkshopsDAO
        split_workshops = await WorkshopsDAO.get_split_structure(
            session=session
        )
        plan = await PlanDAO.get(
            session=session,
            id=plan_id
        )
        task_status = cfg.TaskStatuses.PLANNED
        if plan.status == cfg.ProductionStatuses.WORK:
            task_status = cfg.TaskStatuses.WORK
        cur_plan_tasks = await cls.get_cur_plan_tasks_structure(
            session=session,
            plan_id=plan_id,
            distribution=distribution
        )
        if product_id:
            delta_order_plan_tasks = await cls.get_order_tasks_structure(
                session=session,
                count=delta,
                product_id=product_id
            )
        elif techcard_id:
            delta_order_plan_tasks = await cls.get_order_tasks_structure(
                session=session,
                count=delta,
                techcard_id=techcard_id,
                distribution=distribution,
                shipment_date=shipment_date
            )
        else:
            return

        (create_plan_tasks,
         update_plan_tasks,
         delete_plan_task_ids) = match_tasks(
            cur_plan_tasks, delta_order_plan_tasks, plan_id, task_status,
            split_workshops
        )
        if create_plan_tasks:
            db_plan_tasks = await cls.create_many(
                session=session,
                values_list=create_plan_tasks
            )
            await TaskLoggerDAO.create_many(
                session=session,
                values_list=[
                    {
                        "task_id": task.id,
                        "user_id": modifier_id,
                        "action": cfg.TaskAction.START
                    }
                    for task in db_plan_tasks
                ]
            )
        if update_plan_tasks:
            await cls.update_many(
                session=session,
                values_list=update_plan_tasks
            )
        if delete_plan_task_ids:
            for delete_plan_task_id in delete_plan_task_ids:
                await cls.delete(
                    session=session,
                    id=delete_plan_task_id
                )

        await cls.update_schedule_tasks(
            session=session,
            plan=plan,
            split_workshops=split_workshops
        )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_tasks_reorder(
            cls,
            session: SessionDep | AsyncSession,
            products_info: List[ProductReorder],
            workshop_recipient_id: int,
            plan_id: int
    ) -> dict[str, list[Task | None]]:
        from src.supplies.dao import SupplyDAO
        tasks = []
        for product_data in products_info:
            product = await ProductDAO.get(id=product_data.product_id)
            supply = (await SupplyDAO.paginate(
                session=session,
                product_id=product_data.product_id,
                workshop_id=workshop_recipient_id
            )).values
            if not supply:
                await SupplyDAO.create(
                    session=session,
                    product_id=product_data.product_id,
                    workshop_id=workshop_recipient_id,
                    count_stock=0
                )
            base_query = select(Task).where(Task.status.in_(
                [cfg.TaskStatuses.WORK, cfg.TaskStatuses.DONE]))
            task = (await cls.paginate(
                session=session,
                base_query=base_query,
                product_id=product_data.product_id,
                workshop_recipient_id=workshop_recipient_id,
                plan_id=plan_id
            )).values
            if task:
                task = task[0]
                status = task.status
                count_total = product_data.count
                if (product_data.count <
                        task.count_shipped + task.count_accepted):
                    count_total = task.count_shipped + task.count_accepted
                if task.status == cfg.TaskStatuses.DONE:
                    status = cfg.TaskStatuses.WORK
                await cls.update(
                    session=session,
                    id=task.id,
                    count_total=count_total,
                    status=status
                )
                task = await cls.get(session=session, id=task.id)
            else:
                task = await cls.create(
                    session=session,
                    product_id=product_data.product_id,
                    workshop_recipient_id=workshop_recipient_id,
                    workshop_cooking_id=product.workshop_id,
                    count_total=product_data.count,
                    count_shipped=0,
                    count_accepted=0,
                    status=cfg.TaskStatuses.WORK,
                    plan_id=plan_id
                )
            task.preparing_response()
            tasks.append(task)
        return {'values': tasks}


class TaskLoggerDAO(BaseDAO[TaskLogger]):
    model = TaskLogger
