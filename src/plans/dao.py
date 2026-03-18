import math
from datetime import datetime
from io import BytesIO
from typing import List, Dict, Optional, Tuple, Union # noqa

from sqlalchemy import Select, and_, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from src.batches.dao import BatchDAO
from src.config import Config as cfg, measure_map
from src.dao.base import BaseDAO
from src.dao.models import (Batch, Order, Plan,
                            Product, SupplyHistory, Task,
                            TechcardProduct, Workshop)
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.minio.minio_client import minio_client
from src.orders.dao import OrderDAO
from src.orders.utils import get_order_name
from src.plans.excel_report import build_excel_report, excel_plan_report
from src.plans.schemas import (
    PlanRequest,
    TimetableItem,
    TimetableResponse,
    TransferPlanUpdateRequest,
)
from src.plans.utils import get_product_price
from src.supplies.dao import Supply, SupplyDAO, SupplyHistoryDAO
from src.tasks.dao import TaskDAO, TaskLoggerDAO
from src.techcards.dao import TechcardDAO, TechcardProductDAO
from src.workshops.dao import WorkshopsDAO


class PlanDAO(BaseDAO[Plan]):
    model = Plan
    options = [selectinload(Plan.orders).selectinload(Order.techcard),
               selectinload(Plan.orders).selectinload(
                   Order.product).selectinload(Product.workshop).selectinload(
                   Workshop.parent_workshop),
               selectinload(Plan.orders).selectinload(
                   Order.product).selectinload(Product.labour_hours),
               selectinload(Plan.orders).selectinload(
                   Order.product).selectinload(
                   Product.workshop_storage).selectinload(
                   Workshop.parent_workshop),
               selectinload(Plan.orders).selectinload(
                   Order.product).selectinload(
                   Product.importance_line).selectinload(
                   Workshop.parent_workshop),
               selectinload(Plan.orders).selectinload(Order.distributions)]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_plan(
            cls,
            session: SessionDep | AsyncSession,
            creator_id: int,
            plan_data: PlanRequest
    ) -> Plan:
        # ПП-год-месяц-день-номерплана
        plan_constant_map = {1: "день", 2: "ночь"}
        new_code = (f"{cfg.plan_code_tag}{plan_data.execution_date.year}-"
                    f"{plan_data.execution_date.month}-"
                    f"{plan_data.execution_date.day}-"
                    f"{plan_constant_map.get(plan_data.daily_plan_number)}")
        plan = await cls.create(
            session=session,
            creator_id=creator_id,
            execution_date=plan_data.execution_date,
            code=new_code
        )
        return plan

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_plan_status_work(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int,
            modifier_id: int
    ) -> Plan:
        """Обновление заказов, связанных с планом"""
        plan = await cls.update(
            session=session,
            id=plan_id,
            launcher_id=modifier_id,
            launch_date=datetime.now().replace(microsecond=0),
            status=cfg.TaskStatuses.WORK,
        )
        plan_tasks = (await TaskDAO.paginate(
            session=session,
            plan_id=plan.id
        )).values

        workshop_ids = [plan_task.workshop_recipient_id
                        for plan_task in plan_tasks]
        product_ids = [plan_task.product_id for plan_task in plan_tasks]

        base_query = select(Supply).where(
            and_(
                Supply.workshop_id.in_(workshop_ids),
                Supply.product_id.in_(product_ids)
            )
        )

        supplies = await SupplyDAO.paginate(
            session=session,
            base_query=base_query
        )

        # Словарь для поиска поставок по workshop_id, product_id
        supplies_dict = {}
        for supply in supplies.values:
            supplies_dict[(supply.workshop_id, supply.product_id)] = supply
        supplies_values_list = []
        tasks_values_list = []
        for plan_task in plan_tasks:
            if not plan_task.distribution:
                supply = supplies_dict.get(
                    (plan_task.workshop_recipient_id, plan_task.product_id)
                )
                if not supply:
                    supplies_values_list.append({
                        "product_id": plan_task.product_id,
                        "workshop_id": plan_task.workshop_recipient_id,
                        "count_stock": 0
                    })
            tasks_values_list.append(
                {
                    "id": plan_task.id,
                    "status": cfg.TaskStatuses.WORK if plan_task.count_total else cfg.TaskStatuses.DONE # noqa
                }
            )
        if supplies_values_list:
            await SupplyDAO.create_many(
                session=session,
                values_list=supplies_values_list
            )
        if tasks_values_list:
            await TaskDAO.update_many(
                session=session,
                values_list=tasks_values_list
            )
            await TaskLoggerDAO.create_many(
                session=session,
                values_list=[
                    {
                        "task_id": task.id,
                        "user_id": modifier_id,
                        "action": cfg.TaskAction.START
                    }
                    for task in plan_tasks
                ]
            )
        await SupplyHistoryDAO.create_initial_statistics(
            session=session,
            plan_id=plan_id
        )

        return plan

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def accept_batches(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int
    ) -> None:

        base_query = (
            select(Batch)
            .join(Task, Batch.task_id == Task.id)
            .where(Task.plan_id == plan_id)
        )
        batches = (await BatchDAO.paginate(
            session=session,
            base_query=base_query,
            status=cfg.ProductionStatuses.WORK
        )).values

        db_batches = []
        for batch in batches:
            db_batches.append({
                "id": batch.id,
                "status": cfg.ProductionStatuses.DONE,
                "count_received": batch.count_sent - batch.count_rejected
            })
        if db_batches:
            await BatchDAO.update_many(
                session=session,
                values_list=db_batches
            )

        tasks_query = select(Task).where(
            Task.count_shipped > 0
        )
        shipped_tasks = (await TaskDAO.paginate(
            session=session,
            base_query=tasks_query,
            plan_id=plan_id,
            status=cfg.TaskStatuses.WORK
        )).values

        if shipped_tasks:
            supplies_query = select(Supply).where(
                or_(*[
                    and_(
                        Supply.product_id == ship_task.product_id,
                        Supply.workshop_id == ship_task.workshop_recipient_id
                    )
                    for ship_task in shipped_tasks
                ])
            )
            supplies = (await SupplyDAO.paginate(
                session=session,
                base_query=supplies_query
            )).values

            db_supplies = {}
            for supply in supplies:
                key = (supply.product_id, supply.workshop_id)
                db_supplies[key] = {
                    'id': supply.id,
                    'count_stock': supply.count_stock
                }

            db_tasks = []
            for shipped_task in shipped_tasks:
                if (shipped_task.count_shipped > 0 and
                        shipped_task.workshop_recipient_id):
                    task_fields = {
                        'id': shipped_task.id,
                        'count_shipped': 0,
                        'count_accepted': (shipped_task.count_shipped +
                                           shipped_task.count_accepted),
                        'status': cfg.TaskStatuses.WORK
                    }
                    if (task_fields['count_accepted'] ==
                            shipped_task.count_total):
                        task_fields['status'] = cfg.TaskStatuses.CLOSED
                    db_tasks.append(task_fields)
                    key = (shipped_task.product_id,
                           shipped_task.workshop_recipient_id)
                    if key in db_supplies:
                        db_supplies[key]['count_stock'] += (
                            shipped_task.count_shipped
                        )
            await TaskDAO.update_many(
                session=session,
                values_list=db_tasks
            )
            await SupplyDAO.update_many(
                session=session,
                values_list=list(db_supplies.values())
            )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_plan_status_done(
            cls,
            session: SessionDep | AsyncSession,
            plan: Plan,
            modifier_id: int
    ) -> Plan:

        # await cls.create_plan_report(
        #     session=session,
        #     plan=plan
        # )

        await cls.accept_batches(
            session=session,
            plan_id=plan.id
        )

        work_tasks = (await TaskDAO.paginate(
            session=session,
            status=cfg.TaskStatuses.WORK,
            plan_id=plan.id
        )).values
        if work_tasks:
            await TaskDAO.update_many(
                session=session,
                values_list=[{
                    "id": work_task.id,
                    "status": cfg.TaskStatuses.ARCHIVE,
                    "is_started": False,
                    "fact_runtime":
                        work_task.fact_runtime
                        if not work_task.is_started else
                        work_task.fact_runtime + (
                            datetime.now().replace(second=0, microsecond=0) -
                            work_task.fact_start_datetime
                        )
                }
                    for work_task in work_tasks
                    if work_task.workshop_recipient_id
                ]
            )
            await TaskLoggerDAO.create_many(
                session=session,
                values_list=[
                    {
                        "task_id": work_task.id,
                        "user_id": modifier_id,
                        "action": cfg.TaskAction.END
                    }
                    for work_task in work_tasks
                    if work_task.workshop_recipient_id
                ]
            )
        done_tasks = (await TaskDAO.paginate(
            session=session,
            status=cfg.TaskStatuses.DONE,
            plan_id=plan.id
        )).values
        if done_tasks:
            await TaskDAO.update_many(
                session=session,
                values_list=[{
                    "id": done_task.id,
                    "status": cfg.TaskStatuses.CLOSED,
                    "is_started": False,
                    "fact_runtime":
                        done_task.fact_runtime
                        if not done_task.is_started else
                        done_task.fact_runtime + (
                            datetime.now().replace(second=0, microsecond=0) -
                            done_task.fact_start_datetime
                        )
                }
                    for done_task in done_tasks
                ]
            )
            await TaskLoggerDAO.create_many(
                session=session,
                values_list=[
                    {
                        "task_id": task.id,
                        "user_id": modifier_id,
                        "action": cfg.TaskAction.END
                    }
                    for task in done_tasks
                ]
            )

        plan = await cls.update(
            session=session,
            id=plan.id,
            status=cfg.ProductionStatuses.DONE,
            end_time=datetime.now()
        )
        return plan

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            search_fields: Optional[list] = None,
            alphabet_sort: bool = True,
            include_orders: bool = True,
            base_query: Optional[Select] = None,
            **filters: object
    ) -> PagePaginate:
        query = select(cls.model)
        if alphabet_sort:
            query = query.order_by(desc(cls.model.execution_date))
        plans = await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            base_query=base_query if base_query is not None else query,
            search_fields=search_fields,
            **filters
        )

        for plan in plans.values:
            session.expunge(plan)
            for order in plan.orders:
                session.expunge(order)
        for plan in plans.values:
            plan.orders_count = len(plan.orders)
            if not include_orders:
                plan.orders = []
        return plans

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_with_order_statistic(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int
    ) -> Plan:
        plan = await cls.get(session=session, id=plan_id)
        orders = (await OrderDAO.paginate(
            session=session,
            plan_id=plan_id
        )).values
        orders.sort(key=get_order_name)
        orders_techcards_accepted = []
        for order in orders:
            if order.techcard_id:
                main_techcard_product = (await TechcardProductDAO.paginate(
                    session=session,
                    parent_id=None,
                    techcard_id=order.techcard_id
                )).values[0]
                order_tasks = (await TaskDAO.paginate(
                    session=session,
                    plan_id=plan_id,
                    workshop_recipient_id=main_techcard_product.product.workshop_id, # noqa
                    product_id=main_techcard_product.child_techcard_products[0].product_id if main_techcard_product.child_techcard_products else None # noqa
                )).values
                orders_techcards_accepted.append({
                    'order': main_techcard_product.product.name,
                    'techcards_accepted': order_tasks[0].count_accepted + order_tasks[0].count_shipped if order_tasks else 0 # noqa
                })
        plan.orders_techcards_accepted = orders_techcards_accepted
        plan.orders.sort(key=get_order_name)
        return plan

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def get_acceptance_tasks_stats(
            cls,
            session: SessionDep | AsyncSession,
            include_prices: bool,
            plan_id: int
    ) -> tuple:
        plan_tasks = (await TaskDAO.paginate(
            session=session,
            plan_id=plan_id
        )).values
        workshops = (await WorkshopsDAO.paginate(
            session=session,
            workshop_type=cfg.WorkshopType.INTERMEDIATEWORKSHOP
        )).values

        workshop_stats = {
            workshop.id: {
                "count_total": 0,
                "count_finished": 0,
                "count_work": 0,
                "excess_expense": 0,
                "actual_expense": 0,
                "planned_expense": 0,
                "workshop": workshop,
                "units_done": 0,
                "fact_unit": 0
            }
            for workshop in workshops
        }
        products_to_prices = {}
        for plan_task in plan_tasks:
            plan_task.preparing_response()
            workshop_id = plan_task.workshop_cooking_id
            if (workshop_id in workshop_stats and
                    plan_task.workshop_cooking.workshop_type ==
                    cfg.WorkshopType.INTERMEDIATEWORKSHOP and
                    plan_task.product.workshop_id !=
                    plan_task.workshop_recipient_id):
                workshop_stats[workshop_id]["count_total"] += 1
                workshop_stats[workshop_id]["units_done"] += (
                    plan_task.count_accepted + plan_task.count_shipped
                )
                workshop_stats[workshop_id]["fact_unit"] += (
                    plan_task.count_planned
                )
                if plan_task.status == cfg.TaskStatuses.WORK:
                    workshop_stats[workshop_id]["count_work"] += 1
                else:
                    workshop_stats[workshop_id]["count_finished"] += 1
                if (plan_task.workshop_recipient_id !=
                        plan_task.workshop_cooking_id):
                    if plan_task.product_id not in products_to_prices:
                        if include_prices:
                            products_to_prices[plan_task.product_id] = (
                                await get_product_price(
                                    session=session,
                                    product_id=plan_task.product_id
                                )
                            )
                        else:
                            products_to_prices[plan_task.product_id] = 0
                    price = products_to_prices[plan_task.product_id]
                    workshop_stats[workshop_id]["planned_expense"] += (
                        plan_task.count_planned * price
                    )

        return workshop_stats, products_to_prices

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def workshops_report(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int
    ) -> list:
        workshops_report = {}
        plan_tasks = (await TaskDAO.paginate(
            session=session,
            plan_id=plan_id
        )).values
        for plan_task in plan_tasks:
            workshop = plan_task.workshop_cooking
            if plan_task.workshop_cooking_id not in workshops_report:
                workshops_report[workshop.id] = {
                    "workshop_name": workshop.name,
                    "tasks_total": 1,
                    "tasks_done": 0,
                    "product_units_planned": plan_task.count_planned,
                    "product_units_done":
                        plan_task.count_accepted + plan_task.count_shipped,
                }
                if (plan_task.count_total ==
                        plan_task.count_accepted + plan_task.count_shipped):
                    workshops_report[workshop.id]["tasks_done"] += 1
            else:
                workshops_report[workshop.id]["tasks_total"] += 1
                if (plan_task.count_total ==
                        plan_task.count_accepted + plan_task.count_shipped):
                    workshops_report[workshop.id]["tasks_done"] += 1
                workshops_report[workshop.id]["product_units_planned"] += (
                    plan_task.count_planned
                )
                workshops_report[workshop.id]["product_units_done"] += (
                    plan_task.count_accepted + plan_task.count_shipped
                )
        workshops_report = list(workshops_report.values())
        for workshop_report in workshops_report:
            workshop_report["product_units_planned"] = round(
                workshop_report["product_units_planned"], 3
            )
            workshop_report["product_units_done"] = round(
                workshop_report["product_units_done"], 3
            )
            workshop_report['tasks_percent'] = round(
                (workshop_report['tasks_done'] /
                 workshop_report['tasks_total']), 2
            )
            workshop_report['product_units_percent'] = round(
                (workshop_report['product_units_done'] /
                 workshop_report['product_units_planned']), 2
            )

        return workshops_report

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def get_workshop_stats(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int,
            include_prices: bool
    ) -> dict:
        intermediate_workshop = await WorkshopsDAO.paginate(
            session=session,
            workshop_type=cfg.WorkshopType.INTERMEDIATEWORKSHOP.value
        )
        intermediate_workshop_ids = [
            workshop.id for workshop in intermediate_workshop.values
        ]
        base_query = (
            select(Supply)
            .where(Supply.workshop_id.in_(intermediate_workshop_ids))
        )
        cur_supplies = (await SupplyDAO.paginate(
            session=session,
            base_query=base_query
        )).values
        negative_supplies = set()
        for supply in cur_supplies:
            if supply.count_stock < 0:
                negative_supplies.add(supply.workshop_id)

        plan = await PlanDAO.get(session=session, id=plan_id)
        workshop_stats, products_to_prices = (
            await cls.get_acceptance_tasks_stats(
                session=session,
                include_prices=include_prices,
                plan_id=plan.id  # noqa
            )
        )
        cur_supplies_dict, old_supplies_dict = {}, {}
        supplies_negative_count = set()

        for cur_supply in cur_supplies:
            current_supply_product_id = cur_supply.product_id

            if current_supply_product_id not in products_to_prices:
                if include_prices:
                    products_to_prices[current_supply_product_id] = (
                        await get_product_price(
                            session=session,
                            product_id=current_supply_product_id
                        )
                    )
                else:
                    products_to_prices[current_supply_product_id] = 0
            price = products_to_prices[current_supply_product_id]
            if cur_supply.workshop_id in cur_supplies_dict:
                cur_supplies_dict[cur_supply.workshop_id] -= (
                    cur_supply.count_stock * price
                )
            else:
                cur_supplies_dict[cur_supply.workshop_id] = (
                    -cur_supply.count_stock * price
                )
            if cur_supply.count_stock < 0:
                supplies_negative_count.add(cur_supply.workshop.name)

        base_query = (
            select(SupplyHistory)
            .where(SupplyHistory.workshop_id.in_(intermediate_workshop_ids))
        )
        old_supplies = (await SupplyHistoryDAO.paginate(
            session=session,
            plan_id=plan.id,
            base_query=base_query
        )).values
        for old_supply in old_supplies:
            current_supply_product_id = old_supply.product_id

            if current_supply_product_id not in products_to_prices:
                if include_prices:
                    products_to_prices[current_supply_product_id] = (
                        await get_product_price(
                            session=session,
                            product_id=current_supply_product_id
                        )
                    )
                else:
                    products_to_prices[current_supply_product_id] = 0
            price = products_to_prices[current_supply_product_id]
            if old_supply.workshop_id in old_supplies_dict:
                old_supplies_dict[old_supply.workshop_id] += (
                    old_supply.count * price
                )
            else:
                old_supplies_dict[old_supply.workshop_id] = (
                    old_supply.count * price
                )

        plan_tasks = (await TaskDAO.paginate(
            session=session,
            plan_id=plan.id
        )).values
        plan_tasks_ids = [task.id for task in plan_tasks]
        base_query = select(Batch).where(
            and_(
                Batch.task_id.in_(plan_tasks_ids),
                Batch.workshop_recipient_id.in_(intermediate_workshop_ids)
            )
        )
        plan_batches = (await BatchDAO.paginate(
            session=session,
            base_query=base_query
        )).values
        plan_batches_dict = {}
        for plan_batch in plan_batches:
            if (plan_batch.workshop_recipient_id !=
                    plan_batch.workshop_sender_id):
                workshop_id = plan_batch.workshop_recipient_id
                product_id = plan_batch.product_id
                if product_id not in products_to_prices:
                    if include_prices:
                        products_to_prices[product_id] = (
                            await get_product_price(
                                session=session, product_id=product_id
                            )
                        )
                    else:
                        products_to_prices[product_id] = 0
                price = products_to_prices[product_id]
                if workshop_id in plan_batches_dict:
                    plan_batches_dict[workshop_id] += (
                        plan_batch.count_received * price
                    )
                else:
                    plan_batches_dict[workshop_id] = (
                        plan_batch.count_received * price
                    )

        for workshop_id in workshop_stats:
            if workshop_id in cur_supplies_dict:

                fact_expense = (
                    cur_supplies_dict[workshop_id] +
                    old_supplies_dict.get(workshop_id, 0) +
                    plan_batches_dict.get(workshop_id, 0)
                )
                workshop_stats[workshop_id]['actual_expense'] = fact_expense
                excess_expense = 0
                if workshop_stats[workshop_id]['planned_expense'] > 0:
                    excess_expense = (
                        fact_expense /
                        workshop_stats[workshop_id]['planned_expense'] * 100
                    )

                workshop_stats[workshop_id]['excess_expense'] = excess_expense

        rejected_batches = await cls.rejected_batches_count(session=session)
        values = [
            {
                "workshop": value["workshop"],
                "count_total": value["count_total"],
                "count_work": value["count_work"],
                "count_finished": value["count_finished"],
                "completion_percentage": round(
                    (value["count_finished"] / value["count_total"]) * 100
                    if value["count_total"] > 0 else 0,
                    2
                ),
                "excess_expense": round(value["excess_expense"], 2),
                "planned_expense": round(value["planned_expense"], 2),
                "actual_expense": (round(value["actual_expense"], 2)
                                   if value["actual_expense"] >= 0
                                   else "Необходима инвентаризация"),
                "negative_supplies": (
                    "Запасы не актуализированы"
                    if value['workshop'].name in supplies_negative_count
                    else ""
                ),
                "rejected_batches": (
                    rejected_batches.get(value['workshop'].id, 0)
                ),
                "units_done": value["units_done"],
                "fact_unit": value["fact_unit"]
            }
            for value in workshop_stats.values()
        ]

        sgp_workshop = (await WorkshopsDAO.paginate(
            session=session,
            workshop_type=cfg.WorkshopType.DELIVERYWORKSHOP.value
        )).values
        packaging_workshop = (await WorkshopsDAO.paginate(
            session=session,
            parent_id=sgp_workshop[0].id
        )).values[0]
        packaging_expense = 0
        for row in values:
            if row['workshop'].id == packaging_workshop.id:
                packaging_expense = row['planned_expense']
        sum_count_total = sum(row['count_total'] for row in values)
        sum_count_work = sum(row['count_work'] for row in values)
        sum_count_finished = sum(row['count_finished'] for row in values)
        sum_plan_expenses = packaging_expense
        sum_fact_expenses = (
            sum(old_supplies_dict.values()) +
            sum(cur_supplies_dict.values())
        )
        fraction_expenses = 0
        if sum_plan_expenses != 0:
            fraction_expenses = round(sum_fact_expenses / sum_plan_expenses, 2)
        total_product_count = sum(
            row['fact_unit'] for row in values
        )
        total_product_count_done = sum(
            row['units_done'] for row in values
        )
        product_count_percent = round(
            total_product_count_done / total_product_count, 2
        )
        return {
            "values": values,
            "sum_count_total": sum_count_total,
            "sum_count_work": sum_count_work,
            "sum_count_finished": sum_count_finished,
            "sum_plan_expenses": sum_plan_expenses,
            "sum_fact_expenses": sum_fact_expenses,
            "fraction_expenses": fraction_expenses,
            "total_product_count": total_product_count,
            "total_product_count_done": total_product_count_done,
            "product_count_percent": product_count_percent
        }

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def rejected_batches_count(
            cls,
            session: SessionDep | AsyncSession
    ) -> dict[int, int]:
        batches = (await BatchDAO.paginate(
            session=session,
            status=cfg.ProductionStatuses.WORK.value
        )).values

        rejected_batches = {}
        for batch in batches:
            if batch.count_sent > batch.count_received + batch.count_rejected:
                rejected_batches[
                    batch.workshop_recipient.id
                ] = rejected_batches.get(batch.workshop_recipient.id, 0) + 1
        return rejected_batches

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_products_dist(
            cls,
            session: SessionDep | AsyncSession,
            plan_ids: List[int],
    ) -> dict:
        orders = (await OrderDAO.paginate(
            base_query=select(Order).where(Order.plan_id.in_(plan_ids)),
            session=session
        )).values
        tasks = (await TaskDAO.paginate(
            base_query=select(Task).where(Task.plan_id.in_(plan_ids)),
            session=session
        )).values

        techcard_ids = {o.techcard_id for o in orders if o.techcard_id}
        techcard_products = (await TechcardProductDAO.paginate(
            base_query=select(TechcardProduct)
            .where(TechcardProduct.techcard_id.in_(techcard_ids)),
            session=session
        )).values

        techcard_products_map = {}
        for tp in techcard_products:
            techcard_products_map.setdefault(tp.techcard_id, []).append(tp)

        workshops_dest = {}
        for order in orders:
            techcard_prods = techcard_products_map.get(order.techcard_id, [])
            plan_id = order.plan_id

            for techcard_prod in techcard_prods:
                key = (
                    plan_id, techcard_prod.product_id,
                    techcard_prod.parent_techcard_product.product.workshop_id
                    if techcard_prod.parent_techcard_product
                    else None
                )
                plan_cnt = order.count * techcard_prod.count

                if key not in workshops_dest:
                    workshops_dest[key] = {
                        "plan_id": plan_id,
                        "workshop": techcard_prod.product.workshop,
                        "product": techcard_prod.product,
                        "measure": measure_map[techcard_prod.product.measure],
                        "workshop_dest": techcard_prod.
                        parent_techcard_product.product.workshop
                        if techcard_prod.parent_techcard_product else None,
                        "count_planned": plan_cnt,
                        "count_fact": 0,
                    }
                else:
                    workshops_dest[key]["count_planned"] += plan_cnt
        for task in tasks:
            key = (
                task.plan_id, task.product_id,
                task.workshop_recipient_id
            )
            if key in workshops_dest:
                workshops_dest[key]["count_fact"] += (
                    task.count_shipped + task.count_accepted
                )
        result_map: dict[tuple[int, int], dict] = {}
        for (plan_id, product_id, _), info in workshops_dest.items():
            main_key = (plan_id, product_id)
            round_plan_cnt = math.ceil(info["count_planned"])
            round_fact_cnt = math.ceil(info["count_fact"])
            if main_key not in result_map:
                result_map[main_key] = {
                    "plan_id": info["plan_id"],
                    "workshop": info["workshop"],
                    "product": info["product"],
                    "measure": info["measure"],
                    "plan_count": round_plan_cnt,
                    "fact_count": round_fact_cnt,
                    "workshops_dest": [
                        {
                            "workshop": info["workshop_dest"],
                            "count_planned": round_plan_cnt,
                            "count_fact": round_fact_cnt,
                        }
                    ],
                }
            else:
                entry = result_map[main_key]
                entry["plan_count"] += round_plan_cnt
                entry["fact_count"] += round_fact_cnt
                entry["workshops_dest"].append({
                    "workshop": info["workshop_dest"],
                    "count_planned": round_plan_cnt,
                    "count_fact": round_fact_cnt,
                })

        return {"values": list(result_map.values())}

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def plans_order_report_excel(
        cls,
        session: SessionDep | AsyncSession,
        partition: bool,
        date_start: Optional[datetime] = None,
        date_end: Optional[datetime] = None,
        plan_id: Optional[int] = None,
    ) -> Tuple[List, List]:
        query = select(Plan)

        if plan_id:
            query = query.where(Plan.id == plan_id)
        else:
            query = query.where(
                Plan.execution_date >= date_start,
                Plan.execution_date <= date_end
            )
        plans = (await PlanDAO.paginate(
            session=session,
            base_query=query
        )).values

        table_info = {
            "sum_count_total": 0.0,
            "sum_count_expected": 0.0,
            "sum_count_made": 0.0,
            "sum_price_total": 0.0,
            "sum_completion_percentage": 0.0
        }
        rows = {
            "plan_name": str,
            "techcard_name": str,
            "count_total": 0,
            "count_made": 0,
            "count_expected": 0,
            "completion_percentage": 0,
            "price_total": 0
        }
        main_page = []

        partition_page = []

        for plan in plans:
            plan_dict = await TechcardDAO.get_techcards_report(
                session=session,
                plan_id=plan.id
            )
            table_info["sum_count_total"] += plan_dict["sum_count_total"]
            table_info["sum_count_expected"] += plan_dict["sum_count_expected"]
            table_info["sum_count_made"] += plan_dict["sum_count_made"]
            table_info["sum_price_total"] += plan_dict["sum_price_total"]

            if len(plan_dict["rows"]) == 0:
                row = {
                    "plan_name": plan.code,
                    "techcard_name": "",
                    "count_total": 0,
                    "count_made": 0,
                    "count_expected": 0,
                    "completion_percentage": 0,
                    "price_total": 0,
                }
                main_page.append(row)
            else:
                for r in plan_dict["rows"]:
                    row = {
                        "plan_name": plan.code,
                        "techcard_name": r["techcard_name"],
                        "count_total": r["count_total"],
                        "count_made": r["count_made"],
                        "count_expected": r["count_expected"],
                        "completion_percentage": r["completion_percentage"],
                        "price_total": r["price_total"],
                    }
                    main_page.append(row)
            if partition:
                partition_page.append({
                    "plan_name": plan.code,
                    "data": plan_dict
                })

        table_info["sum_completion_percentage"] = round(
            (table_info["sum_count_made"] / table_info["sum_count_total"]) * 100 # noqa
            if table_info["sum_count_total"] > 0 else 0,
            2
        )

        main_page.append(table_info)
        return main_page, partition_page

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def excel_report(
            cls,
            session: SessionDep | AsyncSession,
            partition: bool,
            workshop_partition: bool,
            date_start: Optional[datetime] = None,
            date_end: Optional[datetime] = None,
            workshop_id: Optional[int] = None,
            plan_id: Optional[int] = None
    ) -> BytesIO:
        query = select(Plan)

        if plan_id:
            query = query.where(Plan.id == plan_id)
        else:
            query = query.where(
                Plan.execution_date >= date_start,
                Plan.execution_date <= date_end
            )

        plans = (await PlanDAO.paginate(
            session=session,
            base_query=query
        )).values

        plan_ids = [plan.id for plan in plans]

        products_dist = await PlanDAO.get_products_dist(
            session=session,
            plan_ids=plan_ids,
        )

        data = []
        for val in products_dist['values']:
            if workshop_id is not None and val['workshop'].id != workshop_id:
                continue

            for dest in val['workshops_dest']:
                data.append([
                    val['plan_id'],
                    val['workshop'].name,
                    val['product'].name,
                    dest['count_planned'],
                    dest['count_fact'],
                    dest['workshop'].name
                    if dest['workshop'] else None,
                    val['measure']
                ])

        base_query = select(Plan).where(Plan.id.in_(plan_ids))
        plans = (await PlanDAO.paginate(
            session=session,
            base_query=base_query
        )).values

        return excel_plan_report(
            data=data,
            partition=partition,
            plans=plans,
            workshop_partition=workshop_partition
        )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def transfer_tasks_to_new_plan(
        cls,
        session: SessionDep | AsyncSession,
        transfer_tasks_data: TransferPlanUpdateRequest
    ) -> None:
        updated_tasks = []
        old_task_create = []
        old_plan_tasks = await TaskDAO.get_cur_plan_tasks_structure(
            session=session,
            plan_id=transfer_tasks_data.old_plan_id,
            status=cfg.TaskStatuses.WORK
        )
        new_plan_tasks = await TaskDAO.get_cur_plan_tasks_structure(
            session=session,
            plan_id=transfer_tasks_data.new_plan_id,
            status=cfg.TaskStatuses.PLANNED
        )
        for key in old_plan_tasks:
            count_shipped_old = old_plan_tasks[key]['count_shipped']
            count_accepted_old = old_plan_tasks[key]['count_accepted']
            count_total_old = old_plan_tasks[key]['count_total']
            if new_plan_tasks.get(key):
                if (count_shipped_old > 0 and
                        count_shipped_old + count_accepted_old >=
                        count_total_old):
                    continue
                updated_tasks.append({
                    "id": new_plan_tasks[key]["id"],
                    "count_total":
                        new_plan_tasks[key]['count_total'] +
                        count_total_old,
                    "count_shipped":
                        new_plan_tasks[key]['count_shipped'] +
                        count_shipped_old,
                    "count_accepted":
                        new_plan_tasks[key]['count_accepted'] +
                        count_accepted_old
                })
            else:
                count_accepted_new = count_shipped_old + count_accepted_old
                if count_total_old > count_accepted_new:
                    old_task_create.append({
                        "plan_id": transfer_tasks_data.new_plan_id,
                        "workshop_recipient_id":
                            old_plan_tasks[key]['workshop_recipient_id'],
                        "count_total": count_total_old,
                        "count_shipped": 0,
                        "count_accepted": count_accepted_new,
                        "status": cfg.TaskStatuses.PLANNED,
                        "product_id": old_plan_tasks[key]['product_id'],
                        "workshop_cooking_id":
                            old_plan_tasks[key]['workshop_cooking_id'],
                        "distribution": old_plan_tasks[key]['distribution']
                    })
        await TaskDAO.create_many(
            session=session,
            values_list=old_task_create
        )
        await TaskDAO.update_many(
            session=session,
            values_list=updated_tasks
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def create_plan_report(
            cls,
            session: SessionDep | AsyncSession,
            plan: Plan
    ) -> None:
        tasks_to_report = await PlanDAO.get_workshop_stats(
            session=session,
            plan_id=plan.id
        )

        orders_to_report = await TechcardDAO.get_techcards_report(
            session=session,
            plan_id=plan.id
        )

        output = build_excel_report(
            tasks_to_report,
            orders_to_report,
            plan.code
        )

        filename = f"{plan.code}-отчет.xlsx"

        minio_report_id = await minio_client.put(
            bucket="reports",
            file_data=output,
            file_name=filename
        )
        await PlanDAO.update(
            session=session,
            id=plan.id,
            minio_report_id=minio_report_id
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_plan_timetable(
            cls,
            session: AsyncSession,
            plan_id: int,
            search: Optional[str] = None,
            workshop_cooking_id: Optional[int] = None,
            workshop_recipient_id: Optional[int] = None,
            return_none: bool = True,
    ) -> TimetableResponse:
        task_query = select(Task).where(Task.plan_id == plan_id)

        workshop_recipient_ids = set()

        if workshop_recipient_id is not None:
            workshop_recipient = await WorkshopsDAO.get(
                session=session,
                id=workshop_recipient_id,
            )

            workshop_recipient_ids.add(workshop_recipient_id)

            if workshop_recipient.parent_id:
                workshop_recipient_ids.add(workshop_recipient.parent_id)

            if (workshop_recipient.is_splitting or
                    workshop_recipient.child_workshops):
                child_ids = {
                    child.id for child in workshop_recipient.child_workshops
                }
                workshop_recipient_ids.update(child_ids)

            task_query = task_query.where(
                Task.workshop_cooking_id.in_(workshop_recipient_ids),
            )

        tasks = (await TaskDAO.paginate(
            session=session,
            base_query=task_query,
            include_nullable=False
        )).values

        if not return_none:
            tasks = [t for t in tasks if t.start_datetime is not None]

        if not tasks:
            return TimetableResponse(items=[])

        product_ids = {
            task.product_id for task in tasks
        }

        query = select(TechcardProduct).where(
            TechcardProduct.product_id.in_(product_ids)
        ).options(joinedload(TechcardProduct.product))
        tps = (await TechcardDAO.paginate(
            session=session,
            base_query=query
        )).values

        source_tp = {
            tp.product_id: (tp.count, tp.id)
            for tp in tps
        }
        parent_tp_ids = {
            tp_id
            for _, (_, tp_id) in source_tp.items()
        }

        query = select(TechcardProduct).where(
            TechcardProduct.parent_id.in_(parent_tp_ids)
        ).options(joinedload(TechcardProduct.product))
        child_tps = (await TechcardDAO.paginate(
            session=session,
            base_query=query
        )).values

        children = {}
        for tp in child_tps:
            children.setdefault(tp.parent_id, [])

            children[tp.parent_id].append((
                tp.count,
                tp.product.id,
                tp.product.workshop_id,
                tp.product.name
            ))

        result = {
            prod_id: {
                "children": children.get(tp_id, []),
                "root_count": count
            }
            for prod_id, (count, tp_id) in source_tp.items()
        }

        raw_items = []
        for task in tasks:
            node = result.get(task.product_id)

            root_cnt = node["root_count"]

            for (
                child_cnt,
                _,
                child_ws_id,
                child_name
            ) in node["children"]:
                raw_items.append({
                    "product": child_name,
                    "workshop_cooking_id": child_ws_id,
                    "workshop_recipient_id": task.workshop_cooking_id,
                    "sending_time": task.start_datetime,
                    "count": (
                        (child_cnt / root_cnt) * task.count_total
                        if root_cnt else 0
                    ),
                })

        merged = {}
        for item in raw_items:
            key = (
                item["product"],
                item["workshop_cooking_id"],
                item["workshop_recipient_id"],
                item["sending_time"],
            )

            if key in merged:
                merged[key]["count"] += item["count"]
            else:
                merged[key] = dict(item)

        items = list(merged.values())

        def _accept(i: dict) -> bool:
            product = i["product"].lower()
            if search and search.lower() not in product:
                return False

            if (workshop_cooking_id and
                    i["workshop_cooking_id"] != workshop_cooking_id):
                return False

            if (workshop_recipient_id and
                    i["workshop_recipient_id"] not in workshop_recipient_ids):
                return False

            return True

        items = [i for i in items if _accept(i)]

        dto_items = [
            TimetableItem(
                product=i["product"],
                workshop_cooking_id=i["workshop_cooking_id"],
                workshop_recipient_id=i["workshop_recipient_id"],
                count=round(i["count"], 6),
                sending_time=i["sending_time"],
            )
            for i in items
        ]

        return TimetableResponse(items=dto_items)
