
from sqlalchemy.ext.asyncio import AsyncSession

from src.dao.session_manager import SessionDep
from src.techcards.dao import TechcardProductDAO
from src.techcards.utils import round_up_2_decimals


async def get_product_price(
        session: SessionDep | AsyncSession,
        product_id: int
) -> float:
    techcard_products = (await TechcardProductDAO.paginate(
        session=session, product_id=product_id
    )).values
    if techcard_products:
        material_cost = await TechcardProductDAO.get_material_cost(
            session=session, techcard_product=techcard_products[0]
        )
        material_cost = material_cost / techcard_products[0].count
        return round_up_2_decimals(material_cost)
    return 0
