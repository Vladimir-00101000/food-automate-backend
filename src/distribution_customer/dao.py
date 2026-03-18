from sqlalchemy.orm import selectinload

from src.dao.base import BaseDAO
from src.dao.models import DistributionCustomer


class DistributionCustomerDAO(BaseDAO[DistributionCustomer]):
    model = DistributionCustomer
    options = [
        selectinload(DistributionCustomer.customer)
    ]
