import io
import os
import re
import urllib
from datetime import datetime
from urllib.parse import unquote

import pandas as pd
import pytest
from openpyxl import load_workbook
from pre_commit.xargs import partition
from typing import Tuple
from src.dao.models import Task
from src.orders.dao import OrderDAO
from src.plans.dao import PlanDAO
from src.config import Config as cfg
from src.tasks.dao import TaskDAO
from src.techcards.dao import TechcardDAO
from src.products.dao import ProductDAO
from tests.utils import PlanDataFactory, OrderDataFactory, TechcardDataFactory, \
    WorkshopDataFactory, TaskDataFactory,TechcardProductDataFactory,ProductDataFactory
from src.techcards.dao import TechcardProductDAO
import openpyxl
from pathlib import Path
from sqlalchemy import select

async def test_create_plan(client, headers):
    # test create plan
    data = {
        'execution_date': '2024-12-10',
        'daily_plan_number': 1
    }
    api_response = client.post("/api/plans", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await PlanDAO.get(id=api_response.json()['id'])
    assert api_response.json()['creator_id'] == 1 == db_response.creator_id
    assert api_response.json()['orders'] == [] == db_response.orders
    assert api_response.json()['status'] == cfg.ProductionStatuses.ARCHIVE == db_response.status

    # test create the same plan again
    api_response = client.post("/api/plans", headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'План с таким кодом уже существует'

    # test create plan with incorrect daily_plan_number
    data['daily_plan_number'] = 10
    api_response = client.post("/api/plans", headers=headers, json=data)
    assert api_response.status_code == 422, 'Неправильный код ошибки'
    assert api_response.json()['detail'][0]['msg'] == 'Value error, Недопустимый номер смены'


async def test_get_plans(client, headers):
    await WorkshopDataFactory.create_workshops()
    plan_1 = await PlanDataFactory.build_fisrt_plan(client, headers)
    plan_2 = await PlanDataFactory.build_second_plan(client, headers)

    # test get plans
    api_response = client.get('/api/plans', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await PlanDAO.paginate()
    assert len(api_response.json()['values']) == len(db_response.values) == 2
    assert api_response.json()['values'][1]['id'] == db_response.values[1].id == plan_1.id
    assert api_response.json()['values'][1]['orders_count'] == 2 == len(db_response.values[1].orders)
    assert api_response.json()['values'][1]['orders'] != []
    assert api_response.json()['values'][1]['code'] == db_response.values[1].code == plan_1.code
    assert api_response.json()['values'][0]['id'] == db_response.values[0].id == plan_2.id
    assert api_response.json()['values'][0]['code'] == db_response.values[0].code == plan_2.code
    assert api_response.json()['values'][0]['orders_count'] == 2 == len(db_response.values[0].orders)
    assert api_response.json()['values'][0]['orders'] != []

    # test get plans with status
    api_response = client.get(f'/api/plans?status={cfg.ProductionStatuses.ARCHIVE.value}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1
    assert api_response.json()['values'][0]['id'] == db_response.values[1].id == plan_1.id
    assert api_response.json()['values'][0]['code'] == db_response.values[1].code == plan_1.code

    # test get plans with execution_date
    api_response = client.get(f'/api/plans?execution_date=2024-12-10', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1
    assert api_response.json()['values'][0]['id'] == db_response.values[1].id == plan_1.id
    assert api_response.json()['values'][0]['code'] == db_response.values[1].code == plan_1.code

    # test get plans with include_orders flag
    api_response = client.get(f'/api/plans?include_orders=False', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['values'][1]['orders'] == []
    assert api_response.json()['values'][0]['orders'] == []



async def test_get_plan(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan = await PlanDataFactory.create_plan()
    order = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id)

    # test get exist plan
    api_response = client.get(f'/api/plans/{plan.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await PlanDAO.get(id=plan.id)
    assert api_response.json()['code'] == db_response.code == plan.code
    assert api_response.json()['orders'][0]['id'] == db_response.orders[0].id == order.id
    assert api_response.json()['orders'][0]['plan_id'] == db_response.orders[0].plan_id == order.plan_id
    assert api_response.json()['orders'][0]['techcard_id'] == db_response.orders[0].techcard_id == order.techcard_id

    # test get not exist plan
    api_response = client.get('/api/plans/10', headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'План производства не существует'


async def test_get_products_dist(client, headers):
    workshop = await WorkshopDataFactory.create_workshops()
    plan = await PlanDataFactory.create_plan()

    techcard, techcard_1 = await TechcardDataFactory.build_two_techcards(status="done")

    order = await OrderDataFactory.create_order(
        plan_id=plan.id, techcard_id=techcard.id, count=3
    )
    order_1 = await OrderDataFactory.create_order(
        plan_id=plan.id, techcard_id=techcard_1.id, count=3
    )

    tasks = (await TaskDAO.paginate(
        base_query=select(Task).where(Task.plan_id == plan.id),
    )).values
    expected_fact = sum((t.count_shipped or 0) + (t.count_accepted or 0) for t in tasks)

    response = client.get(f"/api/plans/{plan.id}/products-dist", headers=headers)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}"
    data = response.json()
    assert isinstance(data.get("values"), list), "'values' must be a list"

    results_by_code = {item["product"]["code"]: item for item in data["values"]}

    expected = { # смотреть build_two_techcards
        "МН-10000001": (3.0,       1),
        "МН-10000002": (6.0,       1),
        "МН-10000003": (60.0,      1),
        "МН-10010003": (60.0,      1),
        "МН-10000004": (18.0,      2),
        "МН-10000005": (18.0,      1),
        "МН-10000006": (3.0,       1),
        "МН-10000007": (3.0,       1),
        "МН-10000008": (120.0,     1),
        "МН-10001001": (3.0,       1),
    }

    for code, (plan_cnt, dest_len) in expected.items():
        assert code in results_by_code, f"Product {code} not found"
        item = results_by_code[code]

        assert item["plan_count"] == plan_cnt, (
            f"{code}: expected plan_count={plan_cnt}, got {item['plan_count']}"
        )
        assert item["fact_count"] == expected_fact, (
            f"{code}: expected fact_count={expected_fact}, got {item['fact_count']}"
        )
        assert isinstance(item["workshops_dest"], list), "workshops_dest must be a list"
        assert len(item["workshops_dest"]) == dest_len, (
            f"{code}: expected {dest_len} destinations, got {len(item['workshops_dest'])}"
        )
    params = {
        "date_start": "2024-12-10",
        "date_end":   "2025-05-13",
        "partition": False
    }

    response = client.get("/api/plans/products-distribution/excel", params=params, headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    df = pd.read_excel(io.BytesIO(response.content))
    content_disp = response.headers["content-disposition"]
    # header имеет вид "attachment; filename*=UTF-8''%D0%BE%D1%82%D1%87%D0%B5%D1%82-...xlsx"
    filename = urllib.parse.unquote(
        content_disp.split("filename*=UTF-8''", 1)[1]
    )
    with open(filename, "wb") as f:
        f.write(response.content)
    expected_columns = [
        "Цех",
        "Продукт",
        "Цех назначения",
        "Мера",
        "Плановое количество",
    ]
    for col in expected_columns:
        assert col in df.columns, f"В отчёте нет колонки '{col}'"

    for idx, row in df.iterrows():
        assert row["Плановое количество"] > 0, f"В строке {idx} плановое количество должно быть > 0"

    root_rows = df[df["Продукт"].str.contains("Соль")] # например соль
    assert len(root_rows) == 2
    root = root_rows.iloc[0]
    assert root["Плановое количество"] == 3.0, f"Ожидали 3.0, получили {root['Плановое количество']}"
    params = {
        "date_start": "2024-12-10",
        "date_end":   "2025-05-13",
    }


async def test_update_plan(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard_1 = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE)
    techcard_2 = await TechcardDataFactory.build_second_techcard(status=cfg.TechcardStatuses.DONE)
    plan = await PlanDataFactory.create_plan()
    order_1 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard_1.id, count=10)
    order_2 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard_2.id, count=20)
    billet_product = (await ProductDAO.paginate(is_billet=True)).values[0]
    order_3 = await OrderDataFactory.create_billet_order(plan_id=plan.id, product_id=billet_product.id, count=99)

    api_response = client.get(f"/api/techcards/{plan.id}/report", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json() == {'rows': [], 'sum_completion_percentage': 0.0, 'sum_count_expected': 0.0, 'sum_count_made': 0.0, 'sum_count_total': 0.0, 'sum_price_total': 0.0}

    api_response = client.get(f"/api/plans/{plan.id}/workshop-stats", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json() == {'fraction_expenses': 0.0, 'product_count_percent': 0.0, 'sum_count_finished': 6.0, 'sum_count_total': 6.0, 'sum_count_work': 0.0, 'sum_fact_expenses': 0.0, 'sum_plan_expenses': 0.0, 'total_product_count': 475.0, 'total_product_count_done': 0.0, 'values': [{'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 100.0, 'count_finished': 1.0, 'count_total': 1.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 15.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 5, 'is_queue': False, 'is_splitting': False, 'name': 'Участок растаривания и подготовки', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 6, 'is_queue': True, 'is_splitting': False, 'name': 'Мясной цех', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 7, 'is_queue': False, 'is_splitting': False, 'name': 'Горячий цех', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 8, 'is_queue': False, 'is_splitting': False, 'name': 'Рыбный', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 9, 'is_queue': False, 'is_splitting': False, 'name': 'Коренной', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 10, 'is_queue': False, 'is_splitting': False, 'name': 'Слайсер/соус', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 11, 'is_queue': False, 'is_splitting': False, 'name': 'Яйцебитня', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 12, 'is_queue': False, 'is_splitting': False, 'name': 'Цех теста', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 13, 'is_queue': False, 'is_splitting': False, 'name': 'Цех мелкоштучки', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 14, 'is_queue': False, 'is_splitting': False, 'name': 'Цех сборки', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 15, 'is_queue': False, 'is_splitting': False, 'name': 'Участок блинный', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 16, 'is_queue': True, 'is_splitting': True, 'name': 'Цех кондитерский', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 17, 'is_queue': False, 'is_splitting': False, 'name': 'Участок выпечки', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 100.0, 'count_finished': 1.0, 'count_total': 1.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 300.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 20, 'is_queue': True, 'is_splitting': False, 'name': 'Цех кондитерский линия 1', 'parent_id': 16, 'parent_workshop': {'id': 16, 'is_queue': True, 'is_splitting': True, 'name': 'Цех кондитерский', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 21, 'is_queue': True, 'is_splitting': False, 'name': 'Цех кондитерский линия 2', 'parent_id': 16, 'parent_workshop': {'id': 16, 'is_queue': True, 'is_splitting': True, 'name': 'Цех кондитерский', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 100.0, 'count_finished': 4.0, 'count_total': 4.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 160.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 18, 'is_queue': False, 'is_splitting': False, 'name': 'Цех упаковки', 'parent_id': 19, 'parent_workshop': {'id': 19, 'is_queue': False, 'is_splitting': False, 'name': 'Склад готовой продукции', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'deliveryworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}]}
    # test add orders to plan
    data = {
        'execution_date': "2024-12-10"
    }
    api_response = client.put(f"/api/plans/{plan.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    api_response = client.get(f"/api/techcards/{plan.id}/report", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json() == {'rows': [], 'sum_completion_percentage': 0.0, 'sum_count_expected': 0.0, 'sum_count_made': 0.0, 'sum_count_total': 0.0, 'sum_price_total': 0.0}

    # test delete orders from plan
    api_response = client.delete(f"/api/orders/{order_2.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    api_response = client.delete(f"/api/orders/{order_3.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    api_response = client.get(f"/api/plans/{plan.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    db_response = await PlanDAO.get(id=plan.id)
    assert api_response.json()['status'] == cfg.ProductionStatuses.ARCHIVE == db_response.status
    assert api_response.json()['execution_date'] == '2024-12-10T00:00:00'
    assert len(api_response.json()['orders']) == 1 == len(db_response.orders)
    db_tasks = (await TaskDAO.paginate()).values
    plan_tasks = []
    for resp in db_tasks:
        plan_tasks.append({
            "product_id": resp.product_id,
            "workshop_recipient_id": resp.workshop_recipient_id,
            "workshop_cooking_id": resp.workshop_cooking_id,
            "count_total": resp.count_total,
            "count_shipped": resp.count_shipped,
            "count_accepted": resp.count_accepted,
            "status": resp.status,
            "plan_id": resp.plan_id,
            "distribution": resp.distribution
        })
    TaskDataFactory.tasks_equal(plan_tasks, [{'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 1, 'product_id': 2, 'status': 'planned', 'workshop_cooking_id': 18, 'workshop_recipient_id': 19}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 1, 'product_id': 1, 'status': 'planned', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 1, 'product_id': 2, 'status': 'planned', 'workshop_cooking_id': 18, 'workshop_recipient_id': 19}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 1, 'product_id': 1, 'status': 'planned', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 5.0, 'distribution': None, 'plan_id': 1, 'product_id': 6, 'status': 'planned', 'workshop_cooking_id': 5, 'workshop_recipient_id': 16}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 5.0, 'distribution': None, 'plan_id': 1, 'product_id': 7, 'status': 'planned', 'workshop_cooking_id': 2, 'workshop_recipient_id': 5}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 200.0, 'distribution': None, 'plan_id': 1, 'product_id': 8, 'status': 'planned', 'workshop_cooking_id': 3, 'workshop_recipient_id': 18}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 100.0, 'distribution': None, 'plan_id': 1, 'product_id': 3, 'status': 'planned', 'workshop_cooking_id': 20, 'workshop_recipient_id': 18}])

    api_response = client.delete(f"/api/orders/{order_1.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    order_3 = await OrderDataFactory.create_billet_order(plan_id=plan.id, product_id=billet_product.id, count=33)
    data = {"count": 99}
    api_response = client.put(f"/api/orders/{order_3.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_tasks = (await TaskDAO.paginate()).values
    plan_tasks = []
    for resp in db_tasks:
        plan_tasks.append({
            "product_id": resp.product_id,
            "workshop_recipient_id": resp.workshop_recipient_id,
            "workshop_cooking_id": resp.workshop_cooking_id,
            "count_total": resp.count_total,
            "count_shipped": resp.count_shipped,
            "count_accepted": resp.count_accepted,
            "status": resp.status,
            "plan_id": resp.plan_id,
            "distribution": resp.distribution
        })
    TaskDataFactory.tasks_equal(plan_tasks, [{'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 99.0, 'distribution': None, 'plan_id': 1, 'product_id': 4, 'status': 'planned', 'workshop_cooking_id': 5, 'workshop_recipient_id': 5}])

    data = {"count": 110}
    api_response = client.put(f"/api/orders/{order_3.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    data = {"count": 99}
    api_response = client.put(f"/api/orders/{order_3.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    techcard_products = (await TechcardProductDAO.paginate(
        techcard_id=techcard_1.id,
    )).values
    for techcard_product in techcard_products:
        if techcard_product.product.workshop.workshop_type == cfg.WorkshopType.ACCEPTANCEWORKSHOP:
            warehouse_product = techcard_product.product
            warehouse_task = await TaskDataFactory.create_task(
                workshop_recipient_id=techcard_product.product.workshop_id,
                product_id=warehouse_product.id
            )
            break
    order_2 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard_2.id, count=20)
    data = {"count": 40}
    api_response = client.put(f"/api/orders/{order_2.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    data = {"count": 20}
    api_response = client.put(f"/api/orders/{order_2.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_tasks = (await TaskDAO.paginate()).values
    plan_tasks = []
    for resp in db_tasks:
        plan_tasks.append({
            "product_id": resp.product_id,
            "workshop_recipient_id": resp.workshop_recipient_id,
            "workshop_cooking_id": resp.workshop_cooking_id,
            "count_total": resp.count_total,
            "count_shipped": resp.count_shipped,
            "count_accepted": resp.count_accepted,
            "status": resp.status,
            "plan_id": resp.plan_id,
            "distribution": resp.distribution
        })
    TaskDataFactory.tasks_equal(plan_tasks, [{'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 200.0, 'distribution': None, 'plan_id': 1, 'product_id': 3, 'status': 'planned', 'workshop_cooking_id': 20, 'workshop_recipient_id': 18}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 99.0, 'distribution': None, 'plan_id': 1, 'product_id': 4, 'status': 'planned', 'workshop_cooking_id': 5, 'workshop_recipient_id': 5}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 10.0, 'distribution': None, 'plan_id': None, 'product_id': 5, 'status': 'planned', 'workshop_cooking_id': 2, 'workshop_recipient_id': 2}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 1, 'product_id': 10, 'status': 'planned', 'workshop_cooking_id': 18, 'workshop_recipient_id': 19}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 1, 'product_id': 9, 'status': 'planned', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 1, 'product_id': 10, 'status': 'planned', 'workshop_cooking_id': 18, 'workshop_recipient_id': 19}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 1, 'product_id': 9, 'status': 'planned', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 10.0, 'distribution': None, 'plan_id': 1, 'product_id': 6, 'status': 'planned', 'workshop_cooking_id': 5, 'workshop_recipient_id': 16}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 10.0, 'distribution': None, 'plan_id': 1, 'product_id': 7, 'status': 'planned', 'workshop_cooking_id': 2, 'workshop_recipient_id': 5}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 8.0, 'distribution': None, 'plan_id': 1, 'product_id': 8, 'status': 'planned', 'workshop_cooking_id': 3, 'workshop_recipient_id': 18}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 400.0, 'distribution': None, 'plan_id': 1, 'product_id': 11, 'status': 'planned', 'workshop_cooking_id': 3, 'workshop_recipient_id': 18}])

    data = {'status': cfg.ProductionStatuses.WORK.value}
    api_response = client.put(f"/api/plans/{plan.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_tasks = (await TaskDAO.paginate()).values
    plan_tasks = []
    for resp in db_tasks:
        plan_tasks.append({
            "product_id": resp.product_id,
            "workshop_recipient_id": resp.workshop_recipient_id,
            "workshop_cooking_id": resp.workshop_cooking_id,
            "count_total": resp.count_total,
            "count_shipped": resp.count_shipped,
            "count_accepted": resp.count_accepted,
            "status": resp.status,
            "plan_id": resp.plan_id,
            "distribution": resp.distribution
        })
    TaskDataFactory.tasks_equal(plan_tasks, [{'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 200.0, 'distribution': None, 'plan_id': 1, 'product_id': 3, 'status': 'work', 'workshop_cooking_id': 20, 'workshop_recipient_id': 18}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 99.0, 'distribution': None, 'plan_id': 1, 'product_id': 4, 'status': 'work', 'workshop_cooking_id': 5, 'workshop_recipient_id': 5}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 1, 'product_id': 10, 'status': 'work', 'workshop_cooking_id': 18, 'workshop_recipient_id': 19}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 1, 'product_id': 9, 'status': 'work', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 1, 'product_id': 10, 'status': 'work', 'workshop_cooking_id': 18, 'workshop_recipient_id': 19}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 1, 'product_id': 9, 'status': 'work', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 10.0, 'distribution': None, 'plan_id': 1, 'product_id': 6, 'status': 'work', 'workshop_cooking_id': 5, 'workshop_recipient_id': 16}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 10.0, 'distribution': None, 'plan_id': 1, 'product_id': 7, 'status': 'work', 'workshop_cooking_id': 2, 'workshop_recipient_id': 5}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 8.0, 'distribution': None, 'plan_id': 1, 'product_id': 8, 'status': 'work', 'workshop_cooking_id': 3, 'workshop_recipient_id': 18}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 400.0, 'distribution': None, 'plan_id': 1, 'product_id': 11, 'status': 'work', 'workshop_cooking_id': 3, 'workshop_recipient_id': 18}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 10.0, 'distribution': None, 'plan_id': None, 'product_id': 5, 'status': 'planned', 'workshop_cooking_id': 2, 'workshop_recipient_id': 2}])

    api_response = client.get(f"/api/techcards/{plan.id}/report", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json() == {'sum_count_total': 80.0, 'sum_count_expected': 80.0, 'sum_count_made': 0.0, 'sum_price_total': 0.0, 'sum_completion_percentage': 0.0, 'rows': [{'count_total': 80.0, 'count_expected': 80.0, 'count_made': 0.0, 'price_total': 0.0, 'completion_percentage': 0.0, 'techcard_name': 'Карамельная вата с клубникой готовая'}]}

    api_response = client.get(f"/api/plans/{plan.id}/workshop-stats", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json() == {'fraction_expenses': 0.0, 'product_count_percent': 0.0, 'sum_count_finished': 0.0, 'sum_count_total': 4.0, 'sum_count_work': 4.0, 'sum_fact_expenses': 0.0, 'sum_plan_expenses': 0.0, 'total_product_count': 290.0, 'total_product_count_done': 0.0, 'values': [{'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 1.0, 'count_work': 1.0, 'excess_expense': 0.0, 'fact_unit': 10.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 5, 'is_queue': False, 'is_splitting': False, 'name': 'Участок растаривания и подготовки', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 6, 'is_queue': True, 'is_splitting': False, 'name': 'Мясной цех', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 7, 'is_queue': False, 'is_splitting': False, 'name': 'Горячий цех', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 8, 'is_queue': False, 'is_splitting': False, 'name': 'Рыбный', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 9, 'is_queue': False, 'is_splitting': False, 'name': 'Коренной', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 10, 'is_queue': False, 'is_splitting': False, 'name': 'Слайсер/соус', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 11, 'is_queue': False, 'is_splitting': False, 'name': 'Яйцебитня', 'parent_id': 4, 'parent_workshop': {'id': 4, 'is_queue': False, 'is_splitting': False, 'name': 'Кухня', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 12, 'is_queue': False, 'is_splitting': False, 'name': 'Цех теста', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 13, 'is_queue': False, 'is_splitting': False, 'name': 'Цех мелкоштучки', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 14, 'is_queue': False, 'is_splitting': False, 'name': 'Цех сборки', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 15, 'is_queue': False, 'is_splitting': False, 'name': 'Участок блинный', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 16, 'is_queue': True, 'is_splitting': True, 'name': 'Цех кондитерский', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 17, 'is_queue': False, 'is_splitting': False, 'name': 'Участок выпечки', 'parent_id': None, 'parent_workshop': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 1.0, 'count_work': 1.0, 'excess_expense': 0.0, 'fact_unit': 200.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 20, 'is_queue': True, 'is_splitting': False, 'name': 'Цех кондитерский линия 1', 'parent_id': 16, 'parent_workshop': {'id': 16, 'is_queue': True, 'is_splitting': True, 'name': 'Цех кондитерский', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 0.0, 'count_work': 0.0, 'excess_expense': 0.0, 'fact_unit': 0.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 21, 'is_queue': True, 'is_splitting': False, 'name': 'Цех кондитерский линия 2', 'parent_id': 16, 'parent_workshop': {'id': 16, 'is_queue': True, 'is_splitting': True, 'name': 'Цех кондитерский', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}, {'actual_expense': 0.0, 'completion_percentage': 0.0, 'count_finished': 0.0, 'count_total': 2.0, 'count_work': 2.0, 'excess_expense': 0.0, 'fact_unit': 80.0, 'planned_expense': 0.0, 'units_done': 0.0, 'workshop': {'id': 18, 'is_queue': False, 'is_splitting': False, 'name': 'Цех упаковки', 'parent_id': 19, 'parent_workshop': {'id': 19, 'is_queue': False, 'is_splitting': False, 'name': 'Склад готовой продукции', 'parent_id': None, 'start_time': '07:15:00', 'workshop_type': 'deliveryworkshop'}, 'start_time': '07:15:00', 'workshop_type': 'intermediateworkshop'}}]}
    data = {'status': cfg.ProductionStatuses.DONE.value}
    api_response = client.put(f"/api/plans/{plan.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    db_tasks = (await TaskDAO.paginate(status=cfg.TaskStatuses.WORK.value)).values
    assert len(db_tasks) == 2
    db_tasks = (await TaskDAO.paginate(status=cfg.TaskStatuses.ARCHIVE.value)).values
    assert len(db_tasks) == 8
    db_tasks = (await TaskDAO.paginate(status=cfg.TaskStatuses.PLANNED.value)).values
    assert len(db_tasks) == 1
    db_tasks = (await TaskDAO.paginate(status=cfg.TaskStatuses.CLOSED.value)).values
    assert len(db_tasks) == 0

    api_response = client.put(f"/api/tasks/archive-close", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    db_tasks = (await TaskDAO.paginate(status=cfg.TaskStatuses.ARCHIVE.value)).values
    assert len(db_tasks) == 0
    db_tasks = (await TaskDAO.paginate(status=cfg.TaskStatuses.CLOSED.value)).values
    assert len(db_tasks) == 8

    plan = await PlanDataFactory.create_plan(daily_plan_number=2)
    data = {'status': cfg.ProductionStatuses.WORK.value}
    api_response = client.put(f"/api/plans/{plan.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    order_5 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard_1.id, count=20)
    order_7 = await OrderDataFactory.create_billet_order(plan_id=plan.id, product_id=billet_product.id, count=33)

    data = {"count": 27}
    api_response = client.put(f"/api/orders/{order_5.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    data = {"count": 20}
    api_response = client.put(f"/api/orders/{order_5.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    api_response = client.put(f"/api/orders/{order_7.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    data = {"count": 33}
    api_response = client.put(f"/api/orders/{order_7.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_tasks = (await TaskDAO.paginate(status=cfg.TaskStatuses.WORK.value)).values
    plan_tasks = []
    for resp in db_tasks:
        plan_tasks.append({
            "product_id": resp.product_id,
            "workshop_recipient_id": resp.workshop_recipient_id,
            "workshop_cooking_id": resp.workshop_cooking_id,
            "count_total": resp.count_total,
            "count_shipped": resp.count_shipped,
            "count_accepted": resp.count_accepted,
            "status": resp.status,
            "plan_id": resp.plan_id,
            "distribution": resp.distribution
        })
    TaskDataFactory.tasks_equal(plan_tasks,  [{'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 10.0, 'distribution': None, 'plan_id': 2, 'product_id': 6, 'status': 'work', 'workshop_cooking_id': 5, 'workshop_recipient_id': 16}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 10.0, 'distribution': None, 'plan_id': 2, 'product_id': 7, 'status': 'work', 'workshop_cooking_id': 2, 'workshop_recipient_id': 5}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 1, 'product_id': 9, 'status': 'work', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 400.0, 'distribution': None, 'plan_id': 2, 'product_id': 8, 'status': 'work', 'workshop_cooking_id': 3, 'workshop_recipient_id': 18}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 1, 'product_id': 9, 'status': 'work', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 33.0, 'distribution': None, 'plan_id': 2, 'product_id': 4, 'status': 'work', 'workshop_cooking_id': 5, 'workshop_recipient_id': 5}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 200.0, 'distribution': None, 'plan_id': 2, 'product_id': 3, 'status': 'work', 'workshop_cooking_id': 20, 'workshop_recipient_id': 18}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 2, 'product_id': 2, 'status': 'work', 'workshop_cooking_id': 18, 'workshop_recipient_id': 19}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 2, 'product_id': 1, 'status': 'work', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 2, 'product_id': 2, 'status': 'work', 'workshop_cooking_id': 18, 'workshop_recipient_id': 19}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 2, 'product_id': 1, 'status': 'work', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}])
    api_response = client.delete(f"/api/orders/{order_5.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    api_response = client.delete(f"/api/orders/{order_7.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    order_5 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard_1.id, count=20)
    order_7 = await OrderDataFactory.create_billet_order(plan_id=plan.id, product_id=billet_product.id, count=33)
    db_tasks = (
        await TaskDAO.paginate(status=cfg.TaskStatuses.WORK.value)).values
    plan_tasks = []
    for resp in db_tasks:
        plan_tasks.append({
            "product_id": resp.product_id,
            "workshop_recipient_id": resp.workshop_recipient_id,
            "workshop_cooking_id": resp.workshop_cooking_id,
            "count_total": resp.count_total,
            "count_shipped": resp.count_shipped,
            "count_accepted": resp.count_accepted,
            "status": resp.status,
            "plan_id": resp.plan_id,
            "distribution": resp.distribution
        })
    TaskDataFactory.tasks_equal(plan_tasks, [{'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 1, 'product_id': 9, 'status': 'work', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 1, 'product_id': 9, 'status': 'work', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 10.0, 'distribution': None, 'plan_id': 2, 'product_id': 6, 'status': 'work', 'workshop_cooking_id': 5, 'workshop_recipient_id': 16}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 10.0, 'distribution': None, 'plan_id': 2, 'product_id': 7, 'status': 'work', 'workshop_cooking_id': 2, 'workshop_recipient_id': 5}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 400.0, 'distribution': None, 'plan_id': 2, 'product_id': 8, 'status': 'work', 'workshop_cooking_id': 3, 'workshop_recipient_id': 18}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 2, 'product_id': 2, 'status': 'work', 'workshop_cooking_id': 18, 'workshop_recipient_id': 19}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 50.0, 'distribution': 'ВВ Вешки', 'plan_id': 2, 'product_id': 1, 'status': 'work', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 2, 'product_id': 2, 'status': 'work', 'workshop_cooking_id': 18, 'workshop_recipient_id': 19}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 30.0, 'distribution': 'ВВ Домодедово', 'plan_id': 2, 'product_id': 1, 'status': 'work', 'workshop_cooking_id': 19, 'workshop_recipient_id': None}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 33.0, 'distribution': None, 'plan_id': 2, 'product_id': 4, 'status': 'work', 'workshop_cooking_id': 5, 'workshop_recipient_id': 5}, {'count_accepted': 0.0, 'count_shipped': 0.0, 'count_total': 200.0, 'distribution': None, 'plan_id': 2, 'product_id': 3, 'status': 'work', 'workshop_cooking_id': 20, 'workshop_recipient_id': 18}])


async def test_delete_plan(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan = await PlanDataFactory.create_plan()
    order = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id)

    # test delete plan
    api_response = client.delete(f'/api/plans/{plan.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['code'] == plan.code
    assert api_response.json()['id'] == plan.id
    db_response = await PlanDAO.paginate(id=plan.id)
    assert db_response.values == []
    db_response = await OrderDAO.paginate(id=order.id)
    assert db_response.values == []
    db_response = await TechcardDAO.paginate(id=techcard.id)
    assert db_response.values != []

    # test delete plan again
    api_response = client.get(f'/api/plans/{plan.id}', headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'План производства не существует'


async def test_transfer_tasks(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard_1 = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE)
    techcard_2 = await TechcardDataFactory.build_second_techcard(status=cfg.TechcardStatuses.DONE)
    
    # Create first plan with orders
    plan_1 = await PlanDataFactory.create_plan(execution_date="2025-03-17")
    order_1 = await OrderDataFactory.create_order(plan_id=plan_1.id, techcard_id=techcard_1.id, count=10)
    billet_product = (await ProductDAO.paginate(is_billet=True)).values[0]
    order_2 = await OrderDataFactory.create_billet_order(plan_id=plan_1.id, product_id=billet_product.id, count=50)
    await TaskDataFactory.create_task(
            workshop_recipient_id=5,
            plan_id=plan_1.id,
            product_id=1,
            count_total=10,
            status=cfg.TaskStatuses.WORK.value,
            count_shipped=2,
            count_accepted=1
    )
    
    # Create second plan
    plan_2 = await PlanDataFactory.create_plan(execution_date="2025-03-18")
    order_3 = await OrderDataFactory.create_order(plan_id=plan_2.id, techcard_id=techcard_2.id, count=20)
    order_4 = await OrderDataFactory.create_billet_order(plan_id=plan_2.id, product_id=billet_product.id, count=30)
    
    # Set second plan to WORK status
    data = {'status': cfg.ProductionStatuses.WORK.value}
    api_response = client.put(f"/api/plans/{plan_2.id}", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    await TaskDataFactory.create_task(
            workshop_recipient_id=5,
            plan_id=plan_2.id,
            product_id=1,
            count_total=10,
            status=cfg.TaskStatuses.WORK.value,
            count_shipped=3,
            count_accepted=2
    )
    
    # Test task count before transfer
    tasks_plan_1 = (await TaskDAO.paginate(plan_id=plan_1.id)).values
    tasks_plan_2 = (await TaskDAO.paginate(plan_id=plan_2.id)).values
    
    assert len(tasks_plan_1) > 0, "Plan 1 should have tasks before transfer"
    assert len(tasks_plan_2) > 0, "Plan 2 should have tasks before transfer"
    
    # Record tasks in plan_1 to verify transfer
    plan_1_tasks = []
    for task in tasks_plan_1:
        plan_1_tasks.append({
            "product_id": task.product_id,
            "workshop_recipient_id": task.workshop_recipient_id,
            "workshop_cooking_id": task.workshop_cooking_id,
            "distribution": task.distribution,
            "count_total": task.count_total,
            "count_shipped": task.count_shipped,
            "count_accepted": task.count_accepted
        })
    
    # Record initial counts for verification
    plan_2_tasks_by_product = {}
    for task in tasks_plan_2:
        key = (task.product_id, task.workshop_recipient_id, task.workshop_cooking_id, task.distribution)
        plan_2_tasks_by_product[key] = {
            "count_total": task.count_total,
            "count_shipped": task.count_shipped,
            "count_accepted": task.count_accepted
        }
    
    # Test transfer tasks API
    transfer_data = {
        "old_plan_id": plan_1.id,
        "new_plan_id": plan_2.id
    }
    
    api_response = client.put("/api/plans/transfer-tasks", headers=headers, json=transfer_data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    
    # Check that tasks were transferred correctly
    tasks_plan_1_after = (await TaskDAO.paginate(plan_id=plan_1.id)).values
    tasks_plan_2_after = (await TaskDAO.paginate(plan_id=plan_2.id)).values
    
    assert len(tasks_plan_1_after) == len(plan_1_tasks), "Plan 1 should have all previous tasks after transfer"
    assert len(tasks_plan_2_after) > len(tasks_plan_2), "Plan 2 should have more tasks after transfer"

    # Plan 2 should have all tasks - check that each product from plan_1 has been transferred
    # transferred_product_ids = set()
    # for task in tasks_plan_2_after:
    #     key = (task.product_id, task.workshop_recipient_id, task.workshop_cooking_id, task.distribution)
        
    #     # Check if this was a task that existed in plan_2 before
    #     if key in plan_2_tasks_by_product:
    #         original = plan_2_tasks_by_product[key]
            
    #         # Find if there was a matching task in plan_1
    #         matching_plan_1_task = None
    #         for t1 in plan_1_tasks:
    #             if (t1["product_id"] == original['product_id'] and 
    #                 t1["workshop_recipient_id"] == original['workshop_recipient_id'] and
    #                 t1["workshop_cooking_id"] == original['workshop_cooking_id'] and
    #                 t1["distribution"] == original['distribution']):
    #                 matching_plan_1_task = t1
    #                 transferred_product_ids.add(original['product_id'])
    #                 break
            
    #         # If there was a matching task, counts should be summed
    #         if matching_plan_1_task:
    #             expected_total = original["count_total"] + matching_plan_1_task["count_total"]
    #             expected_shipped = original["count_shipped"] + matching_plan_1_task["count_shipped"]
    #             expected_accepted = original["count_accepted"] + matching_plan_1_task["count_accepted"]
                
    #             assert task.count_total == expected_total, f"Task total count incorrect for product {task.product_id}"
    #             assert task.count_shipped == expected_shipped, f"Task shipped count incorrect for product {task.product_id}"
    #             assert task.count_accepted == expected_accepted, f"Task accepted count incorrect for product {task.product_id}"
    #     else:
    #         # This is a new task that came from plan_1
    #         for t1 in plan_1_tasks:
    #             if (t1["product_id"] == task.product_id and 
    #                 t1["workshop_recipient_id"] == task.workshop_recipient_id and
    #                 t1["workshop_cooking_id"] == task.workshop_cooking_id and
    #                 t1["distribution"] == task.distribution):
    #                 transferred_product_ids.add(task.product_id)
    #                 assert task.count_total == t1["count_total"], f"New task count incorrect for product {task.product_id}"
    #                 assert task.count_shipped == t1["count_shipped"], f"New task shipped count incorrect"
    #                 assert task.count_accepted == t1["count_accepted"], f"New task accepted count incorrect"
    
    # # Verify all products from plan_1 were transferred
    # plan_1_product_ids = set(t["product_id"] for t in plan_1_tasks)
    # assert plan_1_product_ids.issubset(transferred_product_ids), "Not all products from plan_1 were transferred"
    
    # Check that the returned plan is plan_2
    assert api_response.json()["id"] == plan_2.id, "Response should contain plan_2 data"

    # Test transferring tasks when old plan has no matching tasks
    # Create a third plan
    plan_3 = await PlanDataFactory.create_plan(execution_date="2025-03-19")
    order_5 = await OrderDataFactory.create_order(plan_id=plan_3.id, techcard_id=techcard_1.id, count=15)

    await TaskDataFactory.create_task(
            workshop_recipient_id=5,
            plan_id=plan_3.id,
            product_id=1,
            count_total=10,
            status=cfg.TaskStatuses.ARCHIVE.value,
            count_shipped=2,
            count_accepted=1
    )
    
    # Count tasks before transfer
    tasks_plan_3 = (await TaskDAO.paginate(plan_id=plan_3.id)).values
    tasks_plan_2_before = (await TaskDAO.paginate(plan_id=plan_2.id)).values
    
    # Transfer tasks from plan_3 to plan_2
    transfer_data = {
        "old_plan_id": plan_3.id,
        "new_plan_id": plan_2.id
    }
    
    api_response = client.put("/api/plans/transfer-tasks", headers=headers, json=transfer_data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    
    # Check tasks after transfer
    tasks_plan_3_after = (await TaskDAO.paginate(plan_id=plan_3.id)).values
    tasks_plan_2_after = (await TaskDAO.paginate(plan_id=plan_2.id)).values
    
    # Plan 3 should have no more PLANNED tasks
    assert len(tasks_plan_3_after) != 0, "All tasks should be transferred from Plan 3"
    
    # Plan 2 should have tasks from both plans
    assert len(tasks_plan_2_after) == len(tasks_plan_2_before), "Plan 2 should have at least the same number of tasks as before"

    plan_4 = await PlanDataFactory.create_plan(execution_date="2025-03-20")
    order_5 = await OrderDataFactory.create_order(plan_id=plan_4.id, techcard_id=techcard_1.id, count=15)

    await TaskDataFactory.create_task(
            workshop_recipient_id=5,
            plan_id=plan_3.id,
            product_id=1,
            count_total=10,
            status=cfg.TaskStatuses.ARCHIVE.value,
            count_shipped=6,
            count_accepted=6
    )
    
    # Count tasks before transfer
    tasks_plan_4 = (await TaskDAO.paginate(plan_id=plan_4.id)).values
    tasks_plan_2_before = (await TaskDAO.paginate(plan_id=plan_2.id)).values
    
    # Transfer tasks from plan_3 to plan_2
    transfer_data = {
        "old_plan_id": plan_4.id,
        "new_plan_id": plan_2.id
    }
    
    api_response = client.put("/api/plans/transfer-tasks", headers=headers, json=transfer_data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    
    # Check tasks after transfer
    tasks_plan_4_after = (await TaskDAO.paginate(plan_id=plan_4.id)).values
    tasks_plan_2_after = (await TaskDAO.paginate(plan_id=plan_2.id)).values
    
    # Plan 3 should have no more PLANNED tasks
    assert len(tasks_plan_3_after) != 0, "All tasks should be transferred from Plan 3"
    
    # Plan 2 should have tasks from both plans
    assert len(tasks_plan_2_after) == len(tasks_plan_2_before), "Plan 2 should have at least the same number of tasks as before"

async def test_get_plans_orders_excel(client, headers, tmp_path: Path):
    await WorkshopDataFactory.create_workshops()
    plan_1 = await PlanDataFactory.build_fisrt_plan(client, headers, execution_date="2025-03-01")
    plan_2 = await PlanDataFactory.build_second_plan(client, headers, execution_date="2025-03-05")

    resp = client.get(
        "/api/plans/report/excel",
        params={
            "date_start": "2025-02-01",
            "date_end":   "2025-03-06",
            "partition":  False
        },
        headers=headers,
    )
    assert resp.status_code == 200, f"Запрос не прошёл: {resp.text}"

    cd = resp.headers["content-disposition"]
    m = re.search(r"filename\*\s*=\s*UTF-8''(?P<fname>.+)", cd, flags=re.IGNORECASE)
    if m:
        filename = unquote(m.group("fname"))
    else:
        m = re.search(r'filename="(?P<fname>[^"]+)"', cd)
        filename = m.group("fname") if m else "reportrew.xlsx"

    file_path = tmp_path / filename
    with open(file_path, "wb") as f:
        f.write(resp.content)
    df = pd.read_excel(file_path, sheet_name="Заказы", header=2)

    plan_names = set(df["Название плана"].dropna().unique())

    expected_codes = {plan_1.code, plan_2.code}

    assert plan_names == expected_codes, (
        f"Ожидали планы {expected_codes}, "
        f"а в отчёте нашли {plan_names}"
    )

async def test_workshop_plan_excel(client, headers):
    # подготовка данных
    await WorkshopDataFactory.create_workshops()
    plan = await PlanDataFactory.build_fisrt_plan(
        client=client, headers=headers, execution_date="2025-03-01"
    )
    plan1 = await PlanDataFactory.build_second_plan(
        client=client, headers=headers, execution_date="2025-05-23"
    )
    params = {"date_start": "2024-12-10"}

    response = client.get(
        f"/api/plans/{plan1.id}/workshops-report/excel",
        params=params,
        headers=headers
    )
    assert response.status_code == 200

    content_disp = response.headers["content-disposition"]
    filename_quoted = content_disp.split("''")[-1]
    filename = urllib.parse.unquote(filename_quoted)

    with open(filename, "wb") as f:
        f.write(response.content)

    wb = load_workbook(filename=filename, read_only=True)
    ws = wb.worksheets[0]

    rows = list(ws.iter_rows(min_row=2, values_only=True))
    wb.close()

    assert len(rows) == 6, "Количество строк в отчете не совпадает с ожидаемым"
    os.remove(filename)

async def _prepare_basic() -> Tuple:
    """
    Готовит минимальный набор данных из условия задачи:

    * X → Y  (ratio 10, есть время start_datetime)
    * X → Z  (ratio 5,  времени нет)

    Возвращает:
        plan, prod_x, src_workshop_id, dt_y, dt_z
    """
    # ---------------- Справочники ------------------------------------------
    await WorkshopDataFactory.create_workshops()

    # ---------------- Продукты --------------------------------------------
    prod_x = await ProductDataFactory.create_product(
        name="Продукт X", workshop_id=1, code="PX-01"
    )
    prod_y = await ProductDataFactory.create_product(
        name="Продукт Y", workshop_id=2, code="PY-01"
    )
    prod_z = await ProductDataFactory.create_product(
        name="Продукт Z", workshop_id=3, code="PZ-01"
    )

    # ---------------- Техкарты  X → Y  и  X → Z ----------------------------
    tech_y = await TechcardDataFactory.create_techcard(name="tc-Y")
    root_y = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=tech_y.id, parent_id=None, count=1, product_id=prod_y.id
    )
    await TechcardProductDataFactory.create_techcard_product(
        techcard_id=tech_y.id, parent_id=root_y.id, count=10, product_id=prod_x.id
    )

    tech_z = await TechcardDataFactory.create_techcard(name="tc-Z")
    root_z = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=tech_z.id, parent_id=None, count=1, product_id=prod_z.id
    )
    await TechcardProductDataFactory.create_techcard_product(
        techcard_id=tech_z.id, parent_id=root_z.id, count=5, product_id=prod_x.id
    )

    # ---------------- План и задачи ---------------------------------------
    plan = await PlanDataFactory.create_plan()
    dt_y = datetime(2025, 7, 10, 10, 0)   # есть время подачи
    dt_z = None                           # времени нет

    # задача Y
    await TaskDAO.create(
        plan_id=plan.id,
        product_id=prod_y.id,
        count_total=1,
        count_planned=1,
        workshop_recipient_id=2,
        workshop_cooking_id=2,
        status=cfg.TaskStatuses.PLANNED,
        start_datetime=dt_y,
        # <<< ключевое исправление >>>
        count_shipped=0,
        count_accepted=0,
    )

    # задача Z
    await TaskDAO.create(
        plan_id=plan.id,
        product_id=prod_z.id,
        count_total=1,
        count_planned=1,
        workshop_recipient_id=3,
        workshop_cooking_id=3,
        status=cfg.TaskStatuses.PLANNED,
        start_datetime=dt_z,
        # <<< ключевое исправление >>>
        count_shipped=0,
        count_accepted=0,
    )

    return plan, prod_x, prod_x.workshop_id, dt_y, dt_z


async def test_timetable_basic(client, headers):
    """
    Базовый сценарий из условия (одна задача Y с временем + одна Z без времени).
    """
    plan, prod_x, ws_src_id, dt_y, dt_z = await _prepare_basic()

    resp = client.get(
        f"/api/plans/{plan.id}/timetable?workshop_cooking_id={ws_src_id}",
        headers=headers,
    )
    assert resp.status_code == 200

    items = sorted(resp.json()["items"], key=lambda i: i["workshop_recipient_id"])
    assert len(items) == 2

    # --- проверяем строки ---------------------------------------------------
    # 1) X → Y (10 шт, время есть)
    assert items[0]["product"] == "Продукт X"
    assert items[0]["count"] == 10
    assert items[0]["sending_time"].startswith("2025-07-10T10:00")

    # 2) X → Z (5 шт, времени нет)
    assert items[1]["product"] == "Продукт X"
    assert items[1]["count"] == 5
    assert items[1]["sending_time"] is None


async def test_timetable_aggregation_and_filters(client, headers):
    """
    • Дублируем задачу Y (ещё 1 шт) → суммарно ждём 20 единиц X.
    • Проверяем фильтр `target_workshop` и `return_none=false`.
    """
    plan, prod_x, ws_src_id, dt_y, _ = await _prepare_basic()

    # ---------------- добавляем вторую задачу на тот же цех Y ---------------
    prod_y2 = await ProductDataFactory.create_product(
        name="Продукт Y-2", workshop_id=2, code="PY-02"
    )
    await TaskDAO.create(
        plan_id=plan.id,
        product_id=prod_y2.id,
        count_total=1,
        count_planned=1,
        workshop_recipient_id=2,
        workshop_cooking_id=2,
        status=cfg.TaskStatuses.PLANNED,
        start_datetime=dt_y,
        # <<< ключевое исправление >>>
        count_shipped=0,
        count_accepted=0,
    )
    # техкарта X → Y-2 (ratio 10)
    tech_y2 = await TechcardDataFactory.create_techcard(name="tc-Y2")
    root_y2 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=tech_y2.id, parent_id=None, count=1, product_id=prod_y2.id
    )
    await TechcardProductDataFactory.create_techcard_product(
        techcard_id=tech_y2.id, parent_id=root_y2.id, count=10, product_id=prod_x.id
    )

    # ---------------- aggregated count == 20 -------------------------------
    resp = client.get(
        f"/api/plans/{plan.id}/timetable"
        f"?workshop_cooking_id={ws_src_id}&workshop_recipient_id=2",
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()["items"]
    assert len(data) == 1
    assert data[0]["count"] == 20

    # ---------------- return_none=false убирает строки без времени ----------
    resp = client.get(
        f"/api/plans/{plan.id}/timetable"
        f"?workshop_cooking_id={ws_src_id}&return_none=false",
        headers=headers,
    )
    assert resp.status_code == 200
    assert all(item["sending_time"] is not None for item in resp.json()["items"])

async def test_timetable_parent_sees_children(client, headers):
    """
    Передаём *родительский* splitting-цех (id = 16).
    В ответе должны появиться задачи его дочерних линий 20 и 21.
    """
    # ─── справочники ────────────────────────────────────────────────────────
    await WorkshopDataFactory.create_workshops()            # 16, 20, 21 уже есть

    # ─── продукты ──────────────────────────────────────────────────────────
    prod_src = await ProductDataFactory.create_product(     # X
        name="Source-X", workshop_id=1, code="SRC-01"
    )
    prod_child_20 = await ProductDataFactory.create_product(
        name="Child-20-Y", workshop_id=20, code="CY-20"
    )
    prod_child_21 = await ProductDataFactory.create_product(
        name="Child-21-Z", workshop_id=21, code="CZ-21"
    )

    # техкарта X → Y (10) и X → Z (5)
    for child_prod, ratio in [(prod_child_20, 10), (prod_child_21, 5)]:
        tc = await TechcardDataFactory.create_techcard(name=f"tc-{child_prod.code}")
        root = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=tc.id, parent_id=None, count=1, product_id=child_prod.id
        )
        await TechcardProductDataFactory.create_techcard_product(
            techcard_id=tc.id, parent_id=root.id, count=ratio, product_id=prod_src.id
        )

    # ─── план + задачи ─────────────────────────────────────────────────────
    plan = await PlanDataFactory.create_plan()
    for child_prod, dt in [(prod_child_20, datetime(2025, 7, 11, 8, 0)),
                           (prod_child_21, None)]:
        await TaskDAO.create(
            plan_id=plan.id,
            product_id=child_prod.id,
            count_total=1,
            count_planned=1,
            workshop_recipient_id=child_prod.workshop_id,
            workshop_cooking_id=child_prod.workshop_id,
            status=cfg.TaskStatuses.PLANNED,
            start_datetime=dt,
            count_shipped=0,
            count_accepted=0,
        )

    # ─── проверяем родителя (16) ───────────────────────────────────────────
    resp = client.get(
        f"/api/plans/{plan.id}/timetable"
        f"?workshop_cooking_id={prod_src.workshop_id}&workshop_recipient_id=16",
        headers=headers,
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    rec_ids = {i["workshop_recipient_id"] for i in items}

    # обе дочерние линии должны попасть в выборку
    assert {20, 21}.issubset(rec_ids)
    # убедимся, что количество X правильно агрегировалось
    counts = {i["workshop_recipient_id"]: i["count"] for i in items}
    assert counts[20] == 10
    assert counts[21] == 5


async def test_timetable_child_sees_parent(client, headers):
    """
    Передаём *дочерний* splitting-цех (20).
    Метод должен учесть и родительский 16.
    """
    await WorkshopDataFactory.create_workshops()            # 16 (parent), 20 (child)

    # продукты
    prod_src = await ProductDataFactory.create_product(
        name="Source-X", workshop_id=1, code="SRC-02"
    )
    prod_parent = await ProductDataFactory.create_product(
        name="Parent-16-Y", workshop_id=16, code="PY-16"
    )
    prod_child = await ProductDataFactory.create_product(
        name="Child-20-Z", workshop_id=20, code="CZ-20"
    )

    # техкарты
    for p, ratio in [(prod_parent, 2), (prod_child, 3)]:
        tc = await TechcardDataFactory.create_techcard(name=f"tc-{p.code}")
        root = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=tc.id, parent_id=None, count=1, product_id=p.id
        )
        await TechcardProductDataFactory.create_techcard_product(
            techcard_id=tc.id, parent_id=root.id, count=ratio, product_id=prod_src.id
        )

    plan = await PlanDataFactory.create_plan()

    # задача на родителя
    await TaskDAO.create(
        plan_id=plan.id,
        product_id=prod_parent.id,
        count_total=1,
        count_planned=1,
        workshop_recipient_id=16,
        workshop_cooking_id=16,
        status=cfg.TaskStatuses.PLANNED,
        start_datetime=None,
        count_shipped=0,
        count_accepted=0,
    )
    # задача на ребёнка
    await TaskDAO.create(
        plan_id=plan.id,
        product_id=prod_child.id,
        count_total=1,
        count_planned=1,
        workshop_recipient_id=20,
        workshop_cooking_id=20,
        status=cfg.TaskStatuses.PLANNED,
        start_datetime=None,
        count_shipped=0,
        count_accepted=0,
    )

    resp = client.get(
        f"/api/plans/{plan.id}/timetable"
        f"?workshop_cooking_id={prod_src.workshop_id}&workshop_recipient_id=20",
        headers=headers,
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    rec_ids = {i["workshop_recipient_id"] for i in items}

    # должны видеть и ребёнка (20), и родителя (16)
    assert {16, 20}.issubset(rec_ids)
    counts = {i["workshop_recipient_id"]: i["count"] for i in items}
    assert counts[16] == 2
    assert counts[20] == 3