from datetime import datetime
from typing import Any, Dict, List, Optional, Unpack

from fastapi import HTTPException, status

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.config import Config as cfg
from src.dao.base import BaseDAO, ModelType
from src.dao.models import Distribution, Order, Product, User, Workshop
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.orders.utils import get_order_name, get_techcard_from_techcards
from src.products.dao import ProductDAO
from src.tasks.dao import TaskDAO
from src.techcards.dao import TechcardDAO


class OrderDAO(BaseDAO[Order]):
    model = Order
    options = [selectinload(Order.techcard),
               selectinload(Order.product).selectinload(
                   Product.workshop).selectinload(Workshop.parent_workshop),
               selectinload(Order.product).selectinload(
                   Product.workshop_storage).selectinload(
                   Workshop.parent_workshop),
               selectinload(Order.product).selectinload(
                   Product.importance_line).selectinload(
                   Workshop.parent_workshop),
               selectinload(Order.product).selectinload(
                   Product.labour_hours),
               selectinload(Order.distributions),
               selectinload(Order.plan)]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create(
            cls,
            session: SessionDep | AsyncSession,
            modifier_id: int,
            from_file: bool = False,
            **values: Unpack[Dict[str, Any]]
    ) -> ModelType:

        from src.plans.dao import PlanDAO

        plan = await PlanDAO.get(
            session=session,
            id=values['plan_id']
        )
        if plan.status == cfg.ProductionStatuses.DONE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Нельзя добавлять заказ в план, который исполнен"
            )

        distributions = values.get('distributions')
        if 'distributions' in values:
            del values['distributions']

        if values.get('product_id'):

            query = select(cls.model).where(cls.model.status.in_([
                cfg.ProductionStatuses.ARCHIVE,
                cfg.ProductionStatuses.WORK
            ]))
            # Проверяем существующие заказы по product_id
            exist_orders = (await cls.paginate(
                session=session,
                base_query=query,
                customer=values['customer'],
                product_id=values['product_id'],
                plan_id=values['plan_id']
            )).values
            if exist_orders:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Такой заказ уже существует"
                )

            # Проверяем что продукт является заготовкой
            product = await ProductDAO.get(session=session,
                                           id=values['product_id'])
            if not product.is_billet:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Заказ можно создавать только по заготовкам."
                )
            # Ищем готовые техкарты для продукта
            done_techcards = [
                tech_prod.techcard
                for tech_prod in product.techcard_products
                if tech_prod.techcard.status == cfg.TechcardStatuses.DONE
            ]

            if not done_techcards:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Не найдено готовых техкарт для данного продукта"
                )

        # Проверяем техкарту если она передана напрямую
        elif values.get('techcard_id'):

            query = select(cls.model).where(cls.model.status.in_([
                cfg.ProductionStatuses.ARCHIVE,
                cfg.ProductionStatuses.WORK
            ]))
            exist_orders = (await cls.paginate(
                session=session,
                base_query=query,
                customer=values['customer'],
                techcard_id=values['techcard_id'],
                plan_id=values['plan_id']
            )).values

            if exist_orders:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Такой заказ уже существует"
                )

            techcard = await TechcardDAO.get(session=session,
                                             id=values['techcard_id'])
            if techcard.status != cfg.TechcardStatuses.DONE:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Техкарта должна быть в статусе готова."
                )
            if techcard.additional_count and from_file:
                values['count'] += techcard.additional_count

        else:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Укажите либо продукт, либо техкарту"
            )

        await TaskDAO.update_plan_tasks(
            session=session,
            plan_id=values['plan_id'],
            delta=values['count'],
            techcard_id=values.get('techcard_id'),
            product_id=values.get('product_id'),
            modifier_id=modifier_id
        )
        # Если не нашли существующих заказов, создаем новый
        order = await super().create(
            session=session,
            modifier_id=modifier_id,
            **values
        )

        if distributions:
            data = [
                {
                    'order_id': order.id,
                    'name': distribution['name'],
                    'shipment_date': distribution['shipment_date'],
                    'count': distribution['count']
                }
                for distribution in distributions
            ]
            distributions = await DistributionDAO.create_many(
                session=session, values_list=data
            )
            order.distributions = distributions
            for distribution in distributions:
                await TaskDAO.update_plan_tasks(
                    session=session,
                    plan_id=values['plan_id'],
                    delta=distribution.count,  # noqa
                    techcard_id=values.get('techcard_id'),
                    modifier_id=modifier_id,
                    distribution=distribution.name,  # noqa
                    shipment_date=distribution.shipment_date  # noqa
                )

        return order

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_order_from_file(
            cls,
            session: SessionDep | AsyncSession,
            modifier_id: int,
            plan_id: int,
            techcard_id: int,
            count_order: int,
            customer: str,
            created_date: datetime,
            creator_id: int,
            distribution_name: str,
            distribution_count: int,
            distribution_shipment_date: datetime,
            distribution_created_date: datetime
    ) -> ModelType:
        techcard = await TechcardDAO.get(session=session, id=techcard_id)
        if techcard.status != cfg.TechcardStatuses.DONE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Техкарта должна быть в статусе готова."
            )

        exist_orders = (await cls.paginate(
            session=session,
            customer=customer,
            techcard_id=techcard_id,
            plan_id=plan_id,
            status=cfg.ProductionStatuses.ARCHIVE
        )).values

        if exist_orders:
            exist_distribution = (await DistributionDAO.paginate(
                session=session,
                order_id=exist_orders[0].id,
                name=distribution_name,
                shipment_date=distribution_shipment_date
            )).values
            if exist_distribution:
                delta = distribution_count - exist_distribution[0].count
                await BaseDAO.update.__func__(
                    cls=DistributionDAO,
                    session=session,
                    id=exist_distribution[0].id,
                    count=distribution_count
                )
            else:
                delta = distribution_count
                await BaseDAO.create.__func__(
                    cls=DistributionDAO,
                    session=session,
                    order_id=exist_orders[0].id,
                    name=distribution_name,
                    count=distribution_count,
                    created_date=distribution_created_date,
                    shipment_date=distribution_shipment_date
                )
            await TaskDAO.update_plan_tasks(
                session=session,
                plan_id=plan_id,
                delta=delta,
                techcard_id=techcard_id,
                modifier_id=modifier_id,
                distribution=distribution_name,
                shipment_date=distribution_shipment_date
            )
            await TaskDAO.update_plan_tasks(
                session=session,
                plan_id=plan_id,
                delta=delta,
                techcard_id=techcard_id,
                modifier_id=modifier_id
            )
            order = await super().update(
                session=session,
                id=exist_orders[0].id,
                count=exist_orders[0].count + delta
            )

        else:
            if techcard.additional_count:
                count_order += techcard.additional_count
            await TaskDAO.update_plan_tasks(
                session=session,
                plan_id=plan_id,
                delta=count_order,
                techcard_id=techcard_id,
                modifier_id=modifier_id
            )
            order = await super().create(
                session=session,
                modifier_id=modifier_id,
                plan_id=plan_id,
                techcard_id=techcard_id,
                count=count_order,
                customer=customer,
                created_date=created_date,
                creator_id=creator_id
            )
            await BaseDAO.create.__func__(
                cls=DistributionDAO,
                session=session,
                order_id=order.id,
                name=distribution_name,
                count=distribution_count,
                created_date=distribution_created_date,
                shipment_date=distribution_shipment_date
            )
            await TaskDAO.update_plan_tasks(
                session=session,
                plan_id=order.plan_id,
                delta=distribution_count,
                techcard_id=order.techcard_id,
                modifier_id=modifier_id,
                distribution=distribution_name,
                shipment_date=distribution_shipment_date
            )

        return order

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update(
            cls,
            session: SessionDep | AsyncSession,
            id: int, # noqa
            modifier_id: int,
            **values: Unpack[Dict[str, Any]]
    ) -> ModelType:

        order = await cls.get(session=session, id=id)
        if order.plan.status == cfg.ProductionStatuses.DONE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Нельзя обновлять заказ из плана, который исполнен"
            )
        if values.get('count'):
            await TaskDAO.update_plan_tasks(
                session=session,
                plan_id=order.plan_id,  # noqa
                delta=values['count'] - order.count,
                techcard_id=order.techcard_id,  # noqa
                product_id=order.product_id,  # noqa
                modifier_id=modifier_id
            )
        order = await super().update(session=session, id=id, **values)

        return order

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_orders_from_file(
            cls,
            session: SessionDep | AsyncSession,
            file_info: List[Dict],
            customer_id: str,
            plan_id: int,
            creator: User
    ) -> List:
        for create_order in file_info:
            for shipment_order in create_order['orders_info']:
                for order in shipment_order['orders']:
                    if order['name']['error'] or order['count']['error'] or \
                            order['measure']['error']:
                        order['reason'] = 'Ошибка парсинга'
                        order['matched'] = None
                        continue
                    techcards = (
                        await TechcardDAO.paginate(session=session)
                    ).values
                    techcard, matched = get_techcard_from_techcards(
                        order,
                        techcards
                    )
                    if not techcard:
                        order['reason'] = 'Техкарта не существует'
                        order['matched'] = None
                        continue
                    if techcard.status != cfg.TechcardStatuses.DONE:
                        order['reason'] = ('Попытка создать заказ по не '
                                           'готовой техкарте')
                        order['matched'] = None
                        continue
                    new_order = await OrderDAO.create_order_from_file(
                        session=session,
                        modifier_id=creator.id,
                        plan_id=plan_id,
                        techcard_id=techcard.id,
                        count_order=order['count']['value'],
                        customer=customer_id,
                        created_date=create_order['created_date'],
                        creator_id=creator.id,
                        distribution_name=order['distribution_center'],
                        distribution_count=order['count']['value'],
                        distribution_shipment_date=shipment_order[
                            'shipment_date'],
                        distribution_created_date=create_order['created_date']
                    )
                    order['order'] = new_order
                    order['matched'] = matched
                    if matched:
                        reason = "Получено путем strip + lowercase"
                    else:
                        reason = "Получено путем точного совпадения"
                    order['reason'] = reason

        return file_info

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def delete(
            cls,
            session: SessionDep | AsyncSession,
            order_id: int,
            modifier_id: int
    ) -> Order:

        order = await OrderDAO.get(id=order_id)
        if order.plan.status == cfg.ProductionStatuses.DONE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Нельзя удалять заказ из плана, который исполнен"
            )
        await TaskDAO.update_plan_tasks(
            plan_id=order.plan_id,
            delta=-order.count,
            modifier_id=modifier_id,
            techcard_id=order.techcard_id,
            product_id=order.product_id
        )
        distributions = (await DistributionDAO.paginate(
            session=session,
            order_id=order_id
        )).values
        for distribution in distributions:
            await TaskDAO.update_plan_tasks(
                session=session,
                plan_id=order.plan_id,  # noqa
                delta=-distribution.count,
                techcard_id=order.techcard_id,  # noqa
                modifier_id=modifier_id,
                distribution=distribution.name,
                shipment_date=distribution.shipment_date
            )
        await super().delete(id=order.id)

        return order

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def order_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            search_fields: Optional[list] = None,
            alphabet_sort: bool = True,
            distributions: Optional[List[str]] = None,
            shipment_dates: Optional[List[datetime]] = None,
            **filters: Any
    ) -> PagePaginate:

        query = select(cls.model)

        if distributions or shipment_dates:
            query = (
                query.join(Distribution, cls.model.id == Distribution.order_id)
            )
            if distributions:
                query = query.where(Distribution.name.in_(distributions))
            if shipment_dates:
                query = (
                    query
                    .where(Distribution.shipment_date.in_(shipment_dates))
                )

        orders_info = await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            search_fields=search_fields,
            base_query=query,
            **filters
        )

        for order in orders_info.values:
            session.expunge(order)
            for distribution in order.distributions:
                session.expunge(distribution)
        if alphabet_sort:
            orders_info.values.sort(key=get_order_name)

        if distributions or shipment_dates:
            for order in orders_info.values:
                order.distributions = [
                    distribution for distribution in order.distributions if
                    (not distributions or
                     distribution.name in distributions) and
                    (not shipment_dates or
                     distribution.shipment_date in shipment_dates)
                ]
        return orders_info


