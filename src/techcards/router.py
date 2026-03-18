import urllib
from datetime import datetime
from typing import Optional

from fastapi import (
    APIRouter, Depends, HTTPException, Query, status,
)

from src.authorization import UserDependency
from src.config import Config as cfg
from src.dao.models import Techcard, TechcardProduct, User
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.descriptions.techcards.description import (
    description_for_create_techcard,
    description_for_create_techcard_product,
    description_for_delete_techcard,
    description_for_delete_techcard_product,
    description_for_get_techcard,
    description_for_get_techcard_product,
    description_for_get_techcard_product_tree,
    description_for_get_techcard_tree,
    description_for_get_techcards,
    description_for_get_techcards_report,
    description_for_update_techcard,
    description_for_update_techcard_product,
)
from src.descriptions.techcards.description import (
    summary_for_create_techcard,
    summary_for_create_techcard_product,
    summary_for_delete_techcard,
    summary_for_delete_techcard_product,
    summary_for_get_techcard,
    summary_for_get_techcard_product,
    summary_for_get_techcard_product_tree,
    summary_for_get_techcard_tree,
    summary_for_get_techcards,
    summary_for_get_techcards_report,
    summary_for_update_techcard,
    summary_for_update_techcard_product,
)
from src.techcards.dao import TechcardDAO, TechcardProductDAO
from src.techcards.excel_report import build_techcard_excel, xlsx_to_pdf
from src.techcards.schemas import (
    TechcardProductRequest,
    TechcardProductResponse,
    TechcardProductTreeResponse,
    TechcardProductUpdateRequest,
    TechcardProductUpdateResponse,
    TechcardProductsResponse,
    TechcardRequest,
    TechcardResponse,
    TechcardTechcardProductResponse,
    TechcardUpdateRequest,
    TechcardsReport,
    TechcardsResponse,
)

from starlette.responses import StreamingResponse


# ----------TECHCARDS----------
techcard_router = APIRouter(prefix='/api/techcards', tags=['TechCards'])


