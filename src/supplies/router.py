from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi import HTTPException, status

from src.authorization import UserDependency
from src.config import cfg
from src.dao.models import Supply, User
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.journal.dao import JournalSupplyDAO
from src.products.dao import ProductDAO
from src.supplies.dao import SupplyDAO
from src.supplies.excel_creator import create_excel_supplies
from src.supplies.schemas import (
    SuppliesResponse, SupplyRequest, SupplyResponse,
    SupplyUpdateMaterialRequest, SupplyUpdateRequest,
    SupplyUpdateShipmentByIdRequest,
    SupplyUpdateShipmentRequest
)

from starlette.responses import StreamingResponse

supply_router = APIRouter(prefix='/api/supplies', tags=['Supplies'])


@supply_router.post("/", response_model=SupplyResponse)
async def create_supplies(
    sessions: SessionDep,
    supply_data: SupplyRequest,
    current_user: User = Depends(UserDependency())
) -> Supply:
    product = await ProductDAO.get(session=sessions, id=supply_data.product_id)
    if (supply_data.price and product.workshop.workshop_type !=
            cfg.WorkshopType.ACCEPTANCEWORKSHOP):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Цену можно указывать только на продукты из складов приемки"
        )
    supply = await SupplyDAO.create_supply(
        session=sessions,
        supply_data=supply_data,
        current_user=current_user
    )
    return await SupplyDAO.get_full_supply(
        session=sessions,
        supply_id=supply.id,
        supply=supply
    )


@supply_router.put("/material", response_model=SupplyResponse)
async def update_supplies_material(
    sessions: SessionDep,
    supply_data: SupplyUpdateMaterialRequest,
    current_user: User = Depends(
        UserDependency([
            cfg.UserRoles.ADMIN,
            cfg.UserRoles.WORKSHOPMANAGER,
            cfg.UserRoles.PRODUCTIONMANAGER
        ])
    ),
) -> Supply:
    return await SupplyDAO.update_supplies_material(
        session=sessions,
        supply_data=supply_data,
        current_user=current_user
    )


@supply_router.put("/shipment", response_model=SupplyResponse)
async def update_supplies_shipment(
    session: SessionDep,
    supply_data: SupplyUpdateShipmentRequest,
    _=Depends(UserDependency()) # noqa
) -> Supply:
    supply = (await SupplyDAO.paginate(
        session=session,
        product_id=supply_data.product_id,
        workshop_id=supply_data.workshop_id
    )).values
    if not supply:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Готовая продукция не существует'
        )
    if supply[0].count_stock - supply_data.count < 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Недостаточно готовой продукции'
        )
    await SupplyDAO.update(
        session=session,
        id=supply[0].id,
        count_stock=supply[0].count_stock - supply_data.count
    )
    return await SupplyDAO.get_full_supply(
        session=session,
        supply_id=supply[0].id
    )


@supply_router.put("/shipment/{supply_id}", response_model=SupplyResponse)
async def update_supplies_shipment_by_id(
    session: SessionDep,
    supply_id: int,
    supply_data: SupplyUpdateShipmentByIdRequest,
    _=Depends(UserDependency()) # noqa
) -> Supply:
    supply = await SupplyDAO.get(session=session, id=supply_id)
    if not supply:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Готовая продукция не существует'
        )
    if supply.count_stock - supply_data.count < 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Недостаточно готовой продукции'
        )
    await SupplyDAO.update(
        session=session,
        id=supply_id,
        count_stock=supply.count_stock - supply_data.count
    )
    return await SupplyDAO.get_full_supply(
        session=session,
        supply_id=supply_id
    )


