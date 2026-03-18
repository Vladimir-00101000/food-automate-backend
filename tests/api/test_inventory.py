from datetime import datetime

from src.inventory.dao import (InventoryDAO, InventoryStatusDAO,
                               InventoryHistoryDAO)
from src.supplies.dao import SupplyDAO
from tests.utils import (WorkshopDataFactory, ProductDataFactory,
                         SupplyDataFactory, InventoryDataFactory)
from src.config import cfg


async def test_create_inventory(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop(name='Кондитерский цех')
    await ProductDataFactory.create_product(name='Пирожок с мясом', workshop_id=workshop_1.id, code='МН-0001')
    workshop_2 = await WorkshopDataFactory.create_workshop(name='Цех выпечки')
    await ProductDataFactory.create_product(name='Пирожок с вишней', workshop_id=workshop_2.id, code='МН-0002')
    await ProductDataFactory.create_product(name='Сахарная вата', workshop_id=workshop_1.id, code='МН-0003')

    data = {
        "date": "2025-05-08"
    }
    api_response = client.post('/api/inventory', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_inventory = await InventoryDAO.get(id=api_response.json()['id'])
    db_inventory_statuses = (await InventoryStatusDAO.paginate()).values
    assert len(api_response.json()['inventory_statuses']) == len(db_inventory.inventory_statuses) == len(db_inventory.inventory_statuses) == 2
    assert api_response.json()['date'] == data['date'] + 'T00:00:00'
    assert api_response.json()['inventory_statuses'][0]['id'] == db_inventory_statuses[0].id == db_inventory.inventory_statuses[0].id
    assert api_response.json()['inventory_statuses'][0]['status'] == db_inventory_statuses[0].status == cfg.InventoryStatuses.PLANNED.value == db_inventory.inventory_statuses[0].status
    assert api_response.json()['inventory_statuses'][0]['workshop']['id'] == db_inventory_statuses[0].workshop.id == workshop_1.id == db_inventory.inventory_statuses[0].workshop.id
    assert api_response.json()['inventory_statuses'][1]['id'] == db_inventory_statuses[1].id == db_inventory.inventory_statuses[1].id
    assert api_response.json()['inventory_statuses'][1]['status'] == db_inventory_statuses[1].status == cfg.InventoryStatuses.PLANNED.value == db_inventory.inventory_statuses[1].status
    assert api_response.json()['inventory_statuses'][1]['workshop']['id'] == db_inventory_statuses[1].workshop.id == workshop_2.id == db_inventory.inventory_statuses[1].workshop.id

    api_response = client.post('/api/inventory', headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Инвентаризация с такой датой уже существует'


async def test_take_inventory(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop('test_workshop_1')
    workshop_2 = await WorkshopDataFactory.create_workshop('test_workshop_2')
    workshop_3 = await WorkshopDataFactory.create_workshop('Кухня')
    product_1 = await ProductDataFactory.create_product(name='Пирожок с мясом', workshop_id=workshop_3.id, code='МН-0001')
    product_2 = await ProductDataFactory.create_product(name='Пирожок с вишней', workshop_id=workshop_3.id, code='МН-0002')
    product_3 = await ProductDataFactory.create_product(name='Сахарная вата', workshop_id=workshop_3.id, code='МН-0003')
    supply_1 = await SupplyDataFactory.create_supply(product_1.id, workshop_1.id)
    supply_2 = await SupplyDataFactory.create_supply(product_2.id, workshop_1.id)
    supply_3 = await SupplyDataFactory.create_supply(product_3.id, workshop_2.id)
    inventory = await InventoryDataFactory.create_inventory()

    # Проверяем начальные статусы инвентаризации
    workshop1_status = (await InventoryStatusDAO.paginate(inventory_id=inventory.id, workshop_id=workshop_1.id)).values
    workshop2_status = (await InventoryStatusDAO.paginate(inventory_id=inventory.id, workshop_id=workshop_2.id)).values
    assert workshop1_status[0].status == cfg.InventoryStatuses.PLANNED.value
    assert workshop2_status[0].status == cfg.InventoryStatuses.PLANNED.value

    # Сценарий 1: Обновление только существующих продуктов ("те же")
    data = {
        "workshop_id": workshop_1.id,
        "products": [
            {
                "product_id": product_1.id,
                "count": 50
            },
            {
                "product_id": product_2.id,
                "count": 40
            }
        ]
    }
    api_response = client.post(f'/api/inventory/{inventory.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_inventory_history = (await InventoryHistoryDAO.paginate()).values
    assert len(db_inventory_history) == len(data['products'])
    assert db_inventory_history[0].workshop_id == data['workshop_id']
    assert db_inventory_history[0].product.id == data['products'][0]['product_id']
    assert db_inventory_history[0].count == data['products'][0]['count']
    assert db_inventory_history[1].workshop_id == data['workshop_id']
    assert db_inventory_history[1].product.id == data['products'][1]['product_id']
    assert db_inventory_history[1].count == data['products'][1]['count']

    # Проверяем, что статус изменился на CONDUCTED для workshop_1
    workshop1_status = (await InventoryStatusDAO.paginate(inventory_id=inventory.id, workshop_id=workshop_1.id)).values
    assert workshop1_status[0].status == cfg.InventoryStatuses.CONDUCTED.value

    # Проверяем, что запасы обновились
    supplies = (await SupplyDAO.paginate(workshop_id=workshop_1.id)).values
    supply_map = {supply.product_id: supply for supply in supplies}
    assert len(supply_map) == 2
    assert supply_map[product_1.id].count_stock == 50
    assert supply_map[product_2.id].count_stock == 40

    # Сценарий 2: Добавление только новых продуктов ("новые")
    product_4 = await ProductDataFactory.create_product(name='Эклер', workshop_id=workshop_3.id, code='МН-0004')

    data = {
        "workshop_id": workshop_2.id,
        "products": [
            {
                "product_id": product_4.id,
                "count": 25
            }
        ]
    }
    api_response = client.post(f'/api/inventory/{inventory.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    # Проверяем, что статус изменился на CONDUCTED для workshop_2
    workshop2_status = (
        await InventoryStatusDAO.paginate(inventory_id=inventory.id, workshop_id=workshop_2.id)).values
    assert workshop2_status[0].status == cfg.InventoryStatuses.CONDUCTED.value

    # Проверяем, что запасы обновились
    supplies = (await SupplyDAO.paginate(workshop_id=workshop_2.id)).values
    supply_map = {supply.product_id: supply for supply in supplies}
    assert len(supply_map) == 1
    assert product_4.id in supply_map  # Новый продукт добавлен
    assert supply_map[product_4.id].count_stock == 25

    # Создаем новую инвентаризацию для проверки сценария 3
    inventory2 = await InventoryDataFactory.create_inventory(datetime(2025, 5, 9))

    # Сценарий 3: Комбинация обновления существующих и добавления новых продуктов ("те же + новые")
    product_5 = await ProductDataFactory.create_product(name='Круассан', workshop_id=workshop_3.id, code='МН-0005')

    data = {
        "workshop_id": workshop_1.id,
        "products": [
            {
                "product_id": product_1.id,
                "count": 60  # Обновляем существующий продукт
            },
            {
                "product_id": product_5.id,
                "count": 35  # Добавляем новый продукт
            }
        ]
    }
    api_response = client.post(f'/api/inventory/{inventory2.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    # Проверяем, что запасы обновились - product_1 обновлен, product_2 не изменился, product_5 добавлен
    supplies = (await SupplyDAO.paginate(workshop_id=workshop_1.id)).values
    supply_map = {supply.product_id: supply for supply in supplies}
    assert len(supply_map) == 2
    assert product_1.id in supply_map
    assert supply_map[product_1.id].count_stock == 60  # Обновлен
    assert product_5.id in supply_map  # Добавлен
    assert supply_map[product_5.id].count_stock == 35

    # Проверяем несуществующий цех
    data = {
        "workshop_id": 9999,  # Несуществующий цех
        "products": [
            {
                "product_id": product_1.id,
                "count": 50
            }
        ]
    }
    api_response = client.post(f'/api/inventory/{inventory2.id}', headers=headers, json=data)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Цех не существует'

    data = {
        "workshop_id": workshop_1.id,
        "products": [
            {
                "product_id": product_1.id,
                "count": 60  # Еще раз обновляем существующий продукт
            }
        ]
    }
    api_response = client.post(f'/api/inventory/{inventory2.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    supplies = (await SupplyDAO.paginate(workshop_id=workshop_1.id)).values
    supply_map = {supply.product_id: supply for supply in supplies}
    assert len(supply_map) == 2

    api_response = client.get(f'/api/inventory/{inventory.id}/history', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 5

    api_response = client.get(f'/api/inventory/{inventory.id}/history?workshop_id=1', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 4

    api_response = client.get(f'/api/inventory/{inventory.id}/history?workshop_id=2', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1


async def test_get_inventories(client, headers):
    await WorkshopDataFactory.create_workshops()
    inventory_1 = await InventoryDataFactory.create_inventory(datetime(2025, 5, 8))
    inventory_2 = await InventoryDataFactory.create_inventory(datetime(2025, 5, 7))
    inventory_3 = await InventoryDataFactory.create_inventory(datetime(2025, 5, 6))

    api_response = client.get('/api/inventory', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = (await InventoryDAO.paginate()).values
    assert len(api_response.json()['values']) == len(db_response) == 3
    assert api_response.json()['values'][0]['id'] == db_response[0].id == inventory_1.id
    assert api_response.json()['values'][1]['id'] == db_response[1].id == inventory_2.id
    assert api_response.json()['values'][2]['id'] == db_response[2].id == inventory_3.id

    api_response = client.get('/api/inventory?date=2025-05-08', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1
    assert api_response.json()['values'][0]['id'] == db_response[0].id == inventory_1.id

    api_response = client.get('/api/inventory?date=2025-05-09', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 0


async def test_get_inventory(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop('test_workshop_1')
    workshop_2 = await WorkshopDataFactory.create_workshop('test_workshop_2')
    inventory_1 = await InventoryDataFactory.create_inventory(datetime(2025, 5, 8))

    api_response = client.get(f'/api/inventory/{inventory_1.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_inventory = await InventoryDAO.get(id=inventory_1.id)
    db_inventory_statuses = (await InventoryStatusDAO.paginate()).values
    assert len(api_response.json()['inventory_statuses']) == len(db_inventory.inventory_statuses) == len(db_inventory.inventory_statuses) == 2
    assert api_response.json()['date'] == '2025-05-08T00:00:00'
    assert api_response.json()['inventory_statuses'][0]['id'] == db_inventory_statuses[0].id == db_inventory.inventory_statuses[0].id == inventory_1.inventory_statuses[0].id
    assert api_response.json()['inventory_statuses'][0]['status'] == db_inventory_statuses[0].status == cfg.InventoryStatuses.PLANNED.value == db_inventory.inventory_statuses[0].status == inventory_1.inventory_statuses[0].status
    assert api_response.json()['inventory_statuses'][0]['workshop']['id'] == db_inventory_statuses[0].workshop.id == workshop_1.id == db_inventory.inventory_statuses[0].workshop.id == inventory_1.inventory_statuses[0].workshop.id
    assert api_response.json()['inventory_statuses'][1]['id'] == db_inventory_statuses[1].id == db_inventory.inventory_statuses[1].id == inventory_1.inventory_statuses[1].id
    assert api_response.json()['inventory_statuses'][1]['status'] == db_inventory_statuses[1].status == cfg.InventoryStatuses.PLANNED.value == db_inventory.inventory_statuses[1].status == inventory_1.inventory_statuses[1].status
    assert api_response.json()['inventory_statuses'][1]['workshop']['id'] == db_inventory_statuses[1].workshop.id == workshop_2.id == db_inventory.inventory_statuses[1].workshop.id == inventory_1.inventory_statuses[1].workshop.id

    api_response = client.get(f'/api/inventory/f9ed933e-bdcd-49fd-9af9-86e1c90f07d9', headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Инвентаризация не существует'


async def test_update_inventory(client, headers):
    await WorkshopDataFactory.create_workshops()
    inventory_1 = await InventoryDataFactory.create_inventory(datetime(2025, 5, 8))
    inventory_2 = await InventoryDataFactory.create_inventory(datetime(2025, 5, 7))

    data = {
        'date': '2025-05-10'
    }
    api_response = client.put(f'/api/inventory/{inventory_1.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await InventoryDAO.get(id=inventory_1.id)
    assert api_response.json()['date'] == data['date'] + 'T00:00:00' == datetime.strftime(db_response.date, '%Y-%m-%dT00:00:00')  # noqa

    api_response = client.put(f'/api/inventory/{inventory_2.id}', headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Инвентаризация с такой датой уже существует'


async def test_delete_inventory(client, headers):
    await WorkshopDataFactory.create_workshop('test_workshop_1')
    await WorkshopDataFactory.create_workshop('test_workshop_2')
    inventory_1 = await InventoryDataFactory.create_inventory(datetime(2025, 5, 8))

    api_response = client.delete(f'/api/inventory/{inventory_1.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['date'] == '2025-05-08T00:00:00'
    db_inventory = (await InventoryDAO.paginate()).values
    assert len(db_inventory) == 0
    db_inventory_statuses = (await InventoryStatusDAO.paginate()).values
    assert len(db_inventory_statuses) == 0

    api_response = client.delete(f'/api/inventory/{inventory_1.id}', headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Инвентаризация не существует'
