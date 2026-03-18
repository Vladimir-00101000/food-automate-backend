from datetime import datetime
from typing import Optional

from fastapi import HTTPException, status

from sqlalchemy import and_, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.config import Config as cfg
from src.dao.base import BaseDAO
from src.dao.models import Product, Supply, SupplyHistory, Task, User, Workshop
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.products.dao import PriceHistoryDAO, ProductDAO
from src.supplies.schemas import SupplyRequest, SupplyUpdateMaterialRequest
from src.tasks.dao import TaskDAO
from src.utils import round_up_three_characters


class SupplyDAO(BaseDAO[Supply]):
    model = Supply
    options = [
        selectinload(Supply.product).selectinload(
            Product.workshop).selectinload(Workshop.parent_workshop),
        selectinload(Supply.product).selectinload(Product.labour_hours),
        selectinload(Supply.product).selectinload(
            Product.workshop_storage).selectinload(Workshop.parent_workshop),
        selectinload(Supply.product).selectinload(
            Product.importance_line).selectinload(Workshop.parent_workshop),
        selectinload(Supply.workshop).selectinload(Workshop.parent_workshop)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def put_new_price(
            cls,
            session: SessionDep | AsyncSession,
            product_id: int,
            add_count_stock: float,
            price: float,
            current_user_id: int,
            vat: int = 0
    ) -> None:
        product = await ProductDAO.get(session=session, id=product_id)
        cur_price = product.price if product.price else 0
        cur_count_stock = 0
        if cur_price:
            supplies = (await cls.paginate(
                session=session, product_id=product_id
            )).values
            for supply in supplies:
                if supply.count_stock > 0:
                    cur_count_stock += supply.count_stock
        new_price = round_up_three_characters(
            (cur_price * cur_count_stock + price / (1 + vat / 100)) /
            (cur_count_stock + add_count_stock)
        )

        await PriceHistoryDAO.create(
            session=session,
            user_id=current_user_id,
            modifier_date=datetime.now().replace(microsecond=0),
            product_id=product_id,
            price_value=new_price
        )
        await ProductDAO.update(
            session=session,
            id=product_id,
            price=new_price
        )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_supply(
            cls,
            session: SessionDep | AsyncSession,
            supply_data: SupplyRequest,
            current_user: User
    ) -> Supply:
        if supply_data.price:
            await SupplyDAO.put_new_price(
                session=session,
                product_id=supply_data.product_id,
                add_count_stock=supply_data.count_stock,
                price=supply_data.price,
                current_user_id=current_user.id
            )
        supplies = (await SupplyDAO.paginate(
            session=session,
            shipment_date=supply_data.shipment_date,
            workshop_id=supply_data.workshop_id,
            product_id=supply_data.product_id,
            distribution=supply_data.distribution
        )).values
        if supplies:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='Такой запас уже существует в данном цехе'
            )
        return await SupplyDAO.create(
            session=session,
            **supply_data.model_dump(exclude={'price'})
        )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_supplies_material(
            cls,
            session: SessionDep | AsyncSession,
            supply_data: SupplyUpdateMaterialRequest,
            current_user: User
    ) -> Supply:
        supplies = (await SupplyDAO.paginate(
            session=session,
            product_id=supply_data.product_id,
            workshop_id=supply_data.workshop_id
        )).values
        await SupplyDAO.put_new_price(
            session=session,
            product_id=supply_data.product_id,
            add_count_stock=supply_data.count,
            price=supply_data.price,
            current_user_id=current_user.id,
            vat=supply_data.vat
        )
        if not supplies:
            supply = await SupplyDAO.create(
                session=session,
                count_stock=supply_data.count,
                product_id=supply_data.product_id,
                workshop_id=supply_data.workshop_id
            )

        else:
            supply = await SupplyDAO.update(
                session=session,
                id=supplies[0].id,
                count_stock=supplies[0].count_stock + supply_data.count
            )
        # from src.plans.dao import PlanDAO
        # plan = (await PlanDAO.paginate(
        #     session=session,
        #     status=cfg.ProductionStatuses.WORK.value
        # )).values
        # if (plan and supply.product.workshop.workshop_type ==
        #         cfg.WorkshopType.ACCEPTANCEWORKSHOP.value):
        #     supply_history = (await SupplyHistoryDAO.paginate(
        #         session=session,
        #         produst_id=supply.product_id,
        #         workshop_id=supply.workshop_id,
        #         plan_id=plan[0].id
        #     )).values
        #     if supply_history:
        #         await SupplyHistoryDAO.update(
        #             session=session,
        #             id=supply_history[0].id,
        #             count=(supply_history[0].count + supply_data.count)
        #         )
        #     else:
        #         await SupplyHistoryDAO.create(
        #             session=session,
        #             plan_id=plan[0].id,
        #             workshop_id=supply.workshop_id,
        #             product_id=supply.product_id,
        #             count=supply_data.count
        #         )
        return await SupplyDAO.get_full_supply(
            session=session,
            supply_id=supply.id,
            supply=supply
        )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_supplies(
            cls,
            session: SessionDep | AsyncSession,
            supply: Supply,
            new_count_stock: float,
            current_user: User,
            new_price: Optional[int]
    ) -> None:
        if new_price:
            await SupplyDAO.put_new_price(
                session=session,
                product_id=supply.product_id,
                add_count_stock=new_count_stock - supply.count_stock,
                price=new_price,
                current_user_id=current_user.id
            )
        await SupplyDAO.update(
            session=session,
            id=supply.id,
            count_stock=new_count_stock
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def supplies_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            full_supplies: bool = False,
            shipment_date: datetime = None,
            alphabet_sort: bool = True,
            **filters: object
    ) -> PagePaginate:
        # Удаляем None значения из фильтров
        filters = {k: v for k, v in filters.items() if v is not None}

        query = select(cls.model)

        query = query.join(Product, cls.model.product_id == Product.id)

        if search_query:
            query_text = f"%{search_query.strip().lower()}%"
            query = query.where(func.lower(Product.name).like(query_text))

        if alphabet_sort:
            query = query.order_by(func.lower(Product.name))
        else:
            query = query.order_by(desc(func.lower(Product.name)))
        if shipment_date:
            filters['filters'] = filters
        supplies = await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            base_query=query,
            **filters
        )

        if full_supplies:
            for supply in supplies.values:
                await SupplyDAO.get_full_supply(
                    session=session,
                    supply_id=supply.id,
                    supply=supply
                )
            supplies.values.sort(
                key=lambda x: (
                    1 if x.count_stock < 0 else 0 if x.count_expected > 0
                    else 2
                )
            )

        return supplies

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_full_supply(
            cls,
            session: SessionDep | AsyncSession,
            supply_id: int,
            supply: Optional[Supply] = None
    ) -> Supply:
        from src.techcards.dao import TechcardProductDAO

        if not supply:
            supply = await SupplyDAO.get(session=session, id=supply_id)

        task_statuses = [cfg.TaskStatuses.WORK, cfg.TaskStatuses.PAUSED]

        query = (
            select(Task)
            .where(
                and_(
                    Task.status.in_(task_statuses)
                )
            )
        )
        product_id = supply.product_id
        coef = 1
        if supply.workshop.workshop_type == cfg.WorkshopType.DELIVERYWORKSHOP:
            techcard_products = (await TechcardProductDAO.paginate(
                session=session,
                product_id=product_id
            )).values
            if not techcard_products:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Не удалось отправить партию. "
                           "Продукт техкарты не существует."
                )
            if (techcard_products[0].product.workshop.workshop_type ==
                    cfg.WorkshopType.DELIVERYWORKSHOP):
                product_id = techcard_products[0].child_techcard_products[0].product_id  # noqa
                coef = techcard_products[0].child_techcard_products[0].count
        tasks = (await TaskDAO.paginate(
            session=session,
            base_query=query,
            workshop_recipient_id=supply.workshop_id,
            product_id=product_id,
            distribution=supply.distribution
        )).values
        supply.count_shipped, supply.count_expected = 0, 0
        for task in tasks:
            supply.count_shipped += task.count_shipped / coef
            supply.count_expected += (task.count_total - task.count_shipped -
                                      task.count_accepted) / coef
        return supply


class SupplyHistoryDAO(BaseDAO[SupplyHistory]):
    model = SupplyHistory
    options = [selectinload(SupplyHistory.product)]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_initial_statistics(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int
    ) -> None:
        supplies = await SupplyDAO.paginate(session=session)
        values_to_create = [
            {
                "plan_id": plan_id,
                "workshop_id": supply.workshop_id,
                "product_id": supply.product_id,
                "count": supply.count_stock
            }
            for supply in supplies.values
        ]

        await SupplyHistoryDAO.create_many(
            session=session,
            values_list=values_to_create
        )
