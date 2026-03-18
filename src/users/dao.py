from typing import Any, Optional

from fastapi import HTTPException, status

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.config import cfg
from src.dao.base import BaseDAO
from src.dao.models import User, Workshop, WorkshopMapping
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.users.schemas import UserRegister, UserUpdate
from src.workshops.dao import WorkshopMappingDAO


class UsersDAO(BaseDAO[User]):
    model = User
    options = [
        selectinload(User.workshopmappings).selectinload(
            WorkshopMapping.workshop).selectinload(Workshop.parent_workshop)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_user(
        cls,
        session: SessionDep | AsyncSession,
        user_data: UserRegister,
        user_dict: dict
    ) -> User:
        user = await cls.create(session=session, **user_dict)

        if user_data.role == 'workshopmanager' and user_data.workshop_ids:
            workshop_mapping = await WorkshopMappingDAO.create_many(
                session=session,
                values_list=[
                    {"user_id": user.id, "workshop_id": w_id}
                    for w_id in user_data.workshop_ids
                ]
            )
            user.workshops = workshop_mapping

        return user

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_user(
        cls,
        session: SessionDep | AsyncSession,
        user_id: int,
        user_data: UserUpdate,
        user_dict: dict
    ) -> User:
        if (user_data.role != cfg.UserRoles.WORKSHOPMANAGER or
                user_data.workshop_ids):
            workshop_mappings = (await WorkshopMappingDAO.paginate(
                session=session,
                user_id=user_id
            )).values
            await WorkshopMappingDAO.delete_many(
                session=session,
                ids=[workshop_map.id for workshop_map in workshop_mappings]
            )
            if user_data.workshop_ids:
                await WorkshopMappingDAO.create_many(
                    session=session,
                    values_list=[
                        {"user_id": user_id, "workshop_id": w_id}
                        for w_id in user_data.workshop_ids
                    ]
                )

        return await UsersDAO.update(
            session=session,
            id=user_id,
            **user_dict
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def user_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            search_fields: Optional[list] = None,
            alphabet_sort: bool = True,
            **filters: Any
    ) -> PagePaginate:
        # Удаляем None значения из фильтров
        filters = {k: v for k, v in filters.items() if v is not None}

        query = select(cls.model)

        if alphabet_sort:
            query = query.order_by(func.lower(cls.model.fio))
        else:
            query = query.order_by(desc(func.lower(cls.model.fio)))

        # Проверяем есть ли workshop_id в уже отфильтрованных фильтрах
        if 'workshop_id' in filters:
            query = (
                query
                .join(WorkshopMapping)
                .where(WorkshopMapping.workshop_id == filters['workshop_id'])
            )
            # Удаляем workshop_id из фильтров, так как он уже обработан
            del filters['workshop_id']

        # Если search_query пустой, устанавливаем None
        search_query = search_query if search_query else None

        return await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            search_fields=search_fields,
            base_query=query,
            **filters
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_user_by_email(
            cls,
            session: SessionDep | AsyncSession,
            email: str
    ) -> User:
        user = (
            await UsersDAO.paginate(session=session, email=email)
        ).values
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='Пользователь не существует'
            )
        return user[0]