@supply_router.put("/{supply_id}", response_model=SupplyResponse)
async def update_supplies(
    session: SessionDep,
    supply_id: int,
    supply_data: SupplyUpdateRequest,
    current_user: User = Depends(
        UserDependency([
            cfg.UserRoles.ADMIN,
            cfg.UserRoles.WORKSHOPMANAGER,
            cfg.UserRoles.PRODUCTIONMANAGER
        ])
    )
) -> Supply:
    supply = await SupplyDAO.get(session=session, id=supply_id)
    if (supply_data.price and supply.product.workshop.workshop_type !=
            cfg.WorkshopType.ACCEPTANCEWORKSHOP):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Цену можно указывать только на продукты из складов приемки"
        )
    if supply_data.add_count_stock and supply_data.subtract_count_stock:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Запрещено одновременно списывать и принимать"
        )
    if supply_data.price and supply_data.subtract_count_stock:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Цену можно указывать только при принятии запасов"
        )
    if supply_data.count is not None:
        new_count_stock = supply_data.count
    else:
        new_count_stock = (supply.count_stock + supply_data.add_count_stock -
                           supply_data.subtract_count_stock)

    if ((supply.count_stock == 0 and new_count_stock != 0) or
            abs((supply.count_stock - new_count_stock) / supply.count_stock * 100) >= 30):  # noqa
        await JournalSupplyDAO.create(
            session=session,
            supply_id=supply.id,
            workshop_manager_id=current_user.id,
            count_before=supply.count_stock,
            count_after=new_count_stock
        )
    await SupplyDAO.update_supplies(
        session=session,
        supply=supply,
        new_count_stock=max(new_count_stock, 0),
        current_user=current_user,
        new_price=supply_data.price
    )

    supply = await SupplyDAO.get(session=session, id=supply_id)

    return await SupplyDAO.get_full_supply(
        session=session,
        supply_id=supply.id,
        supply=supply
    )


@supply_router.get("/", response_model=SuppliesResponse)
async def get_supplies(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    workshop_id: Optional[int] = Query(
        None, description="Фильтр по цеху"
    ),
    query: Optional[str] = Query(None, description="Поиск"),
    alphabet_sort: Optional[bool] = Query(
        True, description="""
            Если True, то сортировка в алфавитном порядке,
            если False, то сортировка в обратном алфавитном порядке
        """
    ),
    shipment_date: Optional[datetime] = Query(
        None, description="Дата отгрузки"
    ),
    _=Depends(UserDependency()) # noqa
) -> PagePaginate:
    return await SupplyDAO.supplies_paginate(
        session=session,
        page=page,
        page_size=page_size,
        include_nullable=False,
        search_query=query,
        workshop_id=workshop_id,
        shipment_date=shipment_date,
        alphabet_sort=alphabet_sort,
        full_supplies=True
    )


@supply_router.get("/excel", response_model=None)
async def get_supplies_to_excel(
    session: SessionDep,
    workshop_id: Optional[int] = Query(
        None, description="Фильтр по цеху"
    ),
    query: Optional[str] = Query(None, description="Поиск"),
    alphabet_sort: Optional[bool] = Query(
        True, description="""
            Если True, то сортировка в алфавитном порядке,
            если False, то сортировка в обратном алфавитном порядке
        """
    ),
    _=Depends(UserDependency()) # noqa
) -> StreamingResponse:
    supplies = await SupplyDAO.supplies_paginate(
        session=session,
        include_nullable=False,
        search_query=query,
        workshop_id=workshop_id,
        alphabet_sort=alphabet_sort,
        full_supplies=True
    )

    output = create_excel_supplies(supplies)

    # Генерируем имя файла с текущей датой и временем
    filename = f"supplies_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    # Возвращаем Excel файл как ответ
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument."
                   "spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


@supply_router.delete("/{supply_id}", response_model=SupplyResponse)
async def delete_supply(
    session: SessionDep,
    supply_id: int,
    _: User = Depends(
        UserDependency([
            cfg.UserRoles.ADMIN,
            cfg.UserRoles.WORKSHOPMANAGER,
            cfg.UserRoles.PRODUCTIONMANAGER
        ])
    )
) -> Supply:
    """Удаляет запас с заданным идентификатором.

    Если запас найден, происходит его удаление, иначе ошибка.
    """
    supply = await SupplyDAO.get_full_supply(
        session=session,
        supply_id=supply_id
    )
    await SupplyDAO.delete(session=session, id=supply_id, returning=False)
    return supply
