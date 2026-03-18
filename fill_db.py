import asyncio
import os
import subprocess
import sys
from datetime import datetime
from itertools import product

from docutils.nodes import description
from sqlalchemy import select, not_, exists
from sqlalchemy.orm import selectinload

from src.incoming_control.dao import PalletCheckTypeDAO
from src.orders.dao import OrderDAO

os.environ["ENV_FILE"] = "tests/.env"
from src.config import get_db_url, pallet_check_types
os.environ["DATABASE_URL"] = get_db_url()

from src.constants.dao import ConstantDAO
from src.supplies.dao import SupplyDAO
from src.authorization import auth
from src.users.dao import UsersDAO
from src.dao.models import (
    Product,
    Workshop,
    PalletCheckType,
    TechcardProduct,
    Order,
    DeviationDomain
)
from src.config import deviation_domains, workshops
from src.workshops.dao import WorkshopsDAO
from src.products.dao import ProductDAO, PriceHistoryDAO, LabourHourDAO
from src.inspections.dao import DeviationDomainDAO
from src.tasks.dao import TaskDAO
from src.techcards.dao import TechcardProductDAO
from src.config import cfg
from src.dao.database import async_session_maker
from sqlalchemy.exc import IntegrityError
from sqlalchemy import (
    update as sqlalchemy_update
)

def update_migrations():
    process = subprocess.Popen('alembic upgrade head', shell=True, cwd='.')
    process.communicate()

def clean():
    process = subprocess.Popen('alembic downgrade base', shell=True, cwd='.')
    process.communicate()

async def create_admin():
    password = auth.get_password_hash("Aaa123!")
    data = {
        "fio": "admin",
        "email": "aaa@aaa.ru",
        "phone": "+71234567890",
        "password": password,
        "role": "admin"
    }
    await UsersDAO.create(**data)


async def fill_labour_hours():

    workshops = (await WorkshopsDAO.paginate(
        is_splitting=True
    )).values
    workshops_dict = {
        workshop.id: workshop.child_workshops
        for workshop in workshops
    }
    workshops_ids = [workshop.id for workshop in workshops]
    query = select(Product).where(Product.workshop_id.in_(workshops_ids))
    products = (await ProductDAO.paginate(
        base_query=query
    )).values
    labour_hours = (await LabourHourDAO.paginate()).values
    labour_hour_keys = {
        (labour_hour.product_id, labour_hour.workshop_id)
        for labour_hour in labour_hours
    }
    new_labour_hours = []
    for product in products:
        for child_workshop in workshops_dict[product.workshop_id]:
            if not (product.id, child_workshop.id) in labour_hour_keys:
                new_labour_hours.append({
                    "product_id": product.id,
                    "workshop_id": child_workshop.id,
                    "labour": 0
                })
                labour_hour_keys.add((product.id, child_workshop.id))
    await LabourHourDAO.create_many(
        values_list=new_labour_hours
    )
    workshops = (await WorkshopsDAO.paginate(
        is_queue=True
    )).values
    workshops_ids = [
        workshop.id for workshop in workshops if not workshop.parent_workshop
    ]
    query = select(Product).where(Product.workshop_id.in_(workshops_ids))
    products = (await ProductDAO.paginate(
        base_query=query
    )).values
    labour_hours = (await LabourHourDAO.paginate()).values
    labour_hour_keys = {
        (labour_hour.product_id, labour_hour.workshop_id)
        for labour_hour in labour_hours
    }
    new_labour_hours = []
    for product in products:
        if not (product.id, product.workshop_id) in labour_hour_keys:
            new_labour_hours.append({
                "product_id": product.id,
                "workshop_id": child_workshop.id,
                "labour": 0
            })
            labour_hour_keys.add((product.id, child_workshop.id))
    await LabourHourDAO.create_many(
        values_list=new_labour_hours
    )


async def fill_workshops():
    for workshop in workshops:
        await WorkshopsDAO.create(**workshop)


async def fill_deviation_domains():
    for deviation_domain in deviation_domains:
        await DeviationDomainDAO.create(
            name=deviation_domain['name'],
            description=deviation_domain['description']
        )

async def print_tasks():
    async with async_session_maker() as session:
        async with session.begin():
            tasks = (await TaskDAO.paginate(session=session,
                                            workshop_cooking_id=None)).values
            for i, task in enumerate(tasks):
                print(i)
                await TaskDAO.update(
                    session=session,
                    id=task.id,
                    workshop_cooking_id=task.product.workshop_id
                )


