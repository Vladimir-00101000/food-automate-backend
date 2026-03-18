from typing import Any, Optional

from fastapi import HTTPException, status

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.config import Config as cfg
from src.dao.base import BaseDAO
from src.dao.models import Workshop, WorkshopMapping
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.products.dao import ProductDAO
from src.supplies.dao import SupplyDAO
from src.techcards.dao import TechcardProductDAO
from src.workshops.schemas import WorkshopUpdate


class WorkshopsDAO(BaseDAO[Workshop]):
    model = Workshop
    options = [
        selectinload(Workshop.workshopmappings).selectinload(
            WorkshopMapping.user
        ),
        selectinload(Workshop.parent_workshop),
        selectinload(Workshop.products),
        selectinload(Workshop.child_workshops)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def get_split_structure(
            cls,
            session: SessionDep | AsyncSession,
    ) -> dict:
        split_workshops = (await WorkshopsDAO.paginate(
            session=session,
            is_splitting=True,
            workshop_type=cfg.WorkshopType.INTERMEDIATEWORKSHOP
        )).values
        split_workshops_structure = {
            split_workshop.id: {
                split_workshop_child.id: split_workshop_child
                for split_workshop_child in split_workshop.child_workshops
            }
            for split_workshop in split_workshops
        }
        return split_workshops_structure

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def delete_workshop(
            cls,
            session: SessionDep | AsyncSession,
            workshop_id: int
    ) -> Workshop:
        supplies = (await SupplyDAO.paginate(
            session=session,
            workshop_id=workshop_id
        )).values
        if supplies:
            for supply in supplies:
                if supply.count_stock > 0:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="В данном цеху есть запасы\n"
                               "Удаление цеха невозможно"
                    )
        check_result = await cls._check_techcard_statuses(
            session=session, workshop_id=workshop_id)
        if check_result:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{check_result}\nУдаление цеха невохможно"
            )
        return await cls.delete(session=session, id=workshop_id)

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_workshop(
            cls,
            session: SessionDep | AsyncSession,
            workshop_id: int,
            workshop_data: WorkshopUpdate
    ) -> Workshop:
        if workshop_data.workshop_type:
            check_result = await cls._check_techcard_statuses(
                session=session, workshop_id=workshop_id)
            if check_result:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"{check_result}\nИзменение типа цеха невохможно"
                )
        return await WorkshopsDAO.update(
            session=session,
            id=workshop_id,
            **workshop_data.dict(exclude_unset=True)
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def _check_techcard_statuses(
            cls,
            session: SessionDep | AsyncSession,
            workshop_id: int
    ) -> str:
        products = (await ProductDAO.paginate(
            session=session, workshop_id=workshop_id
        )).values
        for product in products:
            techcard_products = (await TechcardProductDAO.paginate(
                session=session, product_id=product.id
            )).values
            for techcard_product in techcard_products:
                if techcard_product.techcard.status in [
                    cfg.TechcardStatuses.DONE, cfg.TechcardStatuses.WORK
                ]:
                    return ('В данном цеху есть продукты участвующие в '
                            'техкарте со статусом "в разработке" или '
                            '"в производстве"')
        return ''

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def workshop_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            search_fields: Optional[list] = None,
            alphabet_sort: bool = True,
            **filters: Any
    ) -> PagePaginate:

        query = select(cls.model)

        if alphabet_sort:
            query = query.order_by(func.lower(cls.model.name))
        else:
            query = query.order_by(desc(func.lower(cls.model.name)))

        return await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            search_fields=search_fields,
            base_query=query,
            **filters
        )


class WorkshopMappingDAO(BaseDAO[WorkshopMapping]):
    model = WorkshopMapping
    options = [
        selectinload(WorkshopMapping.workshop),
        selectinload(WorkshopMapping.user)
    ]
