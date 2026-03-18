""" 01 сценарий для прогона тестов """
from datetime import datetime

from src.config import Config as cfg
from src.plans.dao import OrderDAO, PlanDAO
from src.products.dao import ProductDAO
from src.tasks.dao import TaskDAO
from src.supplies.dao import SupplyDAO
from src.batches.dao import BatchDAO
from src.techcards.dao import TechcardDAO, TechcardProductDAO
from src.users.dao import UsersDAO
from src.workshops.dao import WorkshopsDAO
from tests.utils import UserDataFactory


async def test_create_workshops(client, headers):
    data = {
        'name': 'Склад сырья',
        'workshop_type': 'acceptanceworkshop'
    }
    response_api = client.post('/api/workshops', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_db = (await WorkshopsDAO.paginate(name='Склад сырья')).values
    assert response_db != []
    response_db = response_db[0]
    response_json = response_api.json()
    assert response_db.id == response_json['id']
    assert response_db.name == response_json['name']
    assert response_db.workshop_type == response_json['workshop_type']
    data = {
        'name': 'Склад готовой продукции',
        'workshop_type': 'deliveryworkshop'
    }
    response_api = client.post('/api/workshops', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_db = (await WorkshopsDAO.paginate(name='Склад готовой продукции')).values
    assert response_db != []
    response_db = response_db[0]
    response_json = response_api.json()
    assert response_db.id == response_json['id']
    assert response_db.name == response_json['name']
    assert response_db.workshop_type == response_json['workshop_type']
    data = {
        'name': 'Кондитерский цех',
        'workshop_type': 'deliveryworkshop'
    }
    response_api = client.post('/api/workshops', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_db = (await WorkshopsDAO.paginate(name='Кондитерский цех')).values
    assert response_db != []
    response_db = response_db[0]
    response_json = response_api.json()
    assert response_db.id == response_json['id']
    assert response_db.name == response_json['name']


async def test_create_workshop_managers(client, headers):
    workshop_db = (await WorkshopsDAO.paginate(name='Склад сырья')).values[0]
    data = {
      "email": "kolya@kolya.ru",
      "password": "kolya",
      "fio": "Коля",
      "phone": "+71234567890",
      "workshop_ids": [workshop_db.id],
      "role": "workshopmanager"
    }
    response_api = client.post('/api/users', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_db = (await UsersDAO.paginate(email='kolya@kolya.ru')).values
    assert response_db != []
    response_db = response_db[0]
    response_json = response_api.json()
    assert response_db.id == response_json['id']
    assert response_db.role == response_json['role']
    assert response_db.workshops[0].id == response_json['workshops'][0]['id']

    workshop_db = (await WorkshopsDAO.paginate(name='Кондитерский цех')).values[0]
    data = {
        "email": "ivan@ivan.ru",
        "password": "ivan",
        "fio": "Иван",
        "phone": "+71234567890",
        "workshop_ids": [workshop_db.id],
        "role": "workshopmanager"
    }
    response_api = client.post('/api/users', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_db = (await UsersDAO.paginate(email='ivan@ivan.ru')).values
    assert response_db != []
    response_db = response_db[0]
    response_json = response_api.json()
    assert response_db.id == response_json['id']
    assert response_db.role == response_json['role']
    assert response_db.workshops[0].id == response_json['workshops'][0]['id']

    workshop_db = (await WorkshopsDAO.paginate(name='Склад готовой продукции')).values[0]
    data = {
        "email": "anatoly@anatoly.ru",
        "password": "anatoly",
        "fio": "Анатолий",
        "phone": "+71234567890",
        "workshop_ids": [workshop_db.id],
        "role": "workshopmanager"
    }
    response_api = client.post('/api/users', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_db = (await UsersDAO.paginate(email='anatoly@anatoly.ru')).values
    assert response_db != []
    response_db = response_db[0]
    response_json = response_api.json()
    assert response_db.id == response_json['id']
    assert response_db.role == response_json['role']
    assert response_db.workshops[0].id == response_json['workshops'][0]['id']


async def test_create_techcard(client, headers):
    # Техкарта
    response_api = client.post('/api/techcards', headers=headers, json={"name": "Сахарная вата"})
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    techcard_db = (await TechcardDAO.paginate(name='Сахарная вата')).values
    assert techcard_db != []
    techcard_db = techcard_db[0]
    response_json = response_api.json()
    assert techcard_db.id == response_json['id']
    assert techcard_db.status == response_json['status']
    # Продукт ингредиент
    material_workshop = (await WorkshopsDAO.paginate(name='Склад сырья')).values[0]
    data = {
      "name": "Сахар",
      "measure": "kg",
      "workshop_id": material_workshop.id
    }
    response_api = client.post('/api/products', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    sugar_db = (await ProductDAO.paginate(name='Сахар')).values
    assert sugar_db != []
    sugar_db = sugar_db[0]
    response_json = response_api.json()
    assert sugar_db.id == response_json['id']
    assert sugar_db.workshop_id == response_json['workshop']['id']
    # Продукт ингредиент
    pastry_workshop = (await WorkshopsDAO.paginate(name='Кондитерский цех')).values[0]
    data = {
        "name": "Сахарная вата",
        "measure": "ctn",
        "workshop_id": pastry_workshop.id
    }
    response_api = client.post('/api/products', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    cotton_candy_db = (await ProductDAO.paginate(name='Сахарная вата')).values
    assert cotton_candy_db != []
    cotton_candy_db = cotton_candy_db[0]
    response_json = response_api.json()
    assert cotton_candy_db.id == response_json['id']
    assert cotton_candy_db.workshop_id == response_json['workshop']['id']
    # Продукт ингредиент
    done_product_workshop = (await WorkshopsDAO.paginate(name='Склад готовой продукции')).values[0]
    data = {
        "name": "Готовая сахарная вата",
        "measure": "ctn",
        "workshop_id": done_product_workshop.id
    }
    response_api = client.post('/api/products', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    done_cotton_candy_db = (await ProductDAO.paginate(name='Готовая сахарная вата')).values
    assert done_cotton_candy_db != []
    done_cotton_candy_db = done_cotton_candy_db[0]
    response_json = response_api.json()
    assert done_cotton_candy_db.id == response_json['id']
    assert done_cotton_candy_db.workshop_id == response_json['workshop']['id']
    # Продукт техкарты
    data = {
        "parent_id": None,
        "product_id": done_cotton_candy_db.id,
        "count": 1
    }
    response_api = client.post(f'/api/techcards/{techcard_db.id}/products', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_db = (await TechcardProductDAO.paginate(techcard_id=techcard_db.id, product_id=done_cotton_candy_db.id)).values
    assert response_db != []
    response_db = response_db[0]
    response_json = response_api.json()
    assert response_db.id == response_json['id']
    assert response_json['parent_id'] is None
    assert response_db.product.id == response_json['product']['id']
    # Продукт техкарты
    data = {
        "parent_id": response_db.id,
        "product_id": cotton_candy_db.id,
        "count": 1
    }
    response_api = client.post(f'/api/techcards/{techcard_db.id}/products', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_db = (await TechcardProductDAO.paginate(techcard_id=techcard_db.id, product_id=cotton_candy_db.id)).values
    assert response_db != []
    response_db = response_db[0]
    response_json = response_api.json()
    assert response_db.id == response_json['id']
    assert response_db.parent_id == response_json['parent_id']
    assert response_db.product.id == response_json['product']['id']
    # Продукт техкарты
    data = {
        "parent_id": response_db.id,
        "product_id": sugar_db.id,
        "count": 1
    }
    response_api = client.post(f'/api/techcards/{techcard_db.id}/products', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_db = (await TechcardProductDAO.paginate(techcard_id=techcard_db.id, product_id=sugar_db.id)).values
    assert response_db != []
    response_db = response_db[0]
    response_json = response_api.json()
    assert response_db.id == response_json['id']
    assert response_db.parent_id == response_json['parent_id']
    assert response_db.product.id == response_json['product']['id']
    response_api = client.put(f'/api/techcards/{techcard_db.id}', headers=headers, json={'status': cfg.TechcardStatuses.DONE})
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'


async def test_create_order_plan(client, headers):
    techcard_db = (await TechcardDAO.paginate(name='Сахарная вата')).values[0]
    # Заказ
    data = {
        'techcard_id': techcard_db.id,
        'count': 100,
        'customer': cfg.Providers.VKUSVILL
    }
    response_api = client.post('/api/orders', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_json = response_api.json()
    order_db = (await OrderDAO.paginate(techcard_id=techcard_db.id, customer=cfg.Providers.VKUSVILL)).values
    assert order_db != []
    order_db = order_db[0]
    assert order_db.id == response_json['id']
    assert order_db.status == response_json['status']
    # План
    data = {
        'execution_date': "2024-12-28",
        'daily_plan_number': 1
    }
    response_api = client.post('/api/plans', headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_json = response_api.json()
    plan_db = await PlanDAO.get(id=response_json['id'])
    assert plan_db is not None
    # Обновление плана
    data = {
        'execution_date': "2024-12-28",
        'add_order_ids': [order_db.id]
    }
    response_api = client.put(f"/api/plans/{plan_db.id}", headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_json = response_api.json()
    response_db = await PlanDAO.get(id=response_json['id'])
    assert plan_db is not None
    assert response_db.status == response_json['status']
    assert response_db.execution_date == datetime(2024, 12, 28, 0, 0)
    # Запуск смены (перевод плана в статус work)
    response_api = client.put(f"/api/plans/{plan_db.id}", headers=headers, json={'status': 'work'})
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_json = response_api.json()
    response_db = await PlanDAO.get(id=response_json['id'])
    assert plan_db is not None
    assert response_db.status == response_json['status'] == cfg.ProductionStatuses.WORK


async def test_check_create_task(client, headers):
    response_db = (await TaskDAO.paginate()).values
    assert len(response_db) == 0
    tasks_db = []
    for resp in response_db:
        tasks_db.append({
            "product_id": resp.product_id,
            "workshop_recipient_id": resp.workshop_recipient_id,
            "count_total": resp.count_total,
            "count_shipped": resp.count_shipped,
            "count_accepted": resp.count_accepted,
            "status": resp.status
        })
    # tasks_expected = [
    #         {
    #             "product_id": 1,
    #             "workshop_recipient_id": 3,
    #             "count_total": 100.0,
    #             "count_shipped": 0.0,
    #             "count_accepted": 0.0,
    #             "status": "work"
    #         }
    #     ]
    # assert tasks_db == tasks_expected


async def test_main_logic(client, headers):
    # Создаем запас на складе сырья
    sugar_db = (await ProductDAO.paginate(name='Сахар')).values[0]
    material_workshop = (await WorkshopsDAO.paginate(name='Склад сырья')).values[0]
    pastry_workshop = (await WorkshopsDAO.paginate(name='Кондитерский цех')).values[0]
    data = {
        "product_id": sugar_db.id,
        "workshop_id": material_workshop.id,
        "count_stock": 100
    }
    response_api = client.post("api/supplies", headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_json = response_api.json()
    response_db = (await SupplyDAO.paginate(workshop_id=material_workshop.id, product_id=sugar_db.id)).values
    assert response_db != []
    response_db = response_db[0]
    assert response_db.id == response_json['id']
    # Создаем запас в кондитерском цеху
    data = {
        "product_id": sugar_db.id,
        "workshop_id": pastry_workshop.id,
        "count_stock": 100
    }
    response_api = client.post("api/supplies", headers=headers, json=data)
    assert response_api.status_code == 409, f'Запрос не прошел\n{response_api.text}'
    assert response_api.json() == {"detail": "Такой запас уже существует в данном цехе"}
    response_db = (await SupplyDAO.paginate(workshop_id=pastry_workshop.id, product_id=sugar_db.id)).values
    assert response_db != []
    # Коля отправляет 100 кг сахара в кондитерский цех
    headers_kolya = UserDataFactory.get_headers(client, "kolya@kolya.ru", "kolya")
    task = (await TaskDAO.paginate()).values[0]
    data = {
        "task_id": task.id,
        "count_sent": 100
    }
    sugar_batch_api = client.post("/api/batches", headers=headers_kolya, json=data)
    assert sugar_batch_api.status_code == 200, f'Запрос не прошел\n{sugar_batch_api.text}'
    # Иван принимает 100 кг сахара в кондитерском цеху
    batch_id = sugar_batch_api.json()['id']
    headers_ivan = UserDataFactory.get_headers(client, "ivan@ivan.ru", "ivan")
    response_api = client.put(f"/api/batches/{1}", headers=headers_ivan, json={'status': cfg.ProductionStatuses.DONE.value,
                                                                               'count_received': 100})
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_db = (await BatchDAO.get(id=batch_id))
    assert response_db is not None
    assert response_db.status == cfg.ProductionStatuses.DONE
    # Создаем запас в кондитерском цеху
    cotton_candy_db = (await ProductDAO.paginate(name='Сахарная вата')).values[0]
    done_product_workshop = (await WorkshopsDAO.paginate(name='Склад готовой продукции')).values[0]
    data = {
        "product_id": cotton_candy_db.id,
        "workshop_id": pastry_workshop.id,
        "count_stock": 100
    }
    response_api = client.post("api/supplies", headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_json = response_api.json()
    response_db = (await SupplyDAO.paginate(workshop_id=pastry_workshop.id, product_id=cotton_candy_db.id)).values
    assert response_db != []
    response_db = response_db[0]
    assert response_db.id == response_json['id']
    # Создаем запас на складе готовой продукции
    data = {
        "product_id": cotton_candy_db.id,
        "workshop_id": done_product_workshop.id,
        "count_stock": 100
    }
    response_api = client.post("api/supplies", headers=headers, json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    response_json = response_api.json()
    response_db = (await SupplyDAO.paginate(workshop_id=done_product_workshop.id, product_id=cotton_candy_db.id)).values
    assert response_db != []
    response_db = response_db[0]
    assert response_db.id == response_json['id']
    # Анатолий принимает 100 кг сахарной ваты на складе готовой продукции
    # headers_anatoly = UserDataFactory.get_headers(client, "anatoly@anatoly.ru", "anatoly")
    # response_api = client.put(f"/api/batches/{batch_id}", headers=headers_anatoly, json={'status': cfg.ProductionStatuses.DONE.value})
    # assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    # response_db = (await BatchDAO.get(id=batch_id))
    # assert response_db is not None
    # assert response_db.status == cfg.ProductionStatuses.DONE
    # # Создаем запас в кондитерском цеху
    # cotton_candy_db = (await ProductDAO.paginate(name='Сахарная вата')).values[0]
    # done_product_workshop = (await WorkshopsDAO.paginate(name='Склад готовой продукции')).values[0]
    # data = {
    #     "product_id": cotton_candy_db.id,
    #     "workshop_id": pastry_workshop.id,
    #     "count_stock": 100
    # }
    # response_api = client.post("api/supplies", headers=headers, json=data)
    # assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    # response_json = response_api.json()
    # response_db = (await SupplyDAO.paginate(workshop_id=pastry_workshop.id, product_id=cotton_candy_db.id)).values
    # assert response_db != []
    # response_db = response_db[0]
    # assert response_db.id == response_json['id']
    # # Создаем запас на складе готовой продукции
    # data = {
    #     "product_id": cotton_candy_db.id,
    #     "workshop_id": done_product_workshop.id,
    #     "count_stock": 100
    # }
    # response_api = client.post("api/supplies", headers=headers, json=data)
    # assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    # response_json = response_api.json()
    # response_db = (await SupplyDAO.paginate(workshop_id=done_product_workshop.id, product_id=cotton_candy_db.id)).values
    # assert response_db != []
    # response_db = response_db[0]
    # assert response_db.id == response_json['id']
    # # Анатолий принимает 100 кг сахарной ваты на складе готовой продукции
    # # headers_anatoly = get_headers(client, {"email": "anatoly@anatoly.ru", "password": "anatoly"})
    # # response_api = client.put(f"/api/batches/{batch_id}", headers=headers_anatoly, json={'status': cfg.ProductionStatuses.DONE.value})
    # # assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    # # response_db = (await BatchDAO.get(id=batch_id))
    # # assert response_db is not None
    # # assert response_db.status == cfg.ProductionStatuses.DONE