async def put_prices():
    import pandas as pd
    file_path = "/home/konstantin/Загрузки/Закупки ИЕ.xlsx"
    async with async_session_maker() as session:
        async with session.begin():
            from sqlalchemy.future import select
            from sqlalchemy import not_, exists, select
            parents_query = select(TechcardProduct.parent_id).where(
                TechcardProduct.parent_id.is_not(None)
            ).distinct()

            parents_result = await session.execute(parents_query)
            parent_ids = {parent_id for parent_id in
                          parents_result.scalars().all()}

            # Теперь получаем все продукты техкарт, id которых не в списке родителей
            query = select(TechcardProduct).where(
                TechcardProduct.id.not_in(parent_ids) if parent_ids else True
            )


            result = await session.execute(query)
            res = result.scalars().all()
            elems = set()
            for r in res:
                elems.add(r.product_id)

            products = await ProductDAO.paginate(
                session=session,
                base_query=select(Product).where(Product.id.in_(list(elems)))
            )
            name_elems = [name_elem.name for name_elem in products.values]
            excel_file = pd.ExcelFile(file_path)
            sheet_names = excel_file.sheet_names
            all_sheet_data = {}
            for sheet_name in sheet_names:
                df = pd.read_excel(excel_file, sheet_name=sheet_name)
                rows_as_lists = df.values.tolist()
                all_sheet_data[sheet_name] = rows_as_lists
            excel_file.close()
            products = (await ProductDAO.paginate(session=session))

            # Создание словаря для быстрого поиска (точное совпадение)
            products_dict = {}
            for product in products.values:
                normalized_name = product.name.replace(' ', '').lower()
                products_dict[normalized_name] = product.id

            from Levenshtein import distance as lev_dist

            # Функция для поиска наилучшего соответствия с учетом допуска в 2 символа
            def find_best_match(item_name):
                normalized_name = item_name.replace(' ', '').lower()

                # Сначала проверяем точное совпадение
                if normalized_name in products_dict:
                    return products_dict[normalized_name]

                # Если точного совпадения нет, ищем нечеткое с допуском в 2 символа
                best_match = None
                best_distance = 3  # Устанавливаем начальное расстояние больше 2

                for db_name, product_id in products_dict.items():
                    distance = lev_dist(normalized_name, db_name)
                    if distance <= 2 and (
                            best_match is None or distance < best_distance):
                        best_match = product_id
                        best_distance = distance

                return best_match

            loss = []
            # Обработка данных из таблицы
            db_values = []
            for elem in all_sheet_data['Лист_1'][1:-1]:
                product_id = find_best_match(elem[0])

                if product_id:
                    if elem[4] > 0:
                        db_values.append({
                            "id": product_id,
                            "price": elem[4]
                        })
                    else:
                        db_values.append({
                            "id": product_id,
                            "price": elem[3]
                        })
                else:
                    loss.append(elem[0])
            ids = set([elem['id'] for elem in db_values])
            new_db_values = []
            for elem in db_values:
                if elem['id'] in ids:
                    ids.remove(elem['id'])
                    new_db_values.append(elem)


async def scripts():
    instance = Workshop(**{"name": "Рыбный", "workshop_type": "intermediateworkshop", "parent_id": 4})
    options = []
    query = (
        sqlalchemy_update(Workshop)
        .where(Workshop.id == 1)
        .values(**{"name": "Склад2"})
        .returning(Workshop)
        .options(*options)
    )
    try:
        async with async_session_maker() as session:
            result = await session.execute(query)
            session.add(instance)
            await session.flush()
            result = await session.execute(query)
            value = result.scalar_one()
            result = await session.execute(query)
            updated = result.scalars().all()
    except IntegrityError as e:
        error_msg = str(e)

    from sqlalchemy import select, func
    query = select(Product).order_by(func.lower(Product.name))
    products = (await ProductDAO.paginate(base_query=query)).values


