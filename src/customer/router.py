from uuid import UUID

from fastapi import APIRouter, Depends

from src.authorization import UserDependency
from src.config import cfg
from src.customer.dao import CustomerDAO
from src.customer.schemas import (CustomerRequest, CustomerResponse,
                                  CustomersResponse, UpdateCustomerRequest)
from src.dao.models import Customer
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep

customer_router = APIRouter(prefix='/api/customer', tags=['Customer'])


@customer_router.post('/', response_model=CustomerResponse)
async def create_customer(
    session: SessionDep,
    customer_data: CustomerRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> Customer:
    return await CustomerDAO.create(session=session, **customer_data.dict())


@customer_router.get('/{customer_id}', response_model=CustomerResponse)
async def get_customer(
    session: SessionDep,
    customer_id: UUID,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> Customer:
    return await CustomerDAO.get(session=session, id=customer_id)


@customer_router.get('/', response_model=CustomersResponse)
async def get_customers(
    session: SessionDep,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> PagePaginate:
    return await CustomerDAO.paginate(session=session)


@customer_router.put('/{customer_id}', response_model=CustomerResponse)
async def update_customer(
    session: SessionDep,
    customer_id: UUID,
    customer_data: UpdateCustomerRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> Customer:
    return await CustomerDAO.update(
        session=session,
        id=customer_id,
        **customer_data.dict()
    )


@customer_router.delete('/{customer_id}', response_model=CustomerResponse)
async def delete_customer(
    session: SessionDep,
    customer_id: UUID,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> Customer:
    return await CustomerDAO.delete(session=session, id=customer_id)
