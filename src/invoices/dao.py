from datetime import datetime
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio.session import AsyncSession

from src.dao.base import BaseDAO
from src.dao.models import Invoice
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionManager


class InvoiceDAO(BaseDAO[Invoice]):
    model = Invoice

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def invoice_paginate(
            cls,
            session: AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            date: Optional[datetime] = None,
            workshop_recipient_ids: Optional[List[int]] = None,
            **filters: object
    ) -> PagePaginate:
        filters = {
            k: v for k, v in filters.items() if v is not None
        }
        if workshop_recipient_ids is not None:
            base_query = select(Invoice).where(
                Invoice.workshop_recipient_id.in_(workshop_recipient_ids))

        invoices = await InvoiceDAO.paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            filters=filters,
            base_query=base_query if workshop_recipient_ids is not None else None # noqa
        )

        result = PagePaginate(
            values=[],
            total=0,
            page=page,
            page_size=page_size
        )
        if date is not None:
            for invoice in invoices.values:
                if invoice.date.date() >= date.date():
                    result.values.append(invoice)
                    result.total += 1
            return result
        return invoices
