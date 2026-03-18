from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.authorization import UserDependency
from src.config import cfg
from src.dao.models import Inventory
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.inventory.dao import InventoryDAO
from src.inventory.dao import InventoryHistoryDAO
from src.inventory.excel_creator import create_excel_inventories
from src.inventory.schemas import (InventoriesResponse,
                                   InventoryHistoryResponse, InventoryRequest,
                                   InventoryResponse, InventoryUpdateRequest)

from starlette.responses import StreamingResponse

inventory_router = APIRouter(prefix='/api/inventory', tags=['Inventory'])


@inventory_router.post("/", response_model=InventoryResponse)
async def create_inventory(
    sessions: SessionDep,
    inventory_data: InventoryRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> Inventory:
    return await InventoryDAO.create_inventory(
        session=sessions,
        inventory_data=inventory_data
    )


@inventory_router.post("/{inventory_id}", response_model=InventoryResponse)
async def take_inventory(
    sessions: SessionDep,
    inventory_id: str,
    inventory_data: InventoryUpdateRequest,
    _=Depends(UserDependency(  # noqa
        [cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER])
    )
) -> Inventory:
    return await InventoryDAO.update_inventory(
        session=sessions,
        inventory_id=inventory_id,
        inventory_data=inventory_data
    )


@inventory_router.get("/", response_model=InventoriesResponse)
async def get_inventories(
    sessions: SessionDep,
    date: Optional[datetime] = Query(None, description="Дата инвентаризации"),
    _=Depends(UserDependency(  # noqa
        [cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER])
    )
) -> PagePaginate:
    return await InventoryDAO.paginate(
        session=sessions,
        date=date,
        include_nullable=False
    )


@inventory_router.get("/{inventory_id}", response_model=InventoryResponse)
async def get_inventory(
    sessions: SessionDep,
    inventory_id: str,
    _=Depends(UserDependency(  # noqa
        [cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER])
    )
) -> Inventory:
    return await InventoryDAO.get(session=sessions, id=inventory_id)


@inventory_router.put("/{inventory_id}", response_model=InventoryResponse)
async def update_inventory(
    sessions: SessionDep,
    inventory_id: str,
    inventory_data: InventoryRequest,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> Inventory:
    return await InventoryDAO.update(
        session=sessions,
        id=inventory_id,
        **inventory_data.dict()
    )


@inventory_router.delete("/{inventory_id}", response_model=InventoryResponse)
async def delete_inventory(
    session: SessionDep,
    inventory_id: str,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> Inventory:
    return await InventoryDAO.delete(session=session, id=inventory_id)


@inventory_router.get("/{inventory_id}/report", response_model=None)
async def get_inventory_report(
    session: SessionDep,
    inventory_id: UUID,
    _=Depends(UserDependency(  # noqa
        [cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER])
    )
) -> StreamingResponse:
    inventory = await InventoryDAO.get(session=session, id=inventory_id)
    inventory_data = await InventoryHistoryDAO.get_history(
        session=session,
        inventory_id=inventory_id
    )
    output = create_excel_inventories(inventory_data, inventory)
    filename = f"inventory_{inventory_id}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument."
                   "spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


@inventory_router.get(
    "/{inventory_id}/history",
    response_model=InventoryHistoryResponse
)
async def get_inventory_history(
    session: SessionDep,
    inventory_id: UUID,
    workshop_id: Optional[int] = Query(None, description="ID цеха"),
    _=Depends(UserDependency(  # noqa
        [cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER])
    )
) -> dict:
    inventory_history = await InventoryHistoryDAO.get_history(
        session=session,
        inventory_id=inventory_id,
        workshop_id=workshop_id
    )
    return {'values': inventory_history}