async def fill_scripts():

    # удаление задач на складе сырья
    tasks = (await TaskDAO.paginate()).values
    for task in tasks:
        if task.product.workshop.workshop_type == cfg.WorkshopType.ACCEPTANCEWORKSHOP:
            await TaskDAO.delete(id=task.id)
        if task.plan_id is None:
            print("hi")

    # лобавление запасов по техкартам
    techcard_products = (await TechcardProductDAO.paginate()).values
    for techcard_product in techcard_products:
        if techcard_product.techcard.status == cfg.TechcardStatuses.DONE:
            if techcard_product.parent_techcard_product and techcard_product.parent_techcard_product.product.workshop_id in [4, 16, 17, 18]:
                supplies = (await SupplyDAO.paginate(
                    product_id=techcard_product.product.id,
                    workshop_id=techcard_product.parent_techcard_product.product.workshop_id
                )).values
                if supplies:
                    await SupplyDAO.update(
                        id=supplies[0].id,
                        count_stock=20000
                    )
                else:
                    await SupplyDAO.create(
                        count_stock=20000,
                        product_id=techcard_product.product.id,
                        workshop_id=techcard_product.parent_techcard_product.product.workshop_id
                    )


async def fill_pallet_check_types():
    await PalletCheckTypeDAO.create_many(values_list=pallet_check_types)


async def clear_price():
    list_ids = [642, 1158, 1035, 779, 268, 401, 276, 404, 792, 793, 1050, 155,
                926, 420, 934, 810, 1067, 171, 1069, 427, 944, 306, 1075, 564,
                442, 1086, 706, 963, 964, 1093, 838, 326, 969, 970, 1102, 1103,
                1104, 721, 343, 353, 741, 366, 885, 630, 761, 508, 894]

    values_to_update = []
    for product_id in list_ids:
        value = {
            'id': product_id,
            'price': 0
        }
        values_to_update.append(value)

    if values_to_update:
        await ProductDAO.update_many(values_list=values_to_update)


async def get_price():
    list_ids = [642, 1158, 1035, 779, 268, 401, 276, 404, 792, 793, 1050, 155,
                926, 420, 934, 810, 1067, 171, 1069, 427, 944, 306, 1075, 564,
                442, 1086, 706, 963, 964, 1093, 838, 326, 969, 970, 1102, 1103,
                1104, 721, 343, 353, 741, 366, 885, 630, 761, 508, 894]
    for product_id in list_ids:
        product = await ProductDAO.get(id=product_id)
        print(product.price)


async def get_report():
    query = select(Order).where(Order.plan_id.in_([171]))
    orders = (await OrderDAO.paginate(base_query=query)).values
    techcards_dict = {}
    for order in orders:
        if order.techcard_id:
            if order.techcard_id in techcards_dict:
                techcards_dict[order.techcard_id] += order.count
            else:
                techcards_dict[order.techcard_id] = order.count
    async with async_session_maker() as session:
        product_dict = {}
        for techcard_id, t_count in techcards_dict.items():
            query = (
                select(TechcardProduct)
                .where(
                    TechcardProduct.techcard_id == techcard_id,
                    ~exists().where(
                        TechcardProduct.parent_id == TechcardProduct.id)
                )
            ).options(selectinload(TechcardProduct.product).selectinload(Product.workshop))
            tps = (await session.execute(query)).scalars().all()
            tps = [tp for tp in tps if tp.product.workshop_id == 2]
            for tp in tps:
                if tp.product.name in product_dict:
                    product_dict[tp.product.name][0] += tp.count * t_count
                else:
                    product_dict[tp.product.name] = [tp.count * t_count, tp.product.measure]
    ingredients_data = []
    for ingredient, quantity in product_dict.items():
        ingredients_data.append({
            'Ингредиент': ingredient,
            'Количество': round(quantity[0], 3),
            'Ед. измерения': 'кг' if quantity[1] == 'kg' else 'л'
        })
    import pandas as pd
    df = pd.DataFrame(ingredients_data)
    df = df.sort_values('Ингредиент')
    df.to_excel('Отчет-16-4.xlsx', index=False, sheet_name='Ингредиенты')


