from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.config import cfg
from src.dao.base import BaseDAO
from src.dao.models import (Inventory, InventoryHistory, InventoryStatus,
                            Workshop)
from src.dao.session_manager import SessionDep, SessionManager
from src.inventory.schemas import InventoryRequest, InventoryUpdateRequest
from src.supplies.dao import SupplyDAO
from src.workshops.dao import WorkshopsDAO


class InventoryDAO(BaseDAO[Inventory]):
    model = Inventory
    options = [
        selectinload(Inventory.inventory_statuses).selectinload(
            InventoryStatus.workshop).selectinload(Workshop.parent_workshop)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_inventory(
            cls,
            session: SessionDep | AsyncSession,
            inventory_data: InventoryRequest
    ) -> Inventory:
        inventory = await cls.create(
            session=session,
            **inventory_data.dict()
        )
        workshops = (await WorkshopsDAO.paginate(session=session)).values
        create_values = [
            {
                'inventory_id': inventory.id,
                'workshop_id': workshop.id,
                'status': cfg.InventoryStatuses.PLANNED
            }
            for workshop in workshops
        ]
        inventory_statuses = await InventoryStatusDAO.create_many(
            session=session,
            values_list=create_values
        )
        inventory.inventory_statuses = inventory_statuses
        return inventory

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_inventory(
            cls,
            session: SessionDep | AsyncSession,
            inventory_id: str,
            inventory_data: InventoryUpdateRequest
    ) -> Inventory:
        await InventoryDAO.get(session=session, id=inventory_id)
        product_map = {}
        for product in inventory_data.products:
            product_map[product.product_id] = product_map.get(
                product.product_id, 0) + product.count

        supplies = (await SupplyDAO.paginate(
            session=session,
            workshop_id=inventory_data.workshop_id
        )).values
        supplies_map = {supply.product_id: supply for supply in supplies}

        values_to_create = []
        values_to_update = []
        for product_id, count in product_map.items():
            if product_id in supplies_map:
                supply = supplies_map[product_id]
                value = {'id': supply.id, 'count_stock': count}
                values_to_update.append(value)
                del supplies_map[product_id]
            else:
                value = {
                    'product_id': product_id,
                    'workshop_id': inventory_data.workshop_id,
                    'count_stock': count
                }
                values_to_create.append(value)

        if values_to_create:
            await SupplyDAO.create_many(
                session=session,
                values_list=values_to_create
            )
        if values_to_update:
            await SupplyDAO.update_many(
                session=session,
                values_list=values_to_update
            )

        inventory_status = (await InventoryStatusDAO.paginate(
            session=session,
            inventory_id=inventory_id,
            workshop_id=inventory_data.workshop_id
        )).values[0]
        if inventory_status.status != cfg.InventoryStatuses.CONDUCTED:
            await InventoryStatusDAO.update(
                session=session,
                id=inventory_status.id,
                status=cfg.InventoryStatuses.CONDUCTED
            )
            if supplies_map:
                await SupplyDAO.delete_many(
                    session=session,
                    ids=[supply.id for supply in supplies_map.values()]
                )

        await InventoryHistoryDAO.create_many(
            session=session,
            values_list=[
                {
                    'inventory_id': inventory_id,
                    'workshop_id': inventory_data.workshop_id,
                    'product_id': product.product_id,
                    'count': product.count
                }
                for product in inventory_data.products
            ]
        )
        return await InventoryDAO.get(session=session, id=inventory_id)


class InventoryStatusDAO(BaseDAO[InventoryStatus]):
    model = InventoryStatus
    options = [
        selectinload(InventoryStatus.inventory),
        selectinload(InventoryStatus.workshop).selectinload(
            Workshop.parent_workshop)
    ]


class InventoryHistoryDAO(BaseDAO[InventoryHistory]):
    model = InventoryHistory
    options = [
        selectinload(InventoryHistory.product),
        selectinload(InventoryHistory.inventory),
        selectinload(InventoryHistory.workshop)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_history(
            cls,
            session: SessionDep | AsyncSession,
            inventory_id: UUID,
            workshop_id: int
    ) -> list[dict]:
        inventory_history = (await InventoryHistoryDAO.paginate(
            session=session,
            innevtory_id=inventory_id,
            workshop_id=workshop_id,
            include_nullable=False
        )).values
        history_map = {}
        for history in inventory_history:
            key = (
                history.inventory_id,
                history.workshop.name,
                history.product.name
            )
            if key not in history_map:
                history_map[key] = []
            history_map[key].append(history)
        return [
            {
                'inventory_id': k[0],
                'workshop': v[0].workshop,
                'product': v[0].product,
                'count': sum([history.count for history in v])
            }
            for k, v in history_map.items()
        ]