class DistributionDAO(BaseDAO[Distribution]):
    model = Distribution
    options = [selectinload(Distribution.order)]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create(
            cls,
            session: SessionDep | AsyncSession,
            order: Order,
            modifier_id: int,
            **values: Unpack[Dict[str, Any]]
    ) -> ModelType:
        exist_distributions = (await DistributionDAO.paginate(
            session=session,
            order_id=order.id,
            name=values['name'],
            shipment_date=values['shipment_date']
        )).values
        if exist_distributions:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Такой заказ уже существует"
            )
        else:
            from src.plans.dao import PlanDAO

            plan = await PlanDAO.get(
                session=session,
                id=order.plan_id
            )
            if plan.status == cfg.ProductionStatuses.DONE:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Нельзя добавлять заказ в план, который исполнен"
                )
            await TaskDAO.update_plan_tasks(
                session=session,
                plan_id=order.plan_id,  # noqa
                delta=values['count'],
                techcard_id=order.techcard_id,  # noqa
                modifier_id=modifier_id,
                distribution=values['name'],
                shipment_date=values['shipment_date']
            )
            distribution = await super().create(
                session=session,
                order_id=order.id,
                **values
            )
        return distribution

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update(
            cls,
            session: SessionDep | AsyncSession,
            distribution_id: int,
            order_id: int,
            modifier_id: int,
            count: float
    ) -> ModelType:
        order = await OrderDAO.get(session=session, id=order_id)
        if order.plan.status == cfg.ProductionStatuses.DONE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Нельзя изменять заказ в плане, который исполнен"
            )
        distribution = await DistributionDAO.get(
            session=session,
            id=distribution_id
        )
        await TaskDAO.update_plan_tasks(
            session=session,
            plan_id=order.plan_id,  # noqa
            delta=count - distribution.count,
            techcard_id=order.techcard_id,  # noqa
            modifier_id=modifier_id,
            distribution=distribution.name,  # noqa
            shipment_date=distribution.shipment_date  # noqa
        )
        distribution = await super().update(
            session=session,
            id=distribution_id,
            count=count
        )
        return distribution

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def delete(
            cls,
            session: SessionDep | AsyncSession,
            distribution_id: int,
            order_id: int,
            modifier_id: int
    ) -> ModelType:
        order = await OrderDAO.get(session=session, id=order_id)
        if order.plan.status == cfg.ProductionStatuses.DONE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Нельзя удалять заказ в плане, который исполнен"
            )
        distribution = await super().delete(
            session=session, id=distribution_id
        )
        await TaskDAO.update_plan_tasks(
            session=session,
            plan_id=order.plan_id,  # noqa
            delta=-distribution.count,  # noqa
            modifier_id=modifier_id,
            techcard_id=order.techcard_id,  # noqa
            distribution=distribution.name,
            shipment_date=distribution.shipment_date
        )
        return distribution

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def delete_many_orders(
            cls,
            session: SessionDep | AsyncSession,
            distribution_ids: List[int],
            modifier_id: int
    ) -> PagePaginate:
        base_query = select(Distribution).where(
            Distribution.id.in_(distribution_ids))

        distributions = await DistributionDAO.paginate(
            session=session, base_query=base_query
        )

        for distribution in distributions.values:
            await DistributionDAO.delete(
                session=session,
                distribution_id=distribution.id,
                order_id=distribution.order_id,
                modifier_id=modifier_id
            )

        return distributions
