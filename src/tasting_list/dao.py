from datetime import datetime, time
from typing import Optional

from sqlalchemy import and_, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.dao.base import BaseDAO
from src.dao.models import TastingList, Techcard, User
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.tasting_list.schemas import (
    TastingListRequest,
    TastingListUpdateRequest
)


class TastingListDAO(BaseDAO[TastingList]):
    model = TastingList
    options = [
        selectinload(TastingList.user),
        selectinload(TastingList.techcard),
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_tasting_list(
            cls,
            session: SessionDep | AsyncSession,
            tasting_list_data: TastingListRequest,
            current_user: User
    ) -> TastingList:
        data = tasting_list_data.model_dump(exclude_unset=True)
        data["user_creator_id"] = current_user.id
        data["created_date"] = datetime.now()
        return await cls.create(
            session=session,
            **data
        )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_tasting_list(
            cls,
            session: SessionDep | AsyncSession,
            tasting_list_data: TastingListUpdateRequest,
            tasting_list_id: str,
            current_user: User,
    ) -> TastingList:
        return await cls.update(
            session=session,
            id=tasting_list_id,
            **tasting_list_data.model_dump()
        )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def delete_tasting_list(
            cls,
            session: SessionDep | AsyncSession,
            tasting_list_id: str,
    ) -> TastingList:
        return await cls.delete(
            session=session,
            id=tasting_list_id
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def tasting_list_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            alphabet_sort: bool = True,
            created_date: Optional[datetime] = None,
            **filters: object
    ) -> PagePaginate:
        # Удаляем None значения из фильтров
        filters = {k: v for k, v in filters.items() if v is not None}

        query = select(cls.model)

        query = query.join(
            Techcard,
            cls.model.techcard_id == Techcard.id
        )
        if created_date:
            datetime_from = datetime.combine(created_date, time.min)
            datetime_to = datetime.combine(created_date, time.max)

            query = query.where(
                and_(
                    cls.model.created_date >= datetime_from,
                    cls.model.created_date <= datetime_to
                )
            )
        if search_query:
            query_text = f"%{search_query.strip().lower()}%"
            query = query.where(func.lower(Techcard.name).like(query_text))
        if alphabet_sort:
            query = query.order_by(func.lower(Techcard.name))
        else:
            query = query.order_by(desc(func.lower(Techcard.name)))

        return await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            base_query=query,
            **filters
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_by_id(
        cls,
        session: SessionDep | AsyncSession,
        tasting_list_id: str
    ) -> TastingList:
        return await cls.get(
            session=session,
            id=tasting_list_id
        )
