from src.products.dao import ProductDAO
from src.supplies.dao import SupplyDAO
from src.config import Config as cfg
from tests.utils import WorkshopDataFactory, ProductDataFactory, \
    SupplyDataFactory, UserDataFactory, AuthDataFactory, TaskDataFactory


async def test_create_supply(client, headers):
    workshop = await WorkshopDataFactory.create_workshop(name='Кондитерский цех')
    product = await ProductDataFactory.create_product(name='Мука', workshop_id=workshop.id)

    # test create correct supply
    data = {
      "product_id": product.id,
      "workshop_id": workshop.id,
      "count_stock": 30,
      "price": 100
    }
    api_response = client.post("/api/supplies", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = (await SupplyDAO.paginate(product_id=product.id, workshop_id=workshop.id)).values[0]
    assert api_response.json()['id'] == db_response.id
    assert api_response.json()['workshop_id'] == db_response.workshop_id == data['workshop_id']
    assert api_response.json()['count_stock'] == db_response.count_stock == data['count_stock']
    assert api_response.json()['product']['id'] == db_response.product_id == data['product_id']
    assert api_response.json()['product']['name'] == product.name
    assert api_response.json()['product']['workshop']['name'] == workshop.name

    # test create correct supply again
    api_response = client.post("/api/supplies", headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Такой запас уже существует в данном цехе'
    db_response = (await SupplyDAO.paginate(product_id=product.id, workshop_id=workshop.id)).values
    assert len(db_response) == 1

    # test create supply with incorrect type workshop
    new_workshop = await WorkshopDataFactory.create_workshop(workshop_type=cfg.WorkshopType.INTERMEDIATEWORKSHOP)
    new_product = await ProductDataFactory.create_product(name='Тесто', workshop_id=new_workshop.id, code='МН-0002')
    data['product_id'] = new_product.id
    api_response = client.post("/api/supplies", headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == "Цену можно указывать только на продукты из складов приемки"

    # test create supply with incorrect product
    data['product_id'] = 10
    api_response = client.post("/api/supplies", headers=headers, json=data)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Продукт не существует'

    # test create supply with incorrect workshop
    data['product_id'] = product.id
    data['workshop_id'] = 10
    api_response = client.post("/api/supplies", headers=headers, json=data)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Цех не существует'


async def test_get_supplies(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop(name='Кондитерский цех')
    product_1 = await ProductDataFactory.create_product(name='Пирожок с мясом', workshop_id=workshop_1.id, code='МН-0001')
    workshop_2 = await WorkshopDataFactory.create_workshop(name='Цех выпечки')
    product_2 = await ProductDataFactory.create_product(name='Пирожок с вишней', workshop_id=workshop_2.id, code='МН-0002')
    product_3 = await ProductDataFactory.create_product(name='Сахарная вата', workshop_id=workshop_1.id, code='МН-0003')

    supply_1 = await SupplyDataFactory.create_supply(product_1.id, workshop_1.id)
    supply_2 = await SupplyDataFactory.create_supply(product_2.id, workshop_2.id)
    supply_3 = await SupplyDataFactory.create_supply(product_3.id, workshop_1.id)

    # test get supplies
    api_response = client.get('/api/supplies', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = (await SupplyDAO.paginate()).values
    assert len(api_response.json()['values']) == len(db_response)
    assert api_response.json()['values'][1]['id'] == supply_1.id
    assert api_response.json()['values'][1]['product']['id'] == product_1.id
    assert api_response.json()['values'][0]['id'] == supply_2.id
    assert api_response.json()['values'][0]['product']['id'] == product_2.id
    assert api_response.json()['values'][2]['id'] == supply_3.id
    assert api_response.json()['values'][2]['product']['id'] == product_3.id

    # test get supplies with query
    api_response = client.get('/api/supplies?query=пирожок', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 2
    assert api_response.json()['values'][1]['id'] == supply_1.id
    assert api_response.json()['values'][0]['id'] == supply_2.id

    # test get supplies with workshop_id
    api_response = client.get('/api/supplies?workshop_id=1', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 2
    assert api_response.json()['values'][0]['id'] == supply_1.id
    assert api_response.json()['values'][1]['id'] == supply_3.id


async def test_update_supply(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop(name='Кондитерский цех')
    product_1 = await ProductDataFactory.create_product(name='Пирожок с мясом', workshop_id=workshop_1.id, code='МН-0001')
    supply_1 = await SupplyDataFactory.create_supply(product_1.id, workshop_1.id)

    # test supply update increase count stock
    data = {
      "add_count_stock": 100,
      "price": 50
    }
    api_response = client.put(f"/api/supplies/{supply_1.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response_increase = await SupplyDAO.get(id=supply_1.id)
    assert api_response.json()['count_stock'] == db_response_increase.count_stock == supply_1.count_stock + data['add_count_stock']

    # test supply update decrease count stock
    data = {
        "subtract_count_stock": 100
    }
    api_response_decrease = client.put(f"/api/supplies/{supply_1.id}", headers=headers, json=data)
    assert api_response_decrease.status_code == 200, f'Запрос не прошел\n{api_response_decrease.text}'
    db_response_decrease = await SupplyDAO.get(id=supply_1.id)
    assert api_response_decrease.json()['count_stock'] == db_response_decrease.count_stock == db_response_increase.count_stock - data['subtract_count_stock']

    # test supply update price with decrease count stock
    data = {
        "subtract_count_stock": 100,
        "price": 5000
    }
    api_response = client.put(f"/api/supplies/{supply_1.id}", headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Цену можно указывать только при принятии запасов'
    db_response = await ProductDAO.get(id=product_1.id)
    assert api_response_decrease.json()['product']['price'] == round(db_response.price, 2)


async def test_update_supply_material(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop(name='Кондитерский цех')
    product_1 = await ProductDataFactory.create_product(name='Пирожок с мясом', workshop_id=workshop_1.id, code='МН-0001')

    # test update_supply_material create
    data = {
        "product_id": product_1.id,
        "workshop_id": workshop_1.id,
        "price": 120,
        "count": 20,
        "vat": 20
    }
    api_response_create = client.put('/api/supplies/material', headers=headers, json=data)
    assert api_response_create.status_code == 200, f'Запрос не прошел\n{api_response_create.text}'
    db_response_supply = await SupplyDAO.get(id=api_response_create.json()['id'])
    assert db_response_supply is not None
    assert api_response_create.json()['product']['id'] == product_1.id
    db_response_product = await ProductDAO.get(id=product_1.id)
    assert api_response_create.json()['product']['price'] == 5 == db_response_product.price
    assert api_response_create.json()['workshop']['id'] == workshop_1.id

    # test update_supply_material update
    data['count'] = 100
    api_response_update = client.put('/api/supplies/material', headers=headers, json=data)
    assert api_response_update.status_code == 200, f'Запрос не прошел\n{api_response_update.text}'
    db_response_supply = await SupplyDAO.get(id=api_response_update.json()['id'])
    assert api_response_update.json()['id'] == db_response_supply.id
    assert api_response_update.json()['count_stock'] == db_response_supply.count_stock == api_response_create.json()['count_stock'] + data['count']


async def test_update_supply_shipment(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop(name='Кондитерский цех')
    product_1 = await ProductDataFactory.create_product(name='Пирожок с мясом', workshop_id=workshop_1.id, code='МН-0001')
    supply_1 = await SupplyDataFactory.create_supply(product_1.id, workshop_1.id)

    # test update_supply_shipment decrease more than exist
    data = {
      "product_id": product_1.id,
      "workshop_id": workshop_1.id,
      "count": 100
    }
    api_response = client.put('/api/supplies/shipment', headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Недостаточно готовой продукции'

    # test update_supply_shipment
    data['count'] = 10
    api_response = client.put('/api/supplies/shipment', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await SupplyDAO.get(id=supply_1.id)
    assert api_response.json()['id'] == db_response.id
    assert api_response.json()['count_stock'] == db_response.count_stock == supply_1.count_stock - data['count']

    # test update_supply_shipment not exist supply
    data['product_id'] = 10
    api_response = client.put('/api/supplies/shipment', headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Готовая продукция не существует'


async def test_update_supply_shipment_by_id(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop(name='Кондитерский цех')
    product_1 = await ProductDataFactory.create_product(name='Пирожок с мясом', workshop_id=workshop_1.id, code='МН-0001')
    supply_1 = await SupplyDataFactory.create_supply(product_1.id, workshop_1.id)

    # test update_supply_shipment decrease more than exist
    data = {
      "count": 100
    }
    api_response = client.put(f'/api/supplies/shipment/{supply_1.id}', headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Недостаточно готовой продукции'

    # test update_supply_shipment
    data['count'] = 10
    api_response = client.put(f'/api/supplies/shipment/{supply_1.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await SupplyDAO.get(id=supply_1.id)
    assert api_response.json()['id'] == db_response.id
    assert api_response.json()['count_stock'] == db_response.count_stock == supply_1.count_stock - data['count']

    # test update_supply_shipment not exist supply
    api_response = client.put(f'/api/supplies/shipment/{supply_1.id}0', headers=headers, json=data)
    assert api_response.status_code == 404, 'Неправильный код ошибки'


async def test_update_supply_by_workshop_manager(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop(name='Кондитерский цех')
    product_1 = await ProductDataFactory.create_product(name='Пирожок с мясом', workshop_id=workshop_1.id, code='МН-0001')
    supply_1 = await SupplyDataFactory.create_supply(product_1.id, workshop_1.id)
    await UserDataFactory.create_workshop_manager(workshop_ids=[workshop_1.id])
    wm_headers = await AuthDataFactory.get_headers(client, email='workshopmanager@workshopmanager.ru', password='workshopmanager')

    # test increase supply count by workshop manager
    data = {
      "add_count_stock": 100
    }
    api_response = client.put(f'/api/supplies/{supply_1.id}', headers=wm_headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await SupplyDAO.get(id=supply_1.id)
    assert api_response.json()['count_stock'] == db_response.count_stock == supply_1.count_stock + data['add_count_stock']

    # test decrease supply count by workshop manager
    data = {
        "subtract_count_stock": 100
    }
    api_response = client.put(f'/api/supplies/{supply_1.id}', headers=wm_headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await SupplyDAO.get(id=supply_1.id)
    assert api_response.json()['count_stock'] == db_response.count_stock == supply_1.count_stock

    # test update supply count and price by workshop manager
    data = {
        "price": 50,
        "count": 100
    }
    api_response = client.put(f'/api/supplies/{supply_1.id}', headers=wm_headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await SupplyDAO.get(id=supply_1.id)
    assert api_response.json()['count_stock'] == db_response.count_stock == data['count']
    assert round(api_response.json()['product']['price'], 1) == round(db_response.product.price, 1)


async def test_delete_supply(client, headers):
    # Создаем необходимые объекты: цех, продукт и запас
    workshop = await WorkshopDataFactory.create_workshop(name='Тестовый цех')
    product = await ProductDataFactory.create_product(
        name='Тестовый продукт',
        workshop_id=workshop.id,
        code='TST-0001'
    )
    supply = await SupplyDataFactory.create_supply(product.id, workshop.id)

    # Удаляем существующий запас
    response = client.delete(f"/api/supplies/{supply.id}", headers=headers)
    assert response.status_code == 200, f"Запрос не прошел:\n{response.text}"

    # Проверяем, что ответ содержит данные удаляемого запаса (например, идентификатор)
    resp_data = response.json()
    assert resp_data[
               'id'] == supply.id, "Идентификатор удаленного запаса не совпадает с ожидаемым"

    # Убедимся, что запас больше не существует в базе данных
    try:
        # Если метод get возвращает None вместо выброса HTTPException,
        # то проверим иное условие, адаптируя логику под ваш проект.
        deleted_supply = await SupplyDAO.get(id=supply.id)
        assert deleted_supply is None, "Запас найден в БД после удаления"
    except Exception as e:
        # Если выбрасывается исключение, проверяем, что код ошибки 404
        assert e.status_code == 404, f"Ожидаемый статус 404, получен {e.status_code}"

    # Попытка удалить несуществующий запас должна вернуть ошибку 404
    response_nonexistent = client.delete(f"/api/supplies/{supply.id}",
                                         headers=headers)
    assert response_nonexistent.status_code == 404, "Неправильный код ошибки при удалении несуществующего запаса"
    assert response_nonexistent.json()[
               'detail'] == "Запас не существует", "Неверное сообщение об ошибке при удалении несуществующего запаса"


async def test_supplies_paginate_sorting(client, headers):
    # Создаём цех
    workshop = await WorkshopDataFactory.create_workshop(name="Тестовый цех")

    # Создаём продукты с уникальными кодами
    product_alpha = await ProductDataFactory.create_product(
        name="Альфа", workshop_id=workshop.id, code="ALPHA-001"
    )
    product_beta = await ProductDataFactory.create_product(
        name="Бета", workshop_id=workshop.id, code="BETA-001"
    )
    product_gamma = await ProductDataFactory.create_product(
        name="Гамма", workshop_id=workshop.id, code="GAMMA-001"
    )
    product_vega = await ProductDataFactory.create_product(
        name="Вега", workshop_id=workshop.id, code="VEGA-001"
    )

    # Создаём запасы:
    # Группа 0: Запас с count_expected > 0, продукт "Бета"
    supply_expected = await SupplyDataFactory.create_supply(
        product_id=product_beta.id,
        workshop_id=workshop.id,
        count_stock=5
    )
    supply_expected.count_expected = 10  # Приоритет 0

    # Группа 1: Запас с отрицательным count_stock, продукт "Гамма"
    supply_negative = await SupplyDataFactory.create_supply(
        product_id=product_gamma.id,
        workshop_id=workshop.id,
        count_stock=-4
    )
    supply_negative.count_expected = 0  # Приоритет 1

    # Группа 1: Ещё один запас с отрицательным count_stock, продукт "Вега"
    supply_negative2 = await SupplyDataFactory.create_supply(
        product_id=product_vega.id,
        workshop_id=workshop.id,
        count_stock=-5
    )
    supply_negative2.count_expected = 0  # Приоритет 1

    # Группа 2: Обычный запас, продукт "Альфа"
    supply_normal = await SupplyDataFactory.create_supply(
        product_id=product_alpha.id,
        workshop_id=workshop.id,
        count_stock=4
    )
    supply_normal.count_expected = 0  # Приоритет 2

    # При необходимости, устанавливаем дополнительные поля для работы сортировки
    supply_expected.product = product_beta
    supply_negative.product = product_gamma
    supply_negative2.product = product_vega
    supply_normal.product = product_alpha

    await TaskDataFactory.create_task(
        product_id=product_beta.id,
        workshop_recipient_id=workshop.id,
        count_total=20,
        count_shipped=3,
        count_accepted=2,
        status=cfg.TaskStatuses.WORK.value
    )

    # Выполняем запрос к API (метод GET)
    api_response = client.get('/api/supplies/', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел:\n{api_response.text}'

    values = api_response.json()['values']

    # Выводим красиво полученный список для визуальной проверки
    print("Отсортированные запасы:")
    for v in values:
        print(f"\n{v}\n")

    # Ожидаемый порядок:
    # 1. Группа 0 (приоритет 0): запас с продуктом "Бета"
    # 2. Группа 1 (приоритет 1): внутри группы два запаса, отсортированные по алфавиту,
    #    то есть сначала "Вега", затем "Гамма"
    # 3. Группа 2 (приоритет 2): запас с продуктом "Альфа"

    assert len(values) == 4, "Ожидается 4 запаса в ответе"
    assert values[0]['product']['name'] == "Бета", "Первый запас должен быть с продуктом 'Бета' (группа 0)"
    assert values[1]['product']['name'] == "Вега", "Второй запас должен быть 'Вега' (группа 1, алфавитно)"
    assert values[2]['product']['name'] == "Гамма", "Третий запас должен быть 'Гамма' (группа 1)"
    assert values[3]['product']['name'] == "Альфа", "Четвертый запас должен быть 'Альфа' (группа 2)"