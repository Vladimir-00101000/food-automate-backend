from fastapi import APIRouter

from src.constants.dao import ConstantDAO
from src.constants.schemas import ConstantsResponse, DBConstantsResponse
from src.constants.utils import extract_constants
from src.dao.schemas import PagePaginate


constants_router = APIRouter(prefix='/api/constants', tags=['Constants'])


@constants_router.get("/", response_model=ConstantsResponse)
async def get_constants() -> ConstantsResponse:
    return ConstantsResponse(constants=extract_constants())


@constants_router.get("/db-constants", response_model=DBConstantsResponse)
async def get_db_constants() -> PagePaginate:
    return await ConstantDAO.get_all_constants()


@constants_router.get(
    "/db-constants/type/{constant_type}",
    response_model=DBConstantsResponse
)
async def get_db_constants_by_type(constant_type: str) -> PagePaginate:
    return await ConstantDAO.get_by_type(constant_type=constant_type)


@constants_router.get(
    "/db-constants/parent/{parent_id}",
    response_model=DBConstantsResponse
)
async def get_db_constants_by_parent_id(parent_id: int) -> PagePaginate:
    return await ConstantDAO.get_by_parent_id(parent_id=parent_id)
