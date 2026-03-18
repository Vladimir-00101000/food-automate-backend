from typing import Optional

from fastapi import APIRouter, Depends, Query

from src.authorization import UserDependency
from src.batches.dao import BatchDAO
from src.config import cfg
from src.dao.session_manager import SessionDep
from src.journal.dao import JournalSupplyDAO
from src.journal.schemas import (
    BatchDeviationResponse, JournalResponse, SupplyDeviationResponse
)

journal_router = APIRouter(prefix='/api/journal', tags=['Journal'])


@journal_router.get("/", response_model=JournalResponse)
async def get_journal(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    workshop_sender_id: Optional[int] = Query(
        None, description="Фильтр по цеху отправителю"
    ),
    workshop_recipient_id: Optional[int] = Query(
        None, description="Фильтр по цеху получателю"
    ),
    plan_id: Optional[int] = Query(
        None, description="Фильтр по плану"
    ),
    query: Optional[str] = Query(None, description="Поиск"),
    _=Depends(UserDependency()) # noqa
) -> dict[str, list[BatchDeviationResponse] | list[SupplyDeviationResponse]]:
    batch_deviation = await BatchDAO.batch_paginate(
        session=session,
        page=page,
        page_size=page_size,
        search_query=query,
        plan_id=plan_id,
        journal=True,
        status=cfg.ProductionStatuses.DONE,
        workshop_recipient_id=workshop_recipient_id,
        workshop_sender_id=workshop_sender_id
    )
    supply_deviations = await JournalSupplyDAO.paginate(session=session)
    return {
        'batch_deviations': batch_deviation.values,
        'supply_deviations': supply_deviations.values
    }
