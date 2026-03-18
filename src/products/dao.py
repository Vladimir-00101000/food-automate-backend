from datetime import datetime
from typing import Optional

from fastapi import HTTPException, status

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.config import Config as cfg
from src.dao.base import BaseDAO
from src.dao.models import (LabourHour, PriceHistory, Product, TechcardProduct,
                            Workshop)
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.products.schemas import ProductRequest, ProductUpdateRequest


class ProductDAO(BaseDAO[Product]):
    model = Product
    options = [
        selectinload(Product.workshop).selectinload(Workshop.parent_workshop),
        selectinload(Product.workshop).selectinload(Workshop.child_workshops),
        selectinload(Product.importance_line).selectinload(
            Workshop.parent_workshop),
        selectinload(Product.labour_hours),
        selectinload(Product.workshop_storage).selectinload(
            Workshop.parent_workshop),
        selectinload(Product.techcard_products).selectinload(
            TechcardProduct.techcard
        ),
        selectinload(Product.labour_hours)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def add_product(
            cls,
            session: SessionDep | AsyncSession,
            product_data: ProductRequest
    ) -> Product:
        product = await ProductDAO.create(
            session=session,
            **product_data.dict(exclude={'labour_hours'}, exclude_unset=True)
        )
        if product.code == cfg.product_code_tag:
            new_code = f"{cfg.product_code_tag}{10 ** 8 + product.id}"
            await ProductDAO.update(
                session=session,
                id=product.id,
                **{'code': new_code}
            )
        if product_data.labour_hours is not None:
            product = await cls.create_labours(
                session=session,
                product=product,
                workshop_id=product_data.workshop_id,
                labour_hours=product_data.labour_hours
            )
        return product

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_product(
            cls,
            session: SessionDep | AsyncSession,
            product_id: int,
            product_data: ProductUpdateRequest
    ) -> Product:
        product_dict = product_data.dict(
            exclude={'labour_hours'}, exclude_unset=True)
        product = await ProductDAO.get(
            session=session,
            id=product_id
        )

        # Если изменился флаг is_billet
        if (product_data.is_billet is not None and
                product_data.is_billet != product.is_billet):

            if product_data.is_billet:
                if not product_data.workshop_storage_id:
                    product_dict["workshop_storage_id"] = product.workshop_id
            else:
                product_dict["workshop_storage_id"] = None

        elif not product.is_billet and product_data.workshop_storage_id:
            del product_dict["workshop_storage_id"]

        if product_dict:
            product = await ProductDAO.update(
                session=session,
                id=product_id,
                **product_dict
            )
        if product_data.labour_hours:
            labour_hours = (await LabourHourDAO.paginate(
                session=session,
                product_id=product_id
            )).values
            await LabourHourDAO.delete_many(
                session=session,
                ids=[labour_hour.id for labour_hour in labour_hours]
            )
            await cls.create_labours(
                session=session,
                product=product,
                workshop_id=product.workshop_id,
                labour_hours=product_data.labour_hours
            )
        return product

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def delete_product(
            cls,
            session: SessionDep | AsyncSession,
            product_id: int
    ) -> None:
        from src.techcards.dao import TechcardProductDAO
        techcard_products = (await TechcardProductDAO.paginate(
            session=session,
            product_id=product_id
        )).values
        if len(techcard_products) > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Существует техкарта, которая содержит продукт "
                       f"{techcard_products[0].product.name}"
            )

        await ProductDAO.delete(session=session, id=product_id)

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_product(
            cls,
            session: SessionDep | AsyncSession,
            product_id: int,
            compound: bool = False
    ) -> Product:
        from src.techcards.dao import TechcardProductDAO

        product = await ProductDAO.get(session=session, id=product_id)
        techcard_products = (await TechcardProductDAO.paginate(
            session=session,
            product_id=product_id
        )).values
        product.child_products = []
        if compound and techcard_products:
            product.child_products = [
                {
                    "product": tp.product,
                    "count": round(tp.count / techcard_products[0].count, 3)
                }
                for tp in techcard_products[0].child_techcard_products
            ]
        product.techcards = set(
            [product.techcard for product in techcard_products]
        )
        return product

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def products_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            include_techcard_products: bool = False,
            alphabet_sort: bool = True,
            **filters: object
    ) -> PagePaginate:
        query = select(cls.model)
        if filters['product_type']:
            workshop_type = cfg.workshop_product_mapping[
                filters['product_type']]
            from src.workshops.dao import WorkshopsDAO
            workshops = (await WorkshopsDAO.paginate(
                session=session,
                workshop_type=workshop_type
            )).values
            workshops_ids = [workshop.id for workshop in workshops]
            query = query.where(
                cls.model.workshop_id.in_(workshops_ids)
            )
        del filters['product_type']

        if filters['workshop_ids']:
            query = query.where(
                cls.model.workshop_id.in_(filters['workshop_ids'])
            )
        del filters['workshop_ids']

        if filters['destination_workshops_ids']:
            parent_techcard_products = (
                select(TechcardProduct.id)
                .join(Product, TechcardProduct.product_id == Product.id)
                .where(Product.workshop_id.in_(
                    filters['destination_workshops_ids']))
            ).scalar_subquery()

            if alphabet_sort:
                query = (
                    query.join(
                        TechcardProduct,
                        TechcardProduct.product_id == Product.id)
                    .where(TechcardProduct.parent_id.in_(
                        parent_techcard_products))
                    .distinct(func.lower(Product.name))
                )
            else:
                # Иначе используем обычный DISTINCT
                query = (
                    query.join(
                        TechcardProduct,
                        TechcardProduct.product_id == Product.id)
                    .where(TechcardProduct.parent_id.in_(
                        parent_techcard_products))
                    .distinct()
                )
        del filters['destination_workshops_ids']

        # Применяем сортировку после всех фильтров
        if alphabet_sort:
            query = query.order_by(func.lower(Product.name))
        else:
            query = query.order_by(desc(func.lower(Product.name)))

        results = await cls.paginate(
            session=session,
            page=page,
            include_nullable=False,
            page_size=page_size,
            base_query=query,
            **filters
        )

        # 2) Дампим в dict, исключая техкард-продукты если нужно
        if not include_techcard_products:
            for item in results.values:
                for techcard_product in item.techcard_products:
                    session.expunge(techcard_product)
                item.techcard_products = []

        return results

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_labours(
            cls,
            session: SessionDep | AsyncSession,
            product: Product,
            workshop_id: int,
            labour_hours: ProductRequest
    ) -> Product:

        from src.workshops.dao import WorkshopsDAO
        if product.workshop.is_splitting:
            sub_workshops = (await WorkshopsDAO.paginate(
                session=session, parent_id=workshop_id)).values
            sub_workshops_ids = [workshop.id for workshop in sub_workshops]
            values_to_create = []
            for labour_hour in labour_hours:
                if labour_hour.workshop_id in sub_workshops_ids:
                    sub_workshops_ids.remove(labour_hour.workshop_id)
                    values_to_create.append({
                        'product_id': product.id,
                        'workshop_id': labour_hour.workshop_id,
                        'labour': labour_hour.labour
                    })
            labours = await LabourHourDAO.create_many(
                session=session,
                values_list=values_to_create
            )
            product.labour_hours = labours
        else:
            for labour_hour in labour_hours:
                if labour_hour.workshop_id == product.workshop_id:
                    labour = await LabourHourDAO.create(
                        session=session,
                        product_id=product.id,
                        workshop_id=labour_hour.workshop_id,
                        labour=labour_hour.labour
                    )
                    product.labour_hours = [labour]
        return product


class LabourHourDAO(BaseDAO[LabourHour]):
    model = LabourHour
    options = [
        selectinload(LabourHour.product),
        selectinload(LabourHour.workshop).selectinload(
            Workshop.parent_workshop)
    ]


class PriceHistoryDAO(BaseDAO[PriceHistory]):
    model = PriceHistory

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_product_price(
            cls,
            session: SessionDep | AsyncSession,
            product_id: int,
            price_datetime: Optional[datetime] = None
    ) -> Optional[float]:
        query = select(cls.model)
        if price_datetime:
            query = query.where(PriceHistory.modifier_date < price_datetime)
        product_prices = (await PriceHistoryDAO.paginate(
            session=session,
            base_query=query,
            product_id=product_id
        )).values
        product_prices.sort(key=lambda x: x.modifier_date)
        if product_prices:
            return product_prices[-1].price_value
        return None
