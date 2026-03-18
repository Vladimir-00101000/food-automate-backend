from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException, status

from sqlalchemy import Row, RowMapping, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.config import Config as cfg
from src.dao.base import BaseDAO
from src.dao.models import Product, Task, Techcard, TechcardProduct, Workshop
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep, SessionManager
from src.products.dao import ProductDAO
from src.tasks.dao import TaskDAO
from src.techcards.schemas import TechcardRequest
from src.techcards.techcard_tree import TechcardProductNode, TechcardTree


class TechcardDAO(BaseDAO[Techcard]):
    model = Techcard

    @classmethod
    async def _process_product_structure(
            cls,
            session: SessionDep | AsyncSession,
            structure: List[Dict[str, Any]],
            techcard_id: int,
            root_product_id: int,
            parent_product_id: int
    ) -> None:
        for item in structure:
            product_data = item['product']
            product = (await ProductDAO.paginate(
                session=session,
                code=product_data['code']
            )).values[0]

            if not product:
                product = await ProductDAO.create(
                    session=session,
                    **product_data
                )

            await TechcardProductDAO.create(
                session=session,
                techcard_id=techcard_id,
                parent_id=parent_product_id,
                product_id=product.id,
                count=item['count']
            )

            if item.get('children'):
                await cls._process_product_structure(
                    session,
                    item['children'],
                    techcard_id,
                    root_product_id,
                    product.id
                )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def create_techcard(
            cls,
            session: SessionDep | AsyncSession,
            techcard_data: TechcardRequest,
            user_creator_id: int,
            user_modifier_id: int,
            status: str
    ) -> Techcard:
        if techcard_data.customer == cfg.Customers.VKUSVILL:
            code = cfg.TechcardCodeTag.VKUSVILL
        elif techcard_data.customer == cfg.Customers.SAMOKAT:
            code = cfg.TechcardCodeTag.SAMOKAT
        else:
            code = cfg.TechcardCodeTag.PEREKRESTOK

        techcard = await cls.create(
            session=session,
            created_date=datetime.now().replace(microsecond=0),
            modified_date=datetime.now().replace(microsecond=0),
            status=status,
            user_creator_id=user_creator_id,
            user_modifier_id=user_modifier_id,
            code=code,
            **techcard_data.dict(exclude_unset=True)
        )

        return await cls.update(
            session=session,
            id=techcard.id,
            code=f"{techcard.code}{str(techcard.id).zfill(5)}"
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_full_techcard(
            cls,
            session: SessionDep | AsyncSession,
            techcard_id: int
    ) -> Techcard:
        """Получение техкарты со всеми вложенными атрибутами"""
        techcard = await TechcardDAO.get(id=techcard_id)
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

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def check_techcard_status(
            cls,
            session: SessionDep | AsyncSession,
            techcard_id: int
    ) -> None:
        techcard = await TechcardDAO.get(session=session, id=techcard_id)
        if techcard.status == cfg.TechcardStatuses.DONE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='Статус техкарты: "В производстве"\n'
                       'Действия с данной техкартой запрещены!')

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def techcard_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            search_fields: Optional[list] = None,
            alphabet_sort: bool = True,
            **filters: Any
    ) -> PagePaginate:

        query = select(cls.model)

        if alphabet_sort:
            query = query.order_by(func.lower(cls.model.name))
        else:
            query = query.order_by(desc(func.lower(cls.model.name)))

        return await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            search_fields=search_fields,
            base_query=query,
            **filters
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_techcards_report(
            cls,
            session: SessionDep | AsyncSession,
            plan_id: int
    ) -> dict:

        from src.workshops.dao import WorkshopsDAO

        workshop = (await WorkshopsDAO.paginate(
            session=session,
            workshop_type=cfg.WorkshopType.DELIVERYWORKSHOP
        )).values[0]
        query = select(Task).where(Task.status.in_([
            cfg.TaskStatuses.WORK, cfg.TaskStatuses.DONE
        ]))
        tasks = (await TaskDAO.paginate(
            session=session,
            base_query=query,
            workshop_recipient_id=workshop.id,
            plan_id=plan_id
        )).values

        uniq_product_ids = {task.product_id for task in tasks}

        base_query = select(TechcardProduct).where(
            TechcardProduct.product_id.in_(uniq_product_ids))

        techcard_products = (await TechcardProductDAO.paginate(
            session=session,
            base_query=base_query
        )).values

        t_p_map = {t_p.product_id: t_p for t_p in techcard_products}

        table_info = {
            "sum_count_total": 0.0,
            "sum_count_expected": 0.0,
            "sum_count_made": 0.0,
            "sum_price_total": 0.0
        }
        cur_tasks = {}
        for task in tasks:
            task.preparing_response()
            tp_price = await TechcardProductDAO.get_material_cost(
                session=session,
                techcard_product=t_p_map[task.product_id],
                is_main_techcard_product=True
            )
            coef = round(1 / t_p_map[task.product_id].count)
            count_total = task.count_total * coef
            count_expected = task.count_work * coef
            count_made = (task.count_shipped + task.count_accepted) * coef
            price_total = count_total * tp_price

            if cur_tasks.get(task.product_id):
                cur_tasks[task.product_id]["count_total"] += count_total
                cur_tasks[task.product_id][
                    "count_expected"] += count_expected
                cur_tasks[task.product_id]["count_made"] += count_made
                cur_tasks[task.product_id]["price_total"] += price_total
            else:
                cur_tasks[task.product_id] = {
                    "count_total": count_total,
                    "count_expected": count_expected,
                    "count_made": count_made,
                    "price_total": price_total,
                    "techcard_name": t_p_map[task.product_id].techcard.name
                }
            table_info["sum_count_total"] += count_total
            table_info["sum_count_expected"] += count_expected
            table_info["sum_count_made"] += count_made
            table_info["sum_price_total"] += price_total

        # Добавляем процент выполнения для каждой записи
        for row_key in cur_tasks:
            cur_tasks[row_key]["count_total"] = round(
                cur_tasks[row_key]["count_total"])
            cur_tasks[row_key]["count_expected"] = round(
                cur_tasks[row_key]["count_expected"])
            cur_tasks[row_key]["count_made"] = round(
                cur_tasks[row_key]["count_made"])
            cur_tasks[row_key]["price_total"] = round(
                cur_tasks[row_key]["price_total"], 2)
            cur_tasks[row_key]["completion_percentage"] = round(
                (cur_tasks[row_key]["count_made"] / cur_tasks[row_key][
                    "count_total"]) * 100
                if cur_tasks[row_key]["count_total"] > 0 else 0,
                2
            )

        table_info["sum_count_total"] = round(
            table_info["sum_count_total"])
        table_info["sum_count_expected"] = round(
            table_info["sum_count_expected"])
        table_info["sum_count_made"] = round(
            table_info["sum_count_made"])
        table_info["sum_price_total"] = round(
            table_info["sum_price_total"], 2)
        # Процент выполнения для общей суммы
        table_info["sum_completion_percentage"] = round(
            (table_info["sum_count_made"] / table_info[
                "sum_count_total"]) * 100
            if table_info["sum_count_total"] > 0 else 0,
            2
        )

        table_info['rows'] = cur_tasks.values()

        return table_info

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_techcard_info(
            cls,
            techcard_id: int,
            session: SessionDep | AsyncSession
    ) -> tuple[list[dict], str]:
        techcard = await TechcardDAO.get(id=techcard_id)
        techcard_product = (await TechcardProductDAO.paginate(
            session=session,
            techcard_id=techcard_id,
            parent_id=None
        )).values[0]

        tree = await TechcardProductDAO.get_tree(
            session=session, techcard_product=techcard_product
        )

        def process_tree_node(
            node: Any,
            number: str = "1"
        ) -> dict:
            """
            Обрабатывает узел дерева и его детей

            Args:
                node: узел дерева (techcard_product)
                number: строковое представление номера (для иерархии)
            """
            product = node.techcard_product

            # Формируем данные для текущего узла
            result = {
                "number": number,
                "name": product.product.name,
                "code": product.product.code,
                "workshop": product.product.workshop.name,
                "norm": product.count,
                "unit": product.product.measure,
                "price": None,
                "sum": None,
                "children": []
            }

            # Обрабатываем дочерние узлы
            if hasattr(node, 'children') and node.children:
                for i, child_node in enumerate(node.children, 1):
                    child_number = f"{number}.{i}"
                    child_data = process_tree_node(child_node, child_number)
                    result["children"].append(child_data)

            return result

        # Вызываем функцию для корневого узла
        data = [process_tree_node(tree)]
        techcard_product = (await TechcardProductDAO.techcard_products_paginate( # noqa
            session=session,
            techcard_id=techcard_id
        )).values[0]
        parent_product = techcard_product.parent_techcard_product.product
        return data, str(parent_product.name)