@techcard_router.post(
    "/",
    response_model=TechcardResponse,
    summary=summary_for_create_techcard,
    description=description_for_create_techcard
)
async def create_techcard(
        session: SessionDep,
        techcard_data: TechcardRequest,
        current_user: dict = Depends(
            UserDependency([
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> Techcard:
    return await TechcardDAO.create_techcard(
        session=session,
        techcard_data=techcard_data,
        user_creator_id=getattr(current_user, 'id'),
        user_modifier_id=getattr(current_user, 'id'),
        status=cfg.TechcardStatuses.WORK
    )


@techcard_router.put(
    "/{techcard_id}",
    response_model=TechcardTechcardProductResponse,
    summary=summary_for_update_techcard,
    description=description_for_update_techcard

)
async def update_techcard(
        session: SessionDep,
        techcard_id: int,
        techcard_data: TechcardUpdateRequest,
        current_user: User = Depends(
            UserDependency([
                cfg.UserRoles.ADMIN,
                cfg.UserRoles.PRODUCTIONMANAGER
            ])
        )
) -> Techcard:
    await TechcardDAO.get(id=techcard_id, session=session)
    # Проверяем изменение статуса на done
    if techcard_data.status == cfg.TechcardStatuses.DONE:
        # если не нашлось, то ошибка
        main_techcard_product = (await TechcardProductDAO.paginate(
            techcard_id=techcard_id,
            parent_id=None,
            session=session
        )).values
        if not main_techcard_product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='Главный продукт по техкарте отсутствует'
            )
        if (main_techcard_product[0].product.workshop.workshop_type !=
                cfg.WorkshopType.DELIVERYWORKSHOP):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Невозможно перевести техкарту в статус "
                       "'В производстве': Цех главного продукта должен быть "
                       "складом готовой продукции"
            )

        await TechcardProductDAO.check_feedstock_workshop(
            techcard_product=main_techcard_product[0],
            session=session
        )

    techcard = await TechcardDAO.update(
        session=session,
        id=techcard_id,
        modified_date=datetime.now().replace(microsecond=0),
        user_modifier_id=getattr(current_user, 'id'),
        **techcard_data.dict(exclude_unset=True)
    )
    techcard_products = (await TechcardProductDAO.paginate(
        session=session,
        techcard_id=techcard.id,
        parent_id=None
    )).values
    if techcard_products:
        techcard_product = await (
            TechcardProductDAO.get_full_techcard_product(
                techcard_product=techcard_products[0],
                session=session
            )
        )
        techcard.techcard_product = techcard_product
    return techcard


@techcard_router.get(
    "/",
    response_model=TechcardsResponse,
    summary=summary_for_get_techcards,
    description=description_for_get_techcards
)
async def get_techcards(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    query: Optional[str] = Query(None, description="Поиск по названию"),
    status: Optional[str] = Query(
        None, description="Фильтр по статусу"
    ),
    alphabet_sort: Optional[bool] = Query(
        True, description="""
            Если True, то сортировка в алфавитном порядке,
            если False, то сортировка в обратном алфавитном порядке
        """
    ),
    _=Depends(UserDependency([ # noqa
        cfg.UserRoles.ADMIN, # noqa
        cfg.UserRoles.PRODUCTIONMANAGER, # noqa
        cfg.UserRoles.QUALITYCONTROLMANAGER # noqa
    ])) # noqa
) -> PagePaginate:
    result = await TechcardDAO.techcard_paginate(
        page=page,
        page_size=page_size,
        include_nullable=False,
        search_query=query,
        search_fields=['name'],
        status=status,
        alphabet_sort=alphabet_sort,
        session=session
    )
    return result


@techcard_router.get(
    "/{plan_id}/report",
    response_model=TechcardsReport,
    summary=summary_for_get_techcards_report,
    description=description_for_get_techcards_report
)
async def get_techcards_report(
    session: SessionDep,
    plan_id: int,
    _=Depends(UserDependency([ # noqa
        cfg.UserRoles.ADMIN, # noqa
        cfg.UserRoles.PRODUCTIONMANAGER # noqa
    ])) # noqa
) -> dict:

    return await TechcardDAO.get_techcards_report(
        plan_id=plan_id,
        session=session
    )


@techcard_router.get(
    "/{techcard_id}",
    response_model=TechcardTechcardProductResponse,
    summary=summary_for_get_techcard,
    description=description_for_get_techcard
)
async def get_techcard(
        session: SessionDep,
        techcard_id: int,
        _=Depends(UserDependency([ # noqa
            cfg.UserRoles.ADMIN, # noqa
            cfg.UserRoles.PRODUCTIONMANAGER # noqa
        ])) # noqa
) -> Techcard:
    return await TechcardDAO.get_full_techcard(
        techcard_id=techcard_id,
        session=session
    )


@techcard_router.get("/{techcard_id}/excel/", response_model=None)
async def get_excel_techcard(
        session: SessionDep,
        techcard_id: int,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER]))  # noqa
) -> StreamingResponse:
    techcard_data, filename = await TechcardDAO.get_techcard_info(
        techcard_id=techcard_id,
        session=session
    )
    file = build_techcard_excel(data=techcard_data)
    return StreamingResponse(
        file,
        media_type="application/vnd.openxmlformats-officedocument."
                   "spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''"
                                   f"{urllib.parse.quote(filename)}.xlsx"
        }
    )


