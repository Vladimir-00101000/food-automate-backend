from datetime import datetime
from typing import Any

from fastapi import HTTPException, status

from src.config import Config as cfg
from src.orders.schemas import DistributionInfo


def get_techcard_from_techcards(
        order: dict, techcards: list
) -> tuple[Any | None, bool | None]:
    for techcard in techcards:
        if techcard.name == order['name']['value']:
            return techcard, False
        if (techcard.name.replace(' ', '').lower() ==
                order['name']['value'].replace(' ', '').lower()):
            return techcard, True
    return None, None


def get_orders_from_hierarhy(orders: list[dict]) -> list[dict]:
    result = []
    for create_order in orders:
        for shipment_order in create_order['orders_info']:
            for order in shipment_order['orders']:
                result.append(order)
    return result


def distributions_validate(
        customer: str,
        distributions: list[DistributionInfo]
) -> None:
    error = ''
    for distribution in distributions:
        if distribution.name not in getattr(
                cfg.DistributionCenters, customer.upper()):
            error += f'{distribution.name}\n'

    if error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f'Недопустимый распределительный центр:\n{error}'
        )


def get_order_name(item: Any) -> str:
    if item.product_id is not None and item.product is not None:
        return item.product.name
    elif item.techcard_id is not None and item.techcard is not None:
        return item.techcard.name
    return ""


def get_date_from_file(date: str | datetime) -> datetime:
    if isinstance(date, datetime):
        return date
    else:
        return datetime.strptime(date, "%d.%m.%Y")