async def get_task_report():
    query = select(Order).where(Order.plan_id.in_([189]))
    orders = (await OrderDAO.paginate(base_query=query)).values
    techcards_dict = {}
    for order in orders:
        if order.techcard_id:
            if order.techcard_id in techcards_dict:
                techcards_dict[order.techcard_id] += order.count
            else:
                techcards_dict[order.techcard_id] = order.count
    async with async_session_maker() as session:
        product_dict = {}
        for techcard_id, t_count in techcards_dict.items():
            print(techcard_id)
            query = (
                select(TechcardProduct)
                .where(
                    TechcardProduct.techcard_id == techcard_id,
                    ~exists().where(
                        TechcardProduct.parent_id == TechcardProduct.id)
                )
            ).options(
                selectinload(TechcardProduct.product).selectinload(Product.workshop),
                selectinload(TechcardProduct.parent_techcard_product).selectinload(TechcardProduct.product).selectinload(Product.workshop)
            )
            tps = await session.execute(query)
            tps = tps.scalars().all()
            tps = [tp for tp in tps if tp.product.workshop_id == 2]
            for tp in tps:
                try:
                    t_key = (tp.product.name, tp.parent_techcard_product.product.workshop.name)
                except:
                    print(t_key)
                if t_key in product_dict:
                    product_dict[t_key][0] += tp.count * t_count
                else:
                    product_dict[t_key] = [tp.count * t_count, tp.product.measure]
    ingredients_data = []
    for (ingredient, workshop), quantity in product_dict.items():
        ingredients_data.append({
            'Ингредиент': ingredient,
            'Цех назначения': workshop,
            'Цех отправки': 'Склад сырья',
            'Количество': round(quantity[0], 3),
            'Ед. измерения': 'кг' if quantity[1] == 'kg' else 'л'
        })
    import pandas as pd
    df = pd.DataFrame(ingredients_data)
    df = df.sort_values('Ингредиент')
    df.to_excel('Отчет-задачи-18-4.xlsx', index=False, sheet_name='Задачи')


async def put_new_prices():
    products = (await ProductDAO.paginate()).values
    print(f'Len of products: {len(products)}')
    values_to_create = []
    for product in products:
        if product.price:
            value = {
                'user_id': 1,
                'modifier_date': datetime.now().replace(microsecond=0),
                'product_id': product.id,
                'price_value': product.price
            }
            values_to_create.append(value)

    if values_to_create:
        await PriceHistoryDAO.create_many(values_list=values_to_create)

async def recreate_plan(plan_id: int):
    import json
    orders = (await OrderDAO.paginate(plan_id=plan_id)).values
    res_orders = []
    for order in orders:
        res_orders.append({
            "plan_id": order.plan_id,
            "techcard_id": order.techcard_id,
            "product_id": order.product_id,
            "count": order.count,
            "customer": order.customer,
            "distributions": [
                {
                    "name": distr.name,
                    "shipment_date": str(distr.shipment_date),
                    "count": distr.count
                }
                for distr in order.distributions
            ]
        })
    with open("/home/konstantin/Desktop/Pirojki/food-automate-backend/data.json", 'w', encoding='utf-8') as f:
        json.dump(res_orders, f, ensure_ascii=False)
    with open("/home/konstantin/Desktop/Pirojki/food-automate-backend/data.json", 'r', encoding='utf-8') as f:
        my_dict = json.load(f)
    for elem in my_dict:
        elem['plan_id'] = plan_id
        await OrderDAO.create(
            creator_id=1,
            modifier_id=1,
            **elem
        )


async def recreate_batch(plan_id: int):
    from src.batches.dao import BatchDAO
    from src.batches.schemas import BatchRequest
    import pandas as pd
    df = pd.read_csv("plan_batch.csv")
    for elem in df.values:
        tasks = (await TaskDAO.paginate(
            plan_id=plan_id,
            product_id=elem[1],
            workshop_recipient_id=elem[3]
        )).values
        await BatchDAO.create_batch(
            sender_id=1,
            batch_data=BatchRequest(
                count_sent=elem[10],
                task_id=tasks[0].id
            )
        )


# if __name__ == "__main__":
#     asyncio.run(put_new_prices())


if __name__ == "__main__":
    asyncio.run(recreate_batch(plan_id=265))
    command = sys.argv[1]
    if command == "fill_workshops":
        asyncio.run(fill_workshops())
    elif command == "fill_deviation_domains":
        asyncio.run(fill_deviation_domains())
    elif command == "create_admin":
        asyncio.run(create_admin())
    elif command == "update_migrations":
        update_migrations()
    elif command == "clean":
        clean()
    elif command == "test_scripts":
        asyncio.run(scripts())
    elif command == "fill_scripts":
        asyncio.run(fill_scripts())
    elif command == "fill_pallet_check_types":
        asyncio.run(fill_pallet_check_types())
    else:
        print("Неизвестная команда. Используйте 'init' или 'create-admin'")
        sys.exit(1)