@techcard_router.get(
    "/{techcard_id}/pdf/",
    response_model=None,
    summary="Скачать техкарту в PDF"
)
async def get_pdf_techcard(
    session: SessionDep,
    techcard_id: int,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> StreamingResponse:
    techcard_data, filename = await TechcardDAO.get_techcard_info(
        techcard_id=techcard_id,
        session=session
    )
    excel_io = build_techcard_excel(data=techcard_data)
    pdf_io = xlsx_to_pdf(excel_io.getvalue())

    return StreamingResponse(
        pdf_io,
        media_type="application/pdf",
        headers={
            "Content-Disposition":
                f"attachment; filename*=UTF-8''{urllib.parse.quote(filename)}.pdf" # noqa
        }
    )


@techcard_router.delete(
    "/{techcard_id}",
    response_model=TechcardResponse,
    summary=summary_for_delete_techcard,
    description=description_for_delete_techcard
)
async def delete_techcard(
        session: SessionDep,
        techcard_id: int,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> Techcard:
    techcard = await TechcardDAO.get(id=techcard_id, session=session)

    await TechcardDAO.delete(id=techcard_id, session=session)

    return techcard


@techcard_router.get(
    "/{techcard_id}/tree",
    response_model=TechcardProductTreeResponse,
    summary=summary_for_get_techcard_tree,
    description=description_for_get_techcard_tree

)
async def get_techcard_tree(
        session: SessionDep,
        techcard_id: int,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> dict:
    return await TechcardProductDAO.get_tree_dict(
        techcard_id=techcard_id,
        session=session
    )


@techcard_router.get(
    "/products/{product_id}/tree",
    response_model=TechcardProductTreeResponse,
    summary=summary_for_get_techcard_product_tree,
    description=description_for_get_techcard_product_tree
)
async def get_techcard_product_tree(
        session: SessionDep,
        product_id: int,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> dict:
    return await TechcardProductDAO.get_tree_dict(
        product_id=product_id,
        session=session
    )


# ----------TECHCARDS PRODUCTS----------
techcard_product_router = APIRouter(
    prefix='/api/techcards/{techcard_id}/products',
    tags=['TechCardsProducts']
)


@techcard_product_router.post(
    "/",
    response_model=TechcardProductResponse,
    summary=summary_for_create_techcard_product,
    description=description_for_create_techcard_product
)
async def create_techcard_product(
        session: SessionDep,
        techcard_id: int,
        techcard_product_data: TechcardProductRequest,
        current_user: User = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> TechcardProduct:
    await TechcardDAO.check_techcard_status(
        techcard_id=techcard_id,
        session=session
    )
    techcard_product = await TechcardProductDAO.add_techcard_product(
        session=session,
        techcard_id=techcard_id,
        techcard_values={
            'user_modifier_id': getattr(current_user, 'id'),
            'modified_date': datetime.now().replace(microsecond=0)
        },
        techcard_product_values={
            'parent_id': techcard_product_data.parent_id,
            'count': techcard_product_data.count,
            'product_id': techcard_product_data.product_id
        }
    )

    return await TechcardProductDAO.get_full_techcard_product(
        techcard_product=techcard_product,
        session=session
    )


@techcard_product_router.put(
    "/{product_id}",
    response_model=TechcardProductUpdateResponse,
    summary=summary_for_update_techcard_product,
    description=description_for_update_techcard_product
)
async def update_techcard_product(
        session: SessionDep,
        techcard_id: int,
        product_id: int,
        techcard_product_data: TechcardProductUpdateRequest,
        current_user: User = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> TechcardProduct:
    await TechcardDAO.check_techcard_status(
        techcard_id=techcard_id,
        session=session
    )
    techcard_product = await TechcardProductDAO.update_techcard_product(
        techcard_id=techcard_id,
        techcard_product_id=product_id,
        techcard_values={
            'user_modifier_id': getattr(current_user, 'id'),
            'modified_date': datetime.now().replace(microsecond=0)
        },
        count=techcard_product_data.count,
        session=session
    )

    return await TechcardProductDAO.get_full_techcard_product(
        techcard_product=techcard_product,
        session=session
    )


@techcard_product_router.get(
    "/{product_id}",
    response_model=TechcardProductsResponse,
    summary=summary_for_get_techcard_product,
    description=description_for_get_techcard_product
)
async def get_techcard_product(
        session: SessionDep,
        techcard_id: int,
        product_id: int,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> TechcardProduct:
    await TechcardDAO.get(id=techcard_id, session=session)

    techcard_product = await TechcardProductDAO.get(
        id=product_id,
        session=session
    )

    return await TechcardProductDAO.get_full_techcard_product(
        techcard_product=techcard_product,
        session=session
    )


@techcard_product_router.delete(
    "/{product_id}",
    response_model=TechcardProductUpdateResponse,
    summary=summary_for_delete_techcard_product,
    description=description_for_delete_techcard_product
)
async def delete_techcard_product(
        session: SessionDep,
        techcard_id: int,
        product_id: int,
        _=Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.PRODUCTIONMANAGER])) # noqa
) -> TechcardProduct:
    await TechcardDAO.check_techcard_status(
        techcard_id=techcard_id,
        session=session
    )
    techcard_product = await TechcardProductDAO.get(
        id=product_id,
        session=session
    )

    await TechcardProductDAO.delete_techcard_product(
        techcard_product_id=product_id,
        session=session
    )

    return techcard_product