class TechcardProductDAO(BaseDAO[TechcardProduct]):
    model = TechcardProduct
    options = [
        selectinload(TechcardProduct.product).selectinload(
            Product.workshop).selectinload(Workshop.parent_workshop),
        selectinload(TechcardProduct.product).selectinload(
            Product.workshop_storage).selectinload(Workshop.parent_workshop),
        selectinload(TechcardProduct.product).selectinload(
            Product.importance_line).selectinload(Workshop.parent_workshop),
        selectinload(TechcardProduct.product).selectinload(
            Product.labour_hours),
        selectinload(TechcardProduct.techcard),
        selectinload(TechcardProduct.child_techcard_products).selectinload(
            TechcardProduct.product
        ),
        selectinload(TechcardProduct.parent_techcard_product).selectinload(
            TechcardProduct.product
        )
    ]

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def _get_leaf_techcard_products(
            cls,
            session: SessionDep | AsyncSession,
            techcard_product: TechcardProduct
    ) -> List[TechcardProduct]:

        child_techcard_products = (await cls.paginate(
            session=session,
            parent_id=techcard_product.id
        )).values
        if child_techcard_products:
            child_leaves = []
            for child_techcard_product in child_techcard_products:
                child_leaves += await cls._get_leaf_techcard_products(
                    session=session,
                    techcard_product=child_techcard_product
                )

            return child_leaves
        return [techcard_product]

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def _get_leaf_techcard(
            cls,
            session: SessionDep | AsyncSession,
            techcard_product: TechcardProduct
    ) -> List[TechcardProduct]:

        techcard_products = (await cls.paginate(
            session=session,
            techcard_id=techcard_product.techcard_id
        )).values
        leaf_techcard_products = [
            t_p for t_p in techcard_products if not t_p.child_techcard_products
        ]

        return leaf_techcard_products

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def check_feedstock_workshop(
            cls,
            session: SessionDep | AsyncSession,
            techcard_product: TechcardProduct,
            skip_error: bool = False,
            is_main_techcard_product: bool = False
    ) -> List[TechcardProduct]:

        if is_main_techcard_product:
            target_function = cls._get_leaf_techcard
        else:
            target_function = cls._get_leaf_techcard_products

        leaf_techcard_products = await target_function(
            session=session,
            techcard_product=techcard_product
        )

        # Проверяем, что все листовые продукты относятся к нужным складам
        invalid_techcard_products = [
            leaf_techcard_product
            for leaf_techcard_product in leaf_techcard_products
            if leaf_techcard_product.product.workshop.workshop_type not in [
                cfg.WorkshopType.ACCEPTANCEWORKSHOP
            ]
        ]

        if invalid_techcard_products and not skip_error:
            product_details = ", ".join([
                tp.product.name for tp in invalid_techcard_products
            ])
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Найдены конечные продукты не относящиеся к складам "
                       f"сырья или упаковки: {product_details}"
            )

        return leaf_techcard_products

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def check_techcard_statuses(
            cls,
            session: SessionDep | AsyncSession,
            techcard_product: TechcardProduct
    ) -> Sequence[Row | RowMapping | Any]:
        source_parent_techcard_products = (await cls.paginate(
            session=session,
            product_id=techcard_product.product_id
        )).values
        if source_parent_techcard_products:
            for source_parent_techcard_product in source_parent_techcard_products: # noqa
                if source_parent_techcard_product.techcard.status == cfg.TechcardStatuses.DONE: # noqa
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Существует техкарта в статусе "
                               f"{cfg.TechcardStatuses.DONE.value}, которая "
                               f"содержит продукт "
                               f"{source_parent_techcard_product.product.name}"
                    )
        return source_parent_techcard_products

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def add_techcard_product(
            cls,
            session: SessionDep | AsyncSession,
            techcard_id: int,
            techcard_values: dict,
            techcard_product_values: dict
    ) -> TechcardProduct:

        # Обновляем технологическую карту
        await TechcardDAO.update(
            session=session,
            id=techcard_id,
            **techcard_values
        )

        product_id = techcard_product_values.get('product_id')
        source_techcard_products = (await cls.paginate(
            session=session,
            product_id=product_id
        )).values

        # Проверяем наличие родительского элемента
        parent_id = techcard_product_values.get('parent_id')

        # Случай 1: Без родительского элемента и без исходных продуктов -
        # создаем новый продукт
        if not parent_id and not source_techcard_products:
            return await cls.create(
                session=session,
                techcard_id=techcard_id,
                **techcard_product_values
            )

        count = techcard_product_values.get('count')
        # Случай 2: Без родительского элемента, но с исходными продуктами
        if not parent_id and source_techcard_products:

            return await cls.add_source_techcard_product(
                session=session,
                techcard_id=techcard_id,
                parent_id=None,
                coef=count / source_techcard_products[0].count,
                source_techcard_product=source_techcard_products[0]
            )

        # Случай 3: С родительским элементом
        if parent_id:
            result_product = ""
            # Получаем родительский продукт технологической карты
            parent_techcard_product = await cls.get(
                session=session, id=parent_id
            )

            for child_tp in parent_techcard_product.child_techcard_products:
                if child_tp.product.id == product_id:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Такой продукт в "
                               f"{parent_techcard_product.product.name} "
                               f"уже существует"
                    )
            if parent_techcard_product.product.id == product_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"{parent_techcard_product.product.name} не может"
                           f"состоять из "
                           f"{parent_techcard_product.product.name}"
                )

            # Получаем связанные родительские продукты и проверяем что они не
            # в готовой техкарте
            source_parent_techcard_products = (
                await cls.check_techcard_statuses(
                    session=session,
                    techcard_product=parent_techcard_product
                )
            )

            # Обрабатываем каждый родительский продукт
            for source_parent_tp in source_parent_techcard_products:
                # Вычисляем коэффициент
                if source_techcard_products:
                    coef = (
                        count / source_techcard_products[0].count *
                        source_parent_tp.count / parent_techcard_product.count
                    )
                    # Добавляем источник в технологическую карту
                    new_tp = await cls.add_source_techcard_product(
                        session=session,
                        techcard_id=source_parent_tp.techcard_id,
                        parent_id=source_parent_tp.id,
                        coef=coef,
                        source_techcard_product=source_techcard_products[0]
                    )
                else:
                    coef = (
                        source_parent_tp.count / parent_techcard_product.count
                    )
                    new_tp = await cls.create(
                        session=session,
                        techcard_id=source_parent_tp.techcard_id,
                        parent_id=source_parent_tp.id,
                        product_id=product_id,
                        count=count * coef
                    )

                # Если это основной родитель, сохраняем результат
                if parent_techcard_product.id == source_parent_tp.id:
                    result_product = new_tp

            techcard_ids = {
                t.techcard_id
                for t in source_parent_techcard_products
            }

            if (await cls.has_cycle_via_tree(
                session=session,
                parent_tp=parent_techcard_product,
                new_product_id=product_id,
                source_techcard_id=techcard_id,
                techcards=techcard_ids
            )):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Нельзя добавлять, возникает цикличность"
                )

            return result_product
        return None

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def add_source_techcard_product(
        cls,
        session: SessionDep | AsyncSession,
        techcard_id: int,
        parent_id: int,
        coef: float,
        source_techcard_product: TechcardProduct
    ) -> TechcardProduct:
        techcard_product = await cls.create(
            session=session,
            parent_id=parent_id,
            techcard_id=techcard_id,
            product_id=source_techcard_product.product_id,
            count=source_techcard_product.count * coef
        )
        if source_techcard_product.child_techcard_products:
            child_techcard_products = (await cls.paginate(
                session=session,
                parent_id=source_techcard_product.id
            )).values
            for child_techcard_product in child_techcard_products:
                await cls.add_source_techcard_product(
                    session=session,
                    techcard_id=techcard_id,
                    parent_id=techcard_product.id,
                    coef=coef,
                    source_techcard_product=child_techcard_product
                )

        return techcard_product

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_counts_techcard_product(
            cls,
            session: SessionDep | AsyncSession,
            techcard_product: TechcardProduct,
            coef: float
    ) -> None:
        await cls.update(
            session=session,
            id=techcard_product.id,
            count=techcard_product.count * coef
        )
        child_techcard_products = (await cls.paginate(
            session=session,
            parent_id=techcard_product.id
        )).values
        for child_techcard_product in child_techcard_products:
            await cls.update_counts_techcard_product(
                session=session,
                techcard_product=child_techcard_product,
                coef=coef
            )

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def update_techcard_product(
            cls,
            session: SessionDep | AsyncSession,
            techcard_id: int,
            techcard_product_id: int,
            techcard_values: dict,
            count: float
    ) -> TechcardProduct:

        await TechcardDAO.update(
            session=session,
            id=techcard_id,
            **techcard_values
        )

        techcard_product = await cls.get(
            session=session,
            id=techcard_product_id
        )
        updated_techcards = []
        if techcard_product.product_id:
            source_parent_techcard_products = await (
                cls.check_techcard_statuses(
                    session=session,
                    techcard_product=techcard_product.parent_techcard_product
                )
            )
            coef = count / techcard_product.count
            for source_parent_techcard_product in source_parent_techcard_products:  # noqa
                for child_techcard_product in source_parent_techcard_product.child_techcard_products:  # noqa
                    if (child_techcard_product.product_id ==
                            techcard_product.product_id):
                        updated_techcards.append(
                            source_parent_techcard_product.techcard.name
                        )
                        await cls.update_counts_techcard_product(
                            session=session,
                            techcard_product=child_techcard_product,
                            coef=coef
                        )
        techcard_product.updated_techcards = updated_techcards
        return techcard_product

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_material_cost(
            cls,
            session: SessionDep | AsyncSession,
            techcard_product: TechcardProduct,
            is_main_techcard_product: bool = False
    ) -> float | None:
        material_cost = 0
        leaf_techcard_products = await cls.check_feedstock_workshop(
            session=session,
            techcard_product=techcard_product,
            skip_error=True,
            is_main_techcard_product=is_main_techcard_product
        )
        if not leaf_techcard_products:
            return None
        for leaf_techcard_product in leaf_techcard_products:
            cur_price = leaf_techcard_product.product.price
            if cur_price is None:
                continue
            material_cost += cur_price * leaf_techcard_product.count

        return material_cost

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def count_number_bulk(
            cls,
            session: SessionDep | AsyncSession,
            techcard_id: int,
            parent_ids: List[int]
    ) -> Dict[int, int]:
        query = (
            select(
                cls.model.parent_id,
                func.count().label("count")
            )
            .where(
                cls.model.techcard_id == techcard_id,
                cls.model.parent_id.in_(parent_ids)
            )
            .group_by(cls.model.parent_id)
        )
        result = await session.execute(query)
        rows = result.all()

        return {row.parent_id: row.count for row in rows}

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_full_techcard_product(
            cls,
            session: SessionDep | AsyncSession,
            techcard_product: TechcardProduct
    ) -> TechcardProduct:
        """
        Получение продукта техкарты

        со всеми вложенными атрибутами с оптимизацией количества запросов
        """
        techcard_id = techcard_product.techcard_id

        main_children_count = await cls.count_number(
            session=session,
            techcard_id=techcard_id,
            parent_id=techcard_product.id
        )
        techcard_product.children_count = main_children_count

        techcard_product.cost = await TechcardProductDAO.get_material_cost(
            session=session, techcard_product=techcard_product
        )

        if main_children_count:
            sub_techcard_products = (await cls.techcard_products_paginate(
                session=session,
                techcard_id=techcard_id,
                parent_id=techcard_product.id
            )).values

            sub_ids = [sub_tp.id for sub_tp in sub_techcard_products]

            bulk_counts = await cls.count_number_bulk(
                session=session,
                techcard_id=techcard_id,
                parent_ids=sub_ids
            )

            for sub_tp in sub_techcard_products:
                sub_tp.children_count = bulk_counts.get(sub_tp.id, 0)
                sub_tp.cost = await TechcardProductDAO.get_material_cost(
                    session=session,
                    techcard_product=sub_tp
                )
            techcard_product.sub_techcard_products = sub_techcard_products

        return techcard_product

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def delete_techcard_product(
            cls,
            session: SessionDep | AsyncSession,
            techcard_product_id: int
    ) -> None:
        techcard_product = await cls.get(
            session=session,
            id=techcard_product_id
        )
        updated_techcards = []
        if techcard_product.parent_techcard_product:
            source_parent_techcard_products = await (
                cls.check_techcard_statuses(
                    session=session,
                    techcard_product=techcard_product.parent_techcard_product
                )
            )
            for source_parent_techcard_product in source_parent_techcard_products:  # noqa
                for child_techcard_product in source_parent_techcard_product.child_techcard_products:  # noqa
                    if (child_techcard_product.product_id ==
                            techcard_product.product_id):
                        updated_techcards.append(
                            source_parent_techcard_product.techcard.name
                        )
                        await cls.delete(
                            session=session,
                            id=child_techcard_product.id
                        )
        else:
            await cls.delete(id=techcard_product_id)

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def techcard_products_paginate(
            cls,
            session: SessionDep | AsyncSession,
            page: int = 1,
            page_size: int = -1,
            search_query: Optional[str] = None,
            search_fields: Optional[list] = None,
            alphabet_sort: bool = True,
            **filters: Any
    ) -> PagePaginate:
        query = select(cls.model)

        query = query.join(Product, cls.model.product_id == Product.id)

        if alphabet_sort:
            query = query.order_by(func.lower(Product.name))
        else:
            query = query.order_by(desc(func.lower(Product.name)))

        return await super().paginate(
            session=session,
            page=page,
            page_size=page_size,
            search_query=search_query,
            search_fields=search_fields,
            base_query=query,
            **filters
        )

    @classmethod
    async def get_tree(
            cls,
            session: SessionDep | AsyncSession,
            techcard_product: TechcardProduct,
            techcard_products: Optional[List[TechcardProduct]] = None
    ) -> TechcardProductNode:

        if not techcard_products:
            # Получаем все продукты техкарты
            techcard_products = (await cls.paginate(
                session=session,
                techcard_id=techcard_product.techcard_id
            )).values

        return TechcardTree.build_tree(
            requested_techcard_product=techcard_product,
            techcard_products=techcard_products
        )

    @classmethod
    @SessionManager.with_session(auto_commit=False)
    async def get_tree_dict(
            cls,
            session: SessionDep | AsyncSession,
            techcard_id: int = None,
            product_id: Optional[int] = None
    ) -> dict:

        if techcard_id:
            techcard_products = (await cls.paginate(
                session=session, techcard_id=techcard_id
            )).values
        else:
            techcard_products = (await cls.paginate(
                session=session, product_id=product_id
            )).values

            if not techcard_products:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Продукт не используется в техкартах"
                )

            techcard_id = techcard_products[0].techcard_id
            product_id = techcard_products[0].id
            techcard_products = (await cls.paginate(
                session=session, techcard_id=techcard_id
            )).values

        unique_product_ids = {tp.product_id for tp in techcard_products}

        query = select(cls.model).where(
            cls.model.product_id.in_(unique_product_ids)
        )
        all_techcard_products = (await cls.paginate(
            session=session,
            base_query=query
        )).values

        has_done = {}
        for tp in all_techcard_products:
            pid = tp.product_id
            if pid not in has_done:
                has_done[pid] = False
            if tp.techcard.status == cfg.TechcardStatuses.DONE:
                has_done[pid] = True

        product_mutable = {
            pid: not has_done.get(pid, False)
            for pid in unique_product_ids
        }

        if product_id is not None:
            target_product = next(
                (
                    tp for tp in techcard_products
                    if tp.id == product_id
                ),
                None
            )
            if target_product is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"В техкарте {techcard_products} "
                           f"не существует продукт {product_id}"
                )
        else:
            target_product = next(
                tp for tp in techcard_products if tp.parent_id is None
            )

        tree_node = await cls.get_tree(
            session=session,
            techcard_product=target_product,
            techcard_products=techcard_products
        )

        def serialize_tree(node: TechcardProductNode) -> dict:
            current_product_id = node.techcard_product.product_id
            mutable_val = product_mutable.get(current_product_id, True)
            return {
                "id": node.techcard_product.id,
                "parent_id": (
                    node.parent.techcard_product.id
                    if node.parent
                    else None
                ),
                "count": node.techcard_product.count,
                "product": node.techcard_product.product,
                "children_count": len(node.children),
                "mutable": mutable_val,
                "cost": None,
                "children": [serialize_tree(child) for child in node.children]
            }

        tree_dict = serialize_tree(tree_node)
        return tree_dict

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def _ancestor_codes_via_tree(
            cls,
            session: SessionDep | AsyncSession,
            techcard_id: int,
            parent_product_id: int
    ) -> set[int]:
        """Возвращает product_id всех узлов от корня до parent_product"""
        techcard_products = (await cls.paginate(
            session=session,
            techcard_id=techcard_id
        )).values
        # строим дерево от корня (parent=None)
        root_tp = next(
            tp for tp in techcard_products
            if tp.parent_id is None
        )
        root_node = TechcardTree.build_tree(
            requested_techcard_product=root_tp,
            techcard_products=techcard_products
        )
        # ищем первый узел с нужным product
        target = root_node.find_by_product_id(
            search_id=parent_product_id
        )
        codes = set()
        node = target
        while node:
            codes.add(node.techcard_product.product_id)
            node = node.parent
        return codes

    @classmethod
    async def _descendant_codes_via_tree(
        cls,
        session: SessionDep | AsyncSession,
        product_id: int,
        techcard_id: int
    ) -> set[int]:
        techcard_products = (await cls.paginate(
            session=session,
            techcard_id=techcard_id
        )).values

        start_tp = next(
            tp for tp in techcard_products
            if tp.product_id == product_id
        )

        start_node = TechcardTree.build_tree(
            requested_techcard_product=start_tp,
            techcard_products=techcard_products
        )

        codes: set[int] = set()
        stack = [start_node]
        while stack:
            node = stack.pop()
            codes.add(node.techcard_product.product_id)
            stack.extend(node.children)

        return codes

    @classmethod
    @SessionManager.with_session(auto_commit=True)
    async def has_cycle_via_tree(
        cls,
        session: SessionDep | AsyncSession,
        parent_tp: TechcardProduct,
        new_product_id: int,
        source_techcard_id: int,
        techcards: set,
    ) -> bool:
        techcard_ids = techcards
        descendants = await cls._descendant_codes_via_tree(
            session=session,
            product_id=new_product_id,
            techcard_id=source_techcard_id
        )
        techcard_ids.remove(source_techcard_id)
        for tc_id in techcard_ids:
            ancestors = await cls._ancestor_codes_via_tree(
                session=session,
                techcard_id=tc_id,
                parent_product_id=parent_tp.product_id
            )
            if ancestors & descendants:
                return True
        return False
