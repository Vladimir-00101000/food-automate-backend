from datetime import datetime
from typing import List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query

from src.authorization import UserDependency
from src.config import cfg
from src.dao.models import Invoice
from src.dao.schemas import PagePaginate
from src.invoices.dao import InvoiceDAO
from src.invoices.schemas import (InvoiceRequest,
                                  InvoiceResponse,
                                  InvoicesPaginateResponse)
from src.minio.minio_client import minio_client


invoice_router = APIRouter(prefix='/api/invoices', tags=['Invoices'])


@invoice_router.post("/", response_model=InvoiceResponse)
async def create_invoice(
    invoice_data: InvoiceRequest,
    cur_user = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER]))  # noqa
) -> InvoiceResponse:
    invoice = await InvoiceDAO.create(
        workshop_recipient_id=invoice_data.workshop_recipient_id,
        date=invoice_data.date,
        user_id=cur_user.id
    )

    date_str = invoice_data.date.strftime('%Y-%m-%d')
    folder = f'{date_str}-{invoice.id}'
    server_names = [f"{date_str}-{uuid4()}" for _ in invoice_data.photos]
    photos = await minio_client.put_presign_links(
        bucket=cfg.MinIOBucketNames.INVOICE_PHOTO.value,
        path=folder,
        photo_names=server_names,
    )
    return InvoiceResponse(
        id=invoice.id,  # type: ignore
        date=invoice_data.date,
        workshop_recipient_id=invoice_data.workshop_recipient_id,
        user_id=cur_user.id,
        photos=photos
    )


@invoice_router.get("/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(
    invoice_id: UUID,
    cur_user = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER]))  # noqa
) -> InvoiceResponse:
    invoice = await InvoiceDAO.get(id=invoice_id)
    photos = await minio_client.get_presign_links(
        bucket=cfg.MinIOBucketNames.INVOICE_PHOTO.value,
        path=f'{invoice.date.strftime("%Y-%m-%d")}-{invoice.id}'
    )

    return InvoiceResponse(
        id=invoice.id,
        date=invoice.date,
        user_id=invoice.user_id,
        workshop_recipient_id=invoice.workshop_recipient_id,
        photos=photos
    )


@invoice_router.get("/", response_model=InvoicesPaginateResponse)
async def get_invoices(
        page: int = Query(
            1,
            ge=1,
            description="Номер страницы"
        ),
        page_size: int = Query(
            -1,
            ge=-1,
            le=100,
            description="Количество элементов на странице"
        ),
        date: Optional[datetime] = Query(
            default=None,
            description="Дата накладной"
        ),
        workshop_recipient_ids: Optional[List[int]] = Query(
            default=None,
            description="ID мастерских, к которым относятся накладные"
        ),
        query: Optional[str] = Query(None, description="Поиск"),
        cur_user = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER]))  # noqa
) -> PagePaginate:
    return await InvoiceDAO.invoice_paginate(
        page=page,
        page_size=page_size,
        search_query=query,
        date=date,
        workshop_recipient_ids=workshop_recipient_ids
    )


@invoice_router.delete("/{invoice_id}", response_model=InvoiceResponse)
async def delete_invoice(
    invoice_id: UUID,
    cur_user = Depends(UserDependency([cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER]))  # noqa
) -> Invoice:
    invoice = await InvoiceDAO.get(id=invoice_id)
    await minio_client.delete_minio_photo(
        bucket=cfg.MinIOBucketNames.INVOICE_PHOTO.value,
        path=f'{invoice.date.strftime("%Y-%m-%d")}-{invoice.id}'
    )
    return await InvoiceDAO.delete(id=invoice_id)
