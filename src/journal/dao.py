from sqlalchemy.orm import selectinload

from src.dao.base import BaseDAO
from src.dao.models import (JournalSupply, Product, Supply, User, Workshop,
                            WorkshopMapping)


class JournalSupplyDAO(BaseDAO[JournalSupply]):
    model = JournalSupply
    options = [
        selectinload(JournalSupply.supply).selectinload(
            Supply.product).selectinload(Product.workshop).selectinload(
            Workshop.parent_workshop),
        selectinload(JournalSupply.supply).selectinload(
            Supply.product).selectinload(Product.importance_line).selectinload(
            Workshop.parent_workshop),
        selectinload(JournalSupply.supply).selectinload(
            Supply.product).selectinload(Product.labour_hours),
        selectinload(JournalSupply.supply).selectinload(
            Supply.workshop).selectinload(Workshop.parent_workshop),
        selectinload(JournalSupply.workshop_manager).selectinload(
            User.workshopmappings
        ).selectinload(WorkshopMapping.workshop).selectinload(
            Workshop.parent_workshop),
        selectinload(JournalSupply.supply).selectinload(
            Supply.product).selectinload(
            Product.workshop_storage).selectinload(Workshop.parent_workshop),
    ]
