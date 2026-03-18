from sqlalchemy.orm import selectinload

from src.dao.base import BaseDAO
from src.dao.models import Customer


class CustomerDAO(BaseDAO[Customer]):
    model = Customer
    options = [
        selectinload(Customer.distributions_customer)
    ]
