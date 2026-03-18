from uuid import UUID

from fastapi import APIRouter, Depends

from src.authorization import UserDependency
from src.config import cfg
from src.dao.models import DistributionCustomer
from src.dao.schemas import PagePaginate
from src.distribution_customer.dao import DistributionCustomerDAO
from src.distribution_customer.schemas import (
    DistributionCustomerRequest, DistributionCustomerResponse,
    DistributionCustomerUpdateRequest, DistributionsCustomerResponse
)

distribution_customer_router = APIRouter(
    prefix='/api/customer/{customer_id}/distribution',
    tags=['DistributionCustomer']
)


@distribution_customer_router.post(
    '/',
    response_model=DistributionCustomerResponse
)
async def create_distribution_customer(
    customer_id: UUID,
    customer_data: DistributionCustomerRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> DistributionCustomer:
    return await DistributionCustomerDAO.create(
        customer_id=customer_id,
        **customer_data.dict()
    )


@distribution_customer_router.get(
    '/',
    response_model=DistributionsCustomerResponse
)
async def get_distribution_customer(
    customer_id: UUID,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> PagePaginate:
    return await DistributionCustomerDAO.paginate(customer_id=customer_id)


@distribution_customer_router.put(
    '/{distribution_customer_id}',
    response_model=DistributionCustomerResponse
)
async def update_distribution_customer(
    distribution_customer_id: UUID,
    distribution_customer_data: DistributionCustomerUpdateRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> DistributionCustomer:
    return await DistributionCustomerDAO.update(
        id=distribution_customer_id,
        **distribution_customer_data.dict()
    )


@distribution_customer_router.delete(
    '/{distribution_customer_id}',
    response_model=DistributionCustomerResponse
)
async def delete_distribution_customer(
    distribution_customer_id: UUID,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> DistributionCustomer:
    return await DistributionCustomerDAO.delete(id=distribution_customer_id)
