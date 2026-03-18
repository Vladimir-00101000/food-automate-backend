from datetime import datetime, time

from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.dao.base import BaseDAO
from src.dao.models import (IncomingControl, PalletCheck, PalletCheckType,
                            Product, User, Workshop)
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.incoming_control.schemas import IncomingControlRequest, \
    IncomingControlUpdateRequest


class IncomingControlDAO(BaseDAO[IncomingControl]):
    model = IncomingControl
    options = [
        selectinload(IncomingControl.user),
        selectinload(IncomingControl.product).selectinload(
            Product.workshop).selectinload(Workshop.parent_workshop),
        selectinload(IncomingControl.product).selectinload(
            Product.workshop_storage).selectinload(Workshop.parent_workshop),
        selectinload(IncomingControl.product).selectinload(
            Product.importance_line).selectinload(Workshop.parent_workshop),
        selectinload(IncomingControl.product).selectinload(
            Product.labour_hours),
        selectinload(IncomingControl.pallet_checks).selectinload(
            PalletCheck.check_type)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_incoming_control(
            cls,
            session: SessionDep | AsyncSession,
            incoming_control_data: IncomingControlRequest,
            creator: User
    ) -> IncomingControl:
        incoming_control = await cls.create(
            session=session,
            user_creator_id=creator.id,
            product_id=incoming_control_data.product_id,
            arrival_date=incoming_control_data.arrival_date,
            pallet_number=incoming_control_data.pallet_number,
            vet_san_cert_number=incoming_control_data.vet_san_cert_number,
            count=incoming_control_data.count,
            temperature=incoming_control_data.temperature
        )
        pallets_to_create = []
        for pallet_check in incoming_control_data.pallet_checks:
            pallet = {
                'type_id': pallet_check.type_id,
                'incoming_control_id': incoming_control.id,
                'status': pallet_check.status,
                'mismatch_info': pallet_check.mismatch_info
            }
            pallets_to_create.append(pallet)
        pallet_checks = await PalletCheckDAO.create_many(
            session=session,
            values_list=pallets_to_create
        )
        incoming_control.pallet_checks = pallet_checks
        return incoming_control

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_incoming_control(
            cls,
            session: SessionDep | AsyncSession,
            incoming_control_id: int,
            incoming_control_data: IncomingControlUpdateRequest
    ) -> IncomingControl:
        if incoming_control_data.pallet_checks is not None:
            values_to_update = []
            for pallet_check in incoming_control_data.pallet_checks:
                value = {
                    'id': pallet_check.id,
                    'status': pallet_check.status,
                    'mismatch_info': pallet_check.mismatch_info
                }
                values_to_update.append(value)
            await PalletCheckDAO.update_many(
                session=session,
                values_list=values_to_update
            )
            delattr(incoming_control_data, 'pallet_checks')

        incoming_control = await IncomingControlDAO.update(
            session=session,
            id=incoming_control_id,
            **incoming_control_data.dict(exclude_unset=True)
        )
        return incoming_control

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def incoming_control_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            query: str = None,
            created_date: datetime = None,
            **filters: dict
    ) -> PagePaginate:
        base_query = select(IncomingControl)
        if created_date:
            datetime_from = datetime.combine(created_date, time.min)
            datetime_to = datetime.combine(created_date, time.max)

            base_query = base_query.where(
                and_(
                    IncomingControl.created_date >= datetime_from,
                    IncomingControl.created_date <= datetime_to
                )
            )
        if query:
            base_query = base_query.join(
                Product, IncomingControl.product_id == Product.id)
            query_text = f"%{query.strip().lower()}%"
            base_query = base_query.where(
                func.lower(Product.name).like(query_text))

        incoming_controls = await cls.paginate(
            session=session,
            page=page,
            page_size=page_size,
            base_query=base_query,
            include_nullable=False,
            **filters
        )
        return incoming_controls

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def delete_by_created_date(
            cls,
            session: SessionDep | AsyncSession
    ) -> None:
        today = datetime.now().replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        query = delete(IncomingControl).where(
            IncomingControl.created_date < today)
        await session.execute(query)


class PalletCheckDAO(BaseDAO[PalletCheck]):
    model = PalletCheck
    options = [
        selectinload(PalletCheck.check_type),
        selectinload(PalletCheck.incoming_control)
    ]


class PalletCheckTypeDAO(BaseDAO[PalletCheckType]):
    model = PalletCheckType
