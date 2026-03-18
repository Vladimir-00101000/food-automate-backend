from collections import Counter
from datetime import datetime
from http.client import HTTPException
from io import BytesIO
from typing import Optional

from fastapi import Query

from sqlalchemy import Date, cast, desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.dao.base import BaseDAO
from src.dao.models import (
    Deviation,
    DeviationDomain,
    Inspection
)
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.inspections.excel_creator import excel_stats


class InspectionDAO(BaseDAO[Inspection]):
    model = Inspection
    options = [
        selectinload(Inspection.user),
        selectinload(Inspection.workshop_manager),
        selectinload(Inspection.deviations)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def inspection_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            sector: Optional[int] = None,
            date_sort: bool = True,
            selected_date: Optional[str] = None,
            workshop_manager_id: Optional[int] = None,
            **filters: object
    ) -> PagePaginate:
        # Remove None values from filters
        filters = {
            k: v for k, v in filters.items() if v is not None
        }

        query = select(cls.model)

        if sector is not None:
            query = query.where(cls.model.sector == sector)

        if workshop_manager_id is not None:
            query = query.where(
                cls.model.workshop_manager_id == workshop_manager_id
            )

        if selected_date is not None:
            query = query.where(
                cast(cls.model.created_date, Date) == selected_date
            )

        if date_sort:
            query = query.order_by(desc(cls.model.created_date))
        else:
            query = query.order_by(cls.model.created_date)

        return await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            base_query=query,
            **filters
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_stat(
            cls,
            session: SessionDep | AsyncSession,
            date_start: Optional[datetime],
            date_end: Optional[datetime]
    ) -> list[dict]:

        if date_start is not None:
            date_start = date_start.replace(
                hour=0, minute=0, second=0, microsecond=0
            )

        if date_end is not None:
            date_end = date_end.replace(
                hour=23, minute=59, second=59, microsecond=999999
            )

        all_domains = (
            await DeviationDomainDAO.paginate(session=session)
        ).values
        domain_names = [domain.name for domain in all_domains]

        base_query = select(cls.model)
        if date_start:
            base_query = base_query.where(cls.model.created_date >= date_start)
        if date_end:
            base_query = base_query.where(cls.model.created_date <= date_end)
        inspections = (await cls.paginate(
            session=session, base_query=base_query)).values
        inspection_ids = [inspection.id for inspection in inspections]

        sectors = {}
        for inspection in inspections:
            if inspection.sector not in sectors:
                sectors[inspection.sector] = {
                    'sector_name': f'Сектор {inspection.sector}',
                    'inspections_count': 0,
                    'deviation_domains': {},
                    'total': {
                        'deviation': 0,
                        'remark': 0,
                        'number_of_checks': 0
                    }
                }
                for domain_name in domain_names:
                    sectors[inspection.sector]['deviation_domains'][
                        domain_name] = {
                        'deviation': 0,
                        'remark': 0
                    }

            sectors[inspection.sector]['inspections_count'] += 1
            sectors[inspection.sector]['total']['number_of_checks'] += 1

        query = select(Deviation).where(
            Deviation.inspection_id.in_(inspection_ids))
        deviations = (await DeviationDAO.paginate(
            session=session, base_query=query)).values

        for deviation in deviations:
            inspection = next(
                (i for i in inspections if i.id == deviation.inspection_id),
                None
            )
            if not inspection:
                continue

            sector = sectors[inspection.sector]
            domain_name = deviation.deviation_domain.name

            if deviation.type == 'deviation':
                sector['deviation_domains'][domain_name]['deviation'] += 1
                sector['total']['deviation'] += 1
            elif deviation.type == 'remark':
                sector['deviation_domains'][domain_name]['remark'] += 1
                sector['total']['remark'] += 1

        result = []
        for sector_data in sectors.values():
            domains_list = [
                {'name': name, **counts}
                for name, counts in sector_data['deviation_domains'].items()
            ]

            inspections_count = sector_data['inspections_count']
            if inspections_count > 0:
                sector_data['total']['deviation'] /= inspections_count
                sector_data['total']['remark'] /= inspections_count

            result.append({
                'sector_name': sector_data['sector_name'],
                'deviation_domains': domains_list,
                'total': sector_data['total']
            })

        return result


class DeviationDAO(BaseDAO[Deviation]):
    model = Deviation
    options = [
        selectinload(Deviation.deviation_domain),
        selectinload(Deviation.inspection).selectinload(Inspection.user),
        selectinload(Deviation.inspection)
        .selectinload(Inspection.workshop_manager),
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def deviation_paginate(
            cls,
            session: SessionDep | AsyncSession,
            inspection_id: int,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            deviation_domain_id: Optional[int] = None,
            type_sort: bool = True,
            **filters: object
    ) -> PagePaginate:
        filters = {
            k: v for k, v in filters.items() if v is not None
        }

        query = select(cls.model)
        query = query.where(
            cls.model.inspection_id == inspection_id
        )

        if deviation_domain_id is not None:
            query = query.where(
                cls.model.deviation_domain_id == deviation_domain_id
            )

        if type_sort:
            query = query.order_by(desc(cls.model.type))
        else:
            query = query.order_by(cls.model.type)

        return await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            base_query=query,
            **filters
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def excel_stats_report(
        cls,
        session: SessionDep | AsyncSession,
        date_start: datetime = Query(..., description="Дата начала отчёта"),
        date_end: datetime = Query(description="Дата окончания"),
        sector: Optional[int] = Query(None, description="Сектор")
    ) -> BytesIO:
        all_inspections = (await InspectionDAO.inspection_paginate(
            sector=sector,
            session=session
        )).values
        if len(all_inspections) == 0:
            raise HTTPException(
                status_code=404,
                detail="Нет проверок в заданный период или для заданного сектора" # noqa
            )
        inspections = [
            inspection for inspection in all_inspections
            if date_start <= inspection.created_date <= date_end # noqa
        ]
        data = []
        all_types = {}
        for inspection in inspections:
            deviations = (await cls.paginate(
                session=session,
                inspection_id=inspection.id
            )).values
            for deviation in deviations:
                deviation_domain = deviation.deviation_domain.name
                deviation_type = deviation.type
                all_types.setdefault(deviation_domain, [])
                if deviation_type not in all_types[deviation_domain]:
                    all_types[deviation_domain].append(deviation_type)
                data.append({
                    "sector": inspection.sector,
                    "domain": deviation_domain,
                    "type": deviation_type
                })
        inspections_sector = Counter(inspection.sector
                                     for inspection in inspections)
        return excel_stats(
            data=data,
            all_types=all_types,
            all_deviation_domains=list(all_types.keys()),
            inspections_sector=inspections_sector
        )


class DeviationDomainDAO(BaseDAO[DeviationDomain]):
    model = DeviationDomain
    options = [
        selectinload(DeviationDomain.deviation_id)
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def deviation_domain_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            inspection_id: Optional[int] = None,
            **filters: object
    ) -> PagePaginate:
        filters = {k: v for k, v in filters.items() if v is not None}

        base_q = select(cls.model)

        domains_page = await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            base_query=base_q,
            **filters
        )

        if not inspection_id:
            return domains_page

        domain_ids = [val.id for val in domains_page.values]

        if not domain_ids:
            return domains_page

        deviations_page = await DeviationDAO.deviation_paginate(
            session=session,
            inspection_id=inspection_id
        )

        counts = Counter(
            [dev.deviation_domain_id for dev in deviations_page.values]
        )

        for val in domains_page.values:
            val.count = counts.get(val.id, 0)

        return domains_page
