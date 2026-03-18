import time
import asyncio

from src.config import Config as cfg
from src.techcards.dao import TechcardProductDAO
from tests.utils import TechcardDataFactory, ProductDataFactory, \
    WorkshopDataFactory, TechcardProductDataFactory
from datetime import datetime
import pytest
from fastapi import HTTPException


async def test_create_product(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard_1 = await TechcardDataFactory.create_techcard(name='Карамельная вата готовая', status=cfg.TechcardStatuses.DONE.value)
    product_1 = await ProductDataFactory.create_product(
        name='Карамельная вата готовая',
        measure='psc',
        workshop_id=19,  # Склад готовой продукции
        code='МН-10000001'
    )
    techcard_product_1 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard_1.id,
        parent_id=None,
        count=10.0,
        product_id=product_1.id
    )
    product_2 = await ProductDataFactory.create_product(
        name='Карамельная вата',
        measure='psc',
        workshop_id=18,  # Цех упаковки
        code='МН-10000002'
    )
    techcard_2 = await TechcardDataFactory.create_techcard(name='Пирог с вишней')

    # test create techcard product with based on done techcard
    data = {
      "parent_id": None,
      "product_id": product_1.id,
      "count": 10
    }
    api_response = client.post(f"/api/techcards/{techcard_1.id}/products", headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json() == {'detail': 'Статус техкарты: "В производстве"\nДействия с данной техкартой запрещены!'}
    api_response = client.put(f"/api/techcards/{techcard_1.id}", headers=headers, json={"status": 'work'})
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    # test create techcard product with exist main product
    api_response = client.post(f"/api/techcards/{techcard_1.id}/products", headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json() == {"detail": 'Главный продукт у техкарты уже существует'}

    # test create techcard product without exist main product
    api_response = client.post(f"/api/techcards/{techcard_2.id}/products", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TechcardProductDAO.get(id=api_response.json()['id'])
    assert api_response.json()['parent_id'] is None
    assert api_response.json()['count'] == techcard_product_1.count == db_response.count
    assert api_response.json()['product']['code'] == techcard_product_1.product.code == db_response.product.code

    # test add product if main product exist in another techcard
    data = {
      "parent_id": product_1.id,
      "product_id": product_2.id,
      "count": 7
    }
    api_response = client.post(f"/api/techcards/{techcard_2.id}/products", headers=headers, json=data)
    assert api_response.status_code == 200, 'Неправильный код ошибки'


async def test_update_product(client, headers):
    await WorkshopDataFactory.create_workshops()
    await TechcardDataFactory.build_first_techcard()

    # test update techcard product based on done and work techcard
    data = {
        "count": 100
    }
    api_response = client.put(f"/api/techcards/1/products/4", json=data, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TechcardProductDAO.get(id=api_response.json()['id'])
    assert api_response.json()['count'] == db_response.count == data['count']
    assert api_response.json()['mutable'] == True

    # test update techcard product that is in a different technical card
    await TechcardDataFactory.build_second_techcard()
    data['count'] = 10.0
    api_response = client.put(f"/api/techcards/2/products/11", json=data, headers=headers)
    assert api_response.status_code == 200, 'Неправильный код ошибки'
    api_response = client.get("/api/techcards/2/products/11", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TechcardProductDAO.get(id=api_response.json()['id'])
    assert api_response.json()['count'] == db_response.count
    assert api_response.json()['mutable'] == True
    data['count'] = 50.0
    api_response = client.put("/api/techcards/2/products/11", json=data, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TechcardProductDAO.get(id=api_response.json()['id'])
    assert api_response.json()['mutable'] == True
    assert api_response.json()['count'] == db_response.count


async def test_get_product(client, headers):
    await WorkshopDataFactory.create_workshops()
    await TechcardDataFactory.build_first_techcard()
    await TechcardDataFactory.build_second_techcard()

    # test get exist techcard
    start_time = time.perf_counter()
    api_response = client.get("/api/techcards/1/products/2", headers=headers)
    elapsed_time = time.perf_counter() - start_time
    print(f"Время выполнения запроса /api/techcards/1/products/2: {elapsed_time:.4f} секунд")
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TechcardProductDAO.get(id=api_response.json()['id'])
    assert api_response.json()['mutable'] == True
    assert api_response.json()['parent_id'] == db_response.parent_id
    assert api_response.json()['product']['name'] == db_response.product.name
    assert api_response.json()['count'] == db_response.count
    api_response = client.get("/api/techcards/2/products/11", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['mutable'] == True

    # test get techcard product based on not exist techcard
    api_response = client.get("/api/techcards/6/products/1", headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json() == {"detail": 'Технологическая карта не существует'}

    # test get not exist techcard product
    api_response = client.get("/api/techcards/1/products/100", headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json() == {"detail": 'Продукт технологической карты не существует'}

    api_response = client.get(f'/api/products/3', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'


async def test_delete_product(client, headers):
    await WorkshopDataFactory.create_workshops()
    await TechcardDataFactory.build_first_techcard()
    await TechcardDataFactory.build_second_techcard()

    # test delete techcard product which is exist in done techcard
    api_response = client.delete("/api/techcards/2/products/11", headers=headers)
    assert api_response.status_code == 200, 'Неправильный код ошибки'

    # test delete techcard product from done techcard
    api_response = client.put("/api/techcards/1", headers=headers, json={"status": 'done'})
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    api_response = client.delete("/api/techcards/1/products/6", headers=headers)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json() == {'detail': 'Статус техкарты: "В производстве"\nДействия с данной техкартой запрещены!'}
    api_response = client.put("/api/techcards/1", headers=headers, json={"status": 'work'})
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    # test delete techcard product from work techcard
    api_response = client.get("/api/techcards/1/products/3", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TechcardProductDAO.get(id=api_response.json()['id'])
    api_response = client.delete("/api/techcards/1/products/3", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['id'] == db_response.id
    assert api_response.json()['parent_id'] == db_response.parent_id
    assert api_response.json()['product']['name'] == db_response.product.name
    assert api_response.json()['count'] == db_response.count
    assert api_response.json()['mutable'] == True
    db_response = await TechcardProductDAO.paginate(id=api_response.json()['id'])
    assert db_response.values == []

    # test delete the same techcard product
    response = client.get("/api/techcards/1/products/3", headers=headers)
    assert response.status_code == 404, 'Неправильный код ошибки'
    assert response.json() == {"detail": 'Продукт технологической карты не существует'}


async def test_performance_get_product(client, headers):
    await WorkshopDataFactory.create_workshops()
    await TechcardDataFactory.build_first_techcard()

    # Количество параллельных запросов
    num_requests = 100

    async def single_request():
        response = client.get("/api/techcards/1/products/2", headers=headers)
        assert response.status_code == 200
        return response

    start_time = time.perf_counter()
    await asyncio.gather(*[single_request() for _ in range(num_requests)])
    elapsed_time = time.perf_counter() - start_time

    print(f"Выполнено {num_requests} запросов за {elapsed_time:.4f} секунд")


async def test_techcard_cycle(client, headers):
    """
        1. Create techcard1 (WORK) with tree:
             1 (product 1) → 2 (product 2)
             2 (product 2) → 3 (product 3) и 4 (product 4)
        2. Create techcard2 (WORK) with tree:
             5 (product 5) → 6 (product 6)
             6 (product 6) → 7 (product 4)
        3. Create techcard3 (WORK) with tree:
             8 (product 7) -> 9 (product 4)
        4. Want add in techcard2 product1 to product4
    """

    await WorkshopDataFactory.create_workshops()
    product1 = await ProductDataFactory.create_product(
        name="Продукт 1",
        measure="psc",
        workshop_id=19,
        code="МН-0001"
    )
    product2 = await ProductDataFactory.create_product(
        name="Продукт 2",
        measure="psc",
        workshop_id=19,
        code="МН-0002"
    )
    product3 = await ProductDataFactory.create_product(
        name="Продукт 3",
        measure="psc",
        workshop_id=19,
        code="МН-0003"
    )
    product4 = await ProductDataFactory.create_product(
        name="Продукт 4",
        measure="psc",
        workshop_id=19,
        code="МН-0004"
    )
    product5 = await ProductDataFactory.create_product(
        name="Продукт 5",
        measure="psc",
        workshop_id=19,
        code="МН-0005"
    )
    product6 = await ProductDataFactory.create_product(
        name="Продукт 6",
        measure="psc",
        workshop_id=19,
        code="МН-0006"
    )
    product7 = await ProductDataFactory.create_product(
        name="Продукт 7",
        measure="psc",
        workshop_id=19,
        code="МН-0007"
    )
    # MAKE Techcard1
    techcard1 = await TechcardDataFactory.create_techcard(
        name="Techcard 1",
        status=cfg.TechcardStatuses.WORK.value
    )
    node1 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard1.id,
        parent_id=None,
        count=1,
        product_id=product1.id
    )
    node2 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard1.id,
        parent_id=node1.id,
        count=1,
        product_id=product2.id
    )
    node3 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard1.id,
        parent_id=node2.id,
        count=1,
        product_id=product3.id
    )
    node4 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard1.id,
        parent_id=node2.id,
        count=1,
        product_id=product4.id
    )
    # Make Techcard3
    techcard3 = await TechcardDataFactory.create_techcard(
        name="Techcard 3",
        status=cfg.TechcardStatuses.WORK.value
    )
    node8 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard3.id,
        parent_id=None,
        count=1,
        product_id=product7.id
    )
    node9 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard3.id,
        parent_id=node8.id,
        count=1,
        product_id=product4.id
    )
    # Make Techcard2
    techcard2 = await TechcardDataFactory.create_techcard(
        name="Techcard 2",
        status=cfg.TechcardStatuses.WORK.value
    )
    node5 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard2.id,
        parent_id=None,
        count=1,
        product_id=product5.id
    )
    node6 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard2.id,
        parent_id=node5.id,
        count=1,
        product_id=product6.id
    )
    node7 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard2.id,
        parent_id=node6.id,
        count=1,
        product_id=product4.id
    )

    print("RUN TEST")
    # TEST want add Product1 to Product4 in techcard2
    with pytest.raises(HTTPException) as exc_info:
        node10 = await TechcardProductDAO.add_techcard_product(
            techcard_id=techcard2.id,
            techcard_values={"modified_date": datetime.now()},
            techcard_product_values={
                "parent_id": node7.id,
                "product_id": product1.id,
                "count": 1,
            }
        )

    # Проверяем детали после выхода из контекста
    assert exc_info.value.status_code == 409, "Ожидалась ошибка 409 при повторном добавлении"
    assert "цикличность" in exc_info.value.detail.lower(), "Сообщение об ошибке отличается"
