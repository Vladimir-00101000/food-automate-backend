import os
import re
from pathlib import Path
from select import select
from urllib.parse import unquote

from openpyxl import load_workbook
from pytest import approx
from src.config import Config as cfg
from src.dao.models import Product
from src.products.dao import ProductDAO
from src.techcards.dao import TechcardDAO, TechcardProductDAO
from tests.utils import TechcardDataFactory, WorkshopDataFactory


async def test_create_techcard(client, headers):

    # test create techcard with incorrect and correct name
    api_response = client.post("/api/techcards", headers=headers, json={"name": 9})
    assert api_response.status_code == 422, 'Неправильный код ошибки'
    data = {
        "name": 'Блинчики с мясом в упаковке',
        "additional_count": 3,
        "customer": cfg.Customers.VKUSVILL
    }
    api_response = client.post("/api/techcards", headers=headers, json=data)
    print(api_response.json())
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    db_response = await TechcardDAO.get(id=api_response.json()['id'])
    assert api_response.json()['name'] == db_response.name
    assert api_response.json()['status'] == db_response.status == cfg.TechcardStatuses.WORK.value
    assert api_response.json()['additional_count'] == db_response.additional_count == data['additional_count']

    # test create the same techcard
    data = {
        "name": 'Блинчики с мясом в упаковке',
        "additional_count": 4,
        "customer": cfg.Customers.VKUSVILL
    }
    api_response = client.post("/api/techcards", headers=headers, json=data)
    assert api_response.status_code == 409
    assert api_response.json() == {"detail": 'Техкарта с таким именем уже существует'}

    data = {
        "name": 'Блинчики с мясом',
        "additional_count": 2,
        "normal_weight": 0.2,
        "customer": cfg.Customers.VKUSVILL
    }
    api_response = client.post("/api/techcards", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['normal_weight'] == 0.2


async def test_get_techcards(client, headers):
    techcard_1 = await TechcardDataFactory.create_techcard(
        'Блинчики с джемом в упаковке'
    )
    techcard_2 = await TechcardDataFactory.create_techcard(
        'Блинчики с мясом в упаковке',
        cfg.TechcardStatuses.DONE.value
    )
    techcard_3 = await TechcardDataFactory.create_techcard(
        'Пирожок с вишней',
        cfg.TechcardStatuses.ARCHIVE.value
    )

    # test get some techcards
    api_response = client.get("/api/techcards", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 3
    assert api_response.json()['values'][0]['name'] == techcard_1.name
    assert api_response.json()['values'][0]['status'] == techcard_1.status
    assert api_response.json()['values'][1]['name'] == techcard_2.name
    assert api_response.json()['values'][1]['status'] == techcard_2.status
    assert api_response.json()['values'][2]['name'] == techcard_3.name
    assert api_response.json()['values'][2]['status'] == techcard_3.status

    # test get some techcards with query
    api_response = client.get("/api/techcards?query=Блинчики", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 2
    assert api_response.json()['values'][0]['id'] == techcard_1.id
    assert api_response.json()['values'][1]['id'] == techcard_2.id
    api_response = client.get("/api/techcards?query=Блинчики&status=done", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1
    assert api_response.json()['values'][0]['id'] == techcard_2.id


async def test_update_techcard(client, headers):
    # test update non - existent techcard
    api_response = client.put("/api/techcards/7", headers=headers, json={"status": 'done'})
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json() == {"detail": 'Технологическая карта не существует'}

    # test update techcard without main product
    techcard_1 = await TechcardDataFactory.create_techcard('Блинчики с мясом в упаковке', additional_count=3)
    api_response = client.put(f"/api/techcards/{techcard_1.id}", headers=headers, json={"status": 'done'})
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json() == {"detail":'Главный продукт по техкарте отсутствует'}

    # test update techcard with end products not related to raw materials or packaging workshops
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard(additional_count=4)
    await ProductDAO.update(id=8, workshop_id=10)
    api_response = client.put(f"/api/techcards/{techcard.id}", headers=headers, json={"status": 'done'})
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Найдены конечные продукты не относящиеся к складам сырья или упаковки: Упаковка для карамельной ваты'

    # test update status correct techcard
    await ProductDAO.update(id=8, workshop_id=3)
    api_response = client.put(f"/api/techcards/{techcard.id}", headers=headers, json={"status": 'done'})
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TechcardDAO.get(id=techcard.id)
    assert api_response.json()['id'] == techcard.id == db_response.id
    assert api_response.json()['name'] == techcard.name == db_response.name
    assert api_response.json()['status'] == 'done' == db_response.status

    # test update techcard for an incorrect status
    api_response = client.put(f"/api/techcards/{techcard.id}", headers=headers, json={"status": 'НеГотово'})
    assert api_response.status_code == 422, 'Неправильный код ошибки'
    assert api_response.json()['detail'][0]['msg'] == 'Value error, Недопустимый статус'

    # test update techcard to the existing name
    api_response = client.put(f"/api/techcards/{techcard_1.id}", headers=headers, json={"name": 'Карамельная вата готовая'})
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json() == {"detail": 'Техкарта с таким именем уже существует'}

    # test update techcard name
    api_response = client.put(f"/api/techcards/{techcard_1.id}", headers=headers, json={"name": 'Сахарная вата'})
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TechcardDAO.get(id=techcard_1.id)
    assert api_response.json()['id'] == techcard_1.id == db_response.id
    assert api_response.json()['name'] == 'Сахарная вата' == db_response.name

    # test update techcard additional count
    api_response = client.put(f"/api/techcards/{techcard_1.id}", headers=headers, json={"additional_count": 5})
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TechcardDAO.get(id=techcard_1.id)
    assert api_response.json()['id'] == techcard_1.id == db_response.id
    assert api_response.json()['additional_count'] == 5 == db_response.additional_count


async def test_get_techcard(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard()

    # test get exist techcard
    api_response = client.get(f"/api/techcards/{techcard.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['id'] == techcard.id
    assert api_response.json()['name'] == techcard.name
    assert api_response.json()['status'] == techcard.status
    assert api_response.json()['techcard_product']['product']['name'] == 'Карамельная вата готовая'
    assert api_response.json()['techcard_product']['parent_id'] is None
    assert api_response.json()['techcard_product']['mutable'] == True
    assert api_response.json()['techcard_product']['children_count'] == 1

    # test get not exist techcard
    api_response = client.get("/api/techcards/5", headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json() == {'detail': 'Технологическая карта не существует'}


async def test_delete_techcard(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard()

    # test delete techcard
    api_response = client.delete(f"/api/techcards/{techcard.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['id'] == techcard.id
    assert api_response.json()['name'] == techcard.name
    db_response = await TechcardDAO.paginate(id=techcard.id)
    assert db_response.values == []

    # test delete techcard again
    response = client.delete(f"/api/techcards/{techcard.id}", headers=headers)
    assert response.status_code == 404, 'Неправильный код ошибки'
    assert response.json() == {"detail":"Технологическая карта не существует"}


async def test_techcard_excel(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard()

    response = client.get(f"/api/techcards/{techcard.id}/excel", headers=headers)
    assert response.status_code == 200, f"Запрос не прошёл: {response.text}"

    cd = response.headers["content-disposition"]
    m = re.search(r"filename\*\s*=\s*UTF-8''(?P<fname>.+)", cd, flags=re.IGNORECASE)
    if m:
        filename = unquote(m.group("fname"))
    else:
        m = re.search(r'filename="(?P<fname>[^"]+)"', cd)
        filename = m.group("fname") if m else "reportrew.xlsx"

    with open(filename, "wb") as f:
        f.write(response.content)

    file_path = Path(filename)
    assert file_path.exists(), "Файл не создался"
    assert file_path.stat().st_size > 0, "Файл пустой"

    techcard_products = (
        await TechcardProductDAO.techcard_products_paginate(techcard_id=techcard.id)
    ).values
    expected_names = [tp.product.name for tp in techcard_products]
    wb = load_workbook(file_path, data_only=True)
    ws = wb.active
    header_row = None
    for r in range(1, ws.max_row + 1):
        cell = ws.cell(row=r, column=2).value
        if isinstance(cell, str) and cell.strip().lower() == "наименование":
            header_row = r
            break
    assert header_row is not None, "Не нашёл строку заголовков с 'наименование'"

    excel_names = [
        ws.cell(row=r, column=2).value
        for r in range(header_row + 1, ws.max_row + 1)
        if isinstance(ws.cell(row=r, column=2).value, str)
    ]
    assert excel_names, "В Excel не найдено ни одной строки с наименованиями"

    assert len(excel_names) == len(expected_names), \
        f"Ожидалось {len(expected_names)} наименований, а в Excel {len(excel_names)}"
    assert set(excel_names) == set(expected_names), \
        f"Списки наименований не совпадают: {excel_names} vs {expected_names}"

    file_path.unlink()
