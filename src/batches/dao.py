from typing import Optional

from fastapi import HTTPException, status

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.batches.schemas import BatchRequest, BatchUpdateRequest
from src.config import Config as cfg
from src.dao.base import BaseDAO
from src.dao.models import Batch, BatchUnit, Product, Supply, Task, Workshop
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.supplies.dao import SupplyDAO
from src.tasks.dao import TaskDAO, TaskLoggerDAO
from src.utils import round_up_three_characters


class BatchDAO(BaseDAO[Batch]):
    model = Batch
    options = [
        selectinload(Batch.product).selectinload(
            Product.workshop).selectinload(Workshop.parent_workshop),
        selectinload(Batch.product).selectinload(Product.labour_hours),
        selectinload(Batch.product).selectinload(
            Product.workshop_storage).selectinload(Workshop.parent_workshop),
        selectinload(Batch.product).selectinload(
            Product.importance_line).selectinload(Workshop.parent_workshop),
        selectinload(Batch.workshop_sender).selectinload(
            Workshop.parent_workshop),
        selectinload(Batch.workshop_recipient).selectinload(
            Workshop.parent_workshop),
        selectinload(Batch.task).selectinload(Task.plan)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_batch(
            cls,
            session: SessionDep | AsyncSession,
            batch_data: BatchRequest,
            sender_id: int,
    ) -> Optional[Batch]:
        from src.techcards.dao import TechcardProductDAO

        # Получаем задачу и связанные с ней технические карты
        task = await TaskDAO.get(
            session=session, id=batch_data.task_id
        )
        techcard_products = (await TechcardProductDAO.paginate(
            session=session,
            product_id=task.product_id
        )).values
        if not techcard_products:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Не удалось отправить партию. "
                       "Продукт техкарты не существует."
            )

        # Обновляем показатели задачи в зависимости от наличия
        # workshop_recipient_id
        update_fields = {
            "count_total": max(
                task.count_total,
                task.count_shipped + batch_data.count_sent +
                task.count_accepted
            )
        }
        if task.workshop_recipient_id:
            update_fields["count_shipped"] = (task.count_shipped +
                                              batch_data.count_sent)
        else:
            update_fields["count_accepted"] = (task.count_accepted +
                                               batch_data.count_sent)
        await TaskDAO.update(session=session, id=task.id, **update_fields)

        # Определяем, какие дочерние продукты участвуют в операции
        if (techcard_products[0].child_techcard_products and
                techcard_products[0].parent_techcard_product):
            child_products = techcard_products[0].child_techcard_products
        else:
            child_products = [techcard_products[0]]

        # Получаем запасы для всех дочерних продуктов единым запросом
        child_product_ids = [child.product_id for child in child_products]
        query = select(Supply).where(Supply.product_id.in_(child_product_ids))
        distribution, shipment_date = None, None
        if task.workshop_cooking.workshop_type == cfg.WorkshopType.DELIVERYWORKSHOP:  # noqa
            distribution = task.distribution
            shipment_date = task.shipment_date
        supplies_result = await SupplyDAO.paginate(
            session=session,
            base_query=query,
            workshop_id=task.product.workshop_id,
            distribution=distribution,
            shipment_date=shipment_date
        )
        supplies = supplies_result.values
        supplies_mapping = {supply.product_id: supply for supply in supplies}

        # Создаем отсутствующие запасы
        missing_children = [child for child in child_products if
                            child.product_id not in supplies_mapping]
        if missing_children:
            create_data = []
            for child in missing_children:
                distribution, shipment_date = None, None
                if (task.workshop_cooking.workshop_type ==
                        cfg.WorkshopType.DELIVERYWORKSHOP):
                    distribution = task.distribution
                    shipment_date = task.shipment_date
                value = {
                    "workshop_id": task.product.workshop_id,
                    "product_id": child.product_id,
                    "count_stock": 0,
                    "distribution": distribution,
                    "shipment_date": shipment_date
                }
                create_data.append(value)
            new_supplies = await SupplyDAO.create_many(
                session=session,
                values_list=create_data
            )
            for supply in new_supplies:
                supplies_mapping[supply.product_id] = supply

        # Расчет новых значений запасов для каждого дочернего продукта и
        # массовое обновление
        update_supply_data = []
        for child in child_products:
            supply = supplies_mapping[child.product_id]
            new_supply_count = round_up_three_characters(
                supply.count_stock - batch_data.count_sent * child.count /
                techcard_products[0].count
            )
            update_supply_data.append(
                {"id": supply.id, "count_stock": new_supply_count}
            )
        if update_supply_data:
            await SupplyDAO.update_many(
                session=session,
                values_list=update_supply_data
            )

        # Обработка добавления запасов в следующий цех
        # (если есть родительский продукт)
        if techcard_products[0].parent_techcard_product:
            # Определяем product_id для следующего цеха
            next_product_id = task.product_id
            if (task.workshop_recipient.workshop_type ==
                    cfg.WorkshopType.DELIVERYWORKSHOP):
                next_product_id = (
                    techcard_products[0].parent_techcard_product.product_id
                )
            distribution, shipment_date = None, None
            if (task.workshop_recipient.workshop_type ==
                    cfg.WorkshopType.DELIVERYWORKSHOP):
                distribution = task.distribution
                shipment_date = task.shipment_date
            next_supplies_result = await SupplyDAO.paginate(
                session=session,
                workshop_id=task.workshop_recipient_id,
                product_id=next_product_id,
                distribution=distribution,
                shipment_date=shipment_date
            )
            next_supplies = next_supplies_result.values
            if not next_supplies:
                next_supply = await SupplyDAO.create(
                    session=session,
                    product_id=next_product_id,
                    workshop_id=task.workshop_recipient_id,
                    count_stock=0,
                    distribution=distribution,
                    shipment_date=shipment_date
                )
            else:
                next_supply = next_supplies[0]

            batch = await cls.create(
                session=session,
                sender_id=sender_id,
                product_id=task.product_id,
                workshop_sender_id=task.product.workshop_id,
                workshop_recipient_id=task.workshop_recipient_id,
                task_id=task.id,
                count_sent=batch_data.count_sent,
                distribution=task.distribution
            )

            await TaskLoggerDAO.create(
                session=session,
                task_id=task.id,
                batch_id=batch.id,
                user_id=sender_id,
                action=cfg.TaskAction.SEND
            )

            if task.product.workshop_id == task.workshop_recipient_id:
                await SupplyDAO.update(
                    session=session,
                    id=next_supply.id,
                    count_stock=next_supply.count_stock + batch_data.count_sent
                )
                await TaskDAO.update(
                    session=session,
                    id=task.id,
                    count_shipped=task.count_shipped - batch_data.count_sent,
                    count_accepted=task.count_accepted + batch_data.count_sent
                )
                task = await TaskDAO.get(session=session, id=task.id)
                task.preparing_response()
                if task.count_shipped == task.count_work == 0:
                    new_status = cfg.TaskStatuses.DONE
                    await TaskDAO.update(
                        session=session,
                        id=task.id,
                        status=new_status)
                await cls.update(
                    session=session,
                    id=batch.id,
                    recipient_id=sender_id,
                    count_received=batch.count_sent,
                    status=cfg.ProductionStatuses.DONE
                )
                await TaskLoggerDAO.create(
                    session=session,
                    task_id=task.id,
                    batch_id=batch.id,
                    user_id=sender_id,
                    action=cfg.TaskAction.ACCEPT
                )
        else:
            # Если родительского продукта нет, сразу создаем партию
            # с финишными данными
            batch = await cls.create(
                session=session,
                sender_id=sender_id,
                product_id=task.product_id,
                workshop_sender_id=task.product.workshop_id,
                task_id=task.id,
                count_sent=batch_data.count_sent,
                distribution=task.distribution,
                recipient_id=sender_id,
                count_received=batch_data.count_sent,
                status=cfg.ProductionStatuses.DONE
            )

        return batch

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_batch(
            cls,
            session: SessionDep | AsyncSession,
            batch_id: int,
            batch_data: BatchUpdateRequest,
            recipient_id: int,
    ) -> Optional[Batch]:
        if batch_data.count_sent > 0:
            batch = await BatchDAO.get(
                session=session,
                id=batch_id
            )
            if (batch.count_received + batch.count_rejected >
                    batch_data.count_sent):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Недопустимое количество",
                )
            new_count_shipped = (
                batch.task.count_shipped - batch.count_sent +
                batch_data.count_sent
            )
            new_count_total = (
                batch.task.count_total - batch.count_sent +
                batch_data.count_sent
            )
            new_status = cfg.TaskStatuses.DONE
            if (new_count_shipped + batch.task.count_accepted !=
                    new_count_total):
                new_status = cfg.TaskStatuses.WORK
            await TaskDAO.update(
                session=session,
                id=batch.task.id,
                count_shipped=new_count_shipped,
                count_total=new_count_total,
                status=new_status
            )
            batch = await BatchDAO.update(
                session=session,
                id=batch_id,
                count_sent=batch_data.count_sent
            )
            return batch
        from src.techcards.dao import TechcardProductDAO

        batch = await BatchDAO.get(session=session, id=batch_id)
        if batch.status == cfg.ProductionStatuses.DONE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Невозможно повторно принять партию"
            )
        if (batch.count_sent < batch_data.count_received +
                batch_data.count_rejected + batch.count_rejected +
                batch.count_received):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Невозможно принять и отклонить больше, "
                       "чем было отправлено"
            )
        if batch_data.count_rejected > 0 and not batch_data.comment:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Укажите причину по который часть поставки "
                       "не принята"
            )
        product_id = batch.product_id
        count_stock = batch_data.count_received
        if (batch.workshop_recipient.workshop_type ==
                cfg.WorkshopType.DELIVERYWORKSHOP):
            techcard_products = (await TechcardProductDAO.paginate(
                session=session,
                product_id=batch.product_id
            )).values
            if not techcard_products:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Не удалось отправить партию. "
                           "Продукт техкарты не существует."
                )
            product_id = techcard_products[0].parent_techcard_product.product_id  # noqa
            count_stock = batch_data.count_received / techcard_products[0].count  # noqa
        distribution = None
        if batch.workshop_recipient.workshop_type == cfg.WorkshopType.DELIVERYWORKSHOP:  # noqa
            distribution = batch.distribution
        supplies = (await SupplyDAO.paginate(
            session=session,
            workshop_id=batch.workshop_recipient_id,
            product_id=product_id,
            distribution=distribution
        )).values
        if not supplies:
            await SupplyDAO.create(
                session=session,
                product_id=product_id,
                workshop_id=batch.workshop_recipient_id,
                count_stock=count_stock,
                distribution=distribution
            )
        else:
            supply = supplies[0]
            await SupplyDAO.update(
                session=session,
                id=supply.id,
                count_stock=supply.count_stock + count_stock
            )
        task = await TaskDAO.get(session=session, id=batch.task_id)
        new_count_shipped = (task.count_shipped -
                             batch_data.count_received -
                             batch_data.count_rejected)
        new_count_accepted = (task.count_accepted +
                              batch_data.count_received)
        await TaskDAO.update(
            session=session,
            id=task.id,
            count_shipped=new_count_shipped,
            count_accepted=new_count_accepted
        )
        if (batch.count_sent == batch_data.count_received +
                batch_data.count_rejected + batch.count_rejected +
                batch.count_received):
            task = await TaskDAO.get(session=session, id=task.id)
            task.preparing_response()
            if task.count_shipped == task.count_work == 0:
                await TaskDAO.update(
                    session=session,
                    id=task.id,
                    status=cfg.TaskStatuses.DONE
                )
            await BatchDAO.update(
                session=session,
                id=batch_id,
                recipient_id=recipient_id,
                count_received=(batch.count_received +
                                batch_data.count_received),
                count_rejected=(batch.count_rejected +
                                batch_data.count_rejected),
                status=cfg.ProductionStatuses.DONE,
                comment=batch.comment + batch_data.comment
            )
            await TaskLoggerDAO.create(
                session=session,
                task_id=task.id,
                batch_id=batch.id,
                user_id=recipient_id,
                action=cfg.TaskAction.ACCEPT
            )
        else:
            await BatchDAO.update(
                session=session,
                id=batch_id,
                count_received=(batch.count_received +
                                batch_data.count_received),
                count_rejected=(batch.count_rejected +
                                batch_data.count_rejected),
                comment=batch.comment + batch_data.comment
            )
        return batch

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def batch_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            plan_id: Optional[int] = None,
            journal: Optional[bool] = False,
            search_query: Optional[str] = None,
            alphabet_sort: bool = True,
            **filters: Optional[dict]
    ) -> Optional[PagePaginate]:
        # Удаляем None значения из фильтров
        filters = {k: v for k, v in filters.items() if v is not None}

        query = select(cls.model)

        if journal:
            query = query.where(cls.model.count_sent !=
                                cls.model.count_received)

        query = query.join(Product, cls.model.product_id == Product.id)

        if alphabet_sort:
            query = query.order_by(func.lower(Product.name))
        else:
            query = query.order_by(desc(func.lower(Product.name)))

        if search_query:
            query_text = f"%{search_query.strip().lower()}%"
            query = query.where(func.lower(Product.name).like(query_text))

        if plan_id:
            query = (query.join(Task, Batch.task_id == Task.id)
                     .where(Task.plan_id == plan_id))

        batches_info = await cls.paginate(
            session=session,
            page=page,
            include_nullable=False,
            page_size=page_size,
            base_query=query,
            **filters
        )
        for batch in batches_info.values:
            if batch.task.plan_id:
                batch.plan_code = batch.task.plan.code
                batch.plan_id = batch.task.plan_id
        return batches_info

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def delete_batch(
            cls,
            session: SessionDep | AsyncSession,
            batch_id: int
    ) -> Batch:
        batch = await BatchDAO.get(
            session=session,
            id=batch_id
        )
        if batch.count_received > 0 or batch.count_rejected > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Невозможно удалить партию",
            )
        await TaskDAO.update(
            session=session,
            id=batch.task.id,
            count_shipped=batch.task.count_shipped - batch.count_sent
        )
        await BatchDAO.delete(
            session=session,
            id=batch_id
        )
        return batch


class BatchUnitDAO(BaseDAO[BatchUnit]):
    model = BatchUnit
    options = [
        selectinload(BatchUnit.batch)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def batch_unit_paginate(
            cls,
            session: SessionDep | AsyncSession,
            batch_id: int,
            page: int = 1,
            page_size: int = -1,
            **filters: Optional[dict]
    ) -> PagePaginate:
        filters = {k: v for k, v in filters.items() if v is not None}

        return await cls.paginate(
            session=session,
            page=page,
            batch_id=batch_id,
            page_size=page_size,
            **filters
        )
