from sqlalchemy.ext.asyncio import AsyncSession

from src.constants.schemas import ConstantRequest
from src.dao.base import BaseDAO
from src.dao.models import Constant
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager


class ConstantDAO(BaseDAO[Constant]):
    model = Constant

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_all_constants(
        cls,
        session: SessionDep | AsyncSession,
    ) -> PagePaginate:
        return await cls.paginate(session=session)

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_by_type(
        cls,
        session: SessionDep | AsyncSession,
        constant_type: str
    ) -> PagePaginate:
        return await cls.paginate(
            session=session,
            type=constant_type
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_by_parent_id(
        cls,
        session: SessionDep | AsyncSession,
        parent_id: int
    ) -> PagePaginate:
        return await cls.paginate(
            session=session,
            parent_id=parent_id
        )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_constant(
            cls,
            session: SessionDep | AsyncSession,
            constant_data: ConstantRequest,
    ) -> Constant:
        data = constant_data.model_dump()
        return await cls.create(
            session=session,
            **data
        )
