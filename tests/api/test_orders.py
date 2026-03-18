from datetime import datetime

from src.config import Config as cfg
from src.orders.dao import OrderDAO, DistributionDAO
from src.products.dao import ProductDAO
from src.products.schemas import ProductUpdateRequest
from src.tasks.dao import TaskDAO
from src.techcards.dao import TechcardDAO, TechcardProductDAO
from src.workshops.dao import WorkshopsDAO
from tests.utils import PlanDataFactory, TechcardDataFactory, \
    WorkshopDataFactory, OrderDataFactory, DistributionOrderDataFactory, ProductDataFactory, TechcardProductDataFactory


async def test_create_order(client, headers):
    await WorkshopDataFactory.create_workshops()
    additional_count = 3
    techcard = await TechcardDataFactory.build_first_techcard(additional_count=additional_count)
    plan = await PlanDataFactory.create_plan()

    product = (await ProductDAO.paginate(is_billet=False)).values[0]
    billet_data = {
        "plan_id": plan.id,
        "product_id": product.id,
        "count": 78,
        "customer": cfg.Providers.BILLET.value
    }
    api_response = client.post("/api/orders", headers=headers, json=billet_data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Заказ можно создавать только по заготовкам.'

    product = (await ProductDAO.paginate(is_billet=True)).values[0]
    billet_data["product_id"] = product.id
    api_response = client.post("/api/orders", headers=headers, json=billet_data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Не найдено готовых техкарт для данного продукта'

    # test create order with archive techcard
    tech_data = {
        "plan_id": plan.id,
        "techcard_id": techcard.id,
        "count": 20,
        "customer": cfg.Providers.VKUSVILL.value
    }
    api_response = client.post("/api/orders", headers=headers, json=tech_data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Техкарта должна быть в статусе готова.'

    # test create order
    await TechcardDAO.update(id=techcard.id, status=cfg.TechcardStatuses.DONE.value)

    tech_data['distributions'] = [
        {"name": "Долгопрудный", "count": 10,
         "created_date": "2024-12-10", "shipment_date": "2024-12-15"}
    ]
    api_response = client.post("/api/orders", headers=headers, json=tech_data)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Недопустимый распределительный центр:\nДолгопрудный\n'
    del tech_data['distributions']

    api_response = client.post("/api/orders", headers=headers, json=billet_data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    product_id = api_response.json()['product_id']
    task = (await TaskDAO.tasks_paginate(product_id=product_id, plan_id=plan.id)).values[0]
    assert task.comment == ''
    api_response = client.post("/api/orders", headers=headers, json=tech_data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await OrderDAO.get(id=api_response.json()['id'])
    assert api_response.json()['status'] == cfg.ProductionStatuses.ARCHIVE == db_response.status
    assert api_response.json()['creator_id'] == 1
    assert api_response.json()['modifier_id'] == 1
    assert api_response.json()['customer'] == db_response.customer == tech_data['customer']
    assert api_response.json()['count'] == db_response.count == tech_data['count']
    assert api_response.json()['techcard_id'] == db_response.techcard_id == tech_data['techcard_id'] == api_response.json()['techcard']['id']
    assert api_response.json()['plan_id'] == db_response.plan_id == tech_data['plan_id']
    assert api_response.json()['distributions'] == []
    api_response = client.post("/api/orders", headers=headers, json=billet_data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] =='Такой заказ уже существует'

    tech_data['distributions'] = [
        {"name": "Долгопрудный", "count": 10,
         "created_date": "2024-12-10", "shipment_date": "2024-12-15"}
    ]
    tech_data['customer'] = cfg.Providers.PEREKRESTOK.value
    api_response = client.post("/api/orders", headers=headers, json=tech_data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await OrderDAO.get(id=api_response.json()['id'])
    assert api_response.json()['status'] == cfg.ProductionStatuses.ARCHIVE == db_response.status
    assert api_response.json()['customer'] == db_response.customer == tech_data['customer']
    assert api_response.json()['count'] == db_response.count == tech_data['count']
    assert api_response.json()['techcard_id'] == db_response.techcard_id == tech_data['techcard_id'] == api_response.json()['techcard']['id']
    assert api_response.json()['plan_id'] == db_response.plan_id == tech_data['plan_id']
    db_distribution_response = await DistributionDAO.get(id=api_response.json()['distributions'][0]['id'])
    assert api_response.json()['distributions'][0]["count"] == tech_data['distributions'][0]["count"] == db_distribution_response.count
    assert api_response.json()['distributions'][0]["name"] == tech_data['distributions'][0]["name"] == db_distribution_response.name

    api_response = client.post("/api/orders", headers=headers, json=tech_data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Такой заказ уже существует'


async def test_get_orders(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard_1 = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan_1 = await PlanDataFactory.create_plan(execution_date = "2024-12-10")
    order_1 = await OrderDataFactory.create_order(plan_id=plan_1.id, techcard_id=techcard_1.id)
    techcard_2 = await TechcardDataFactory.build_second_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan_2 = await PlanDataFactory.create_plan(execution_date = "2024-12-11")
    order_2 = await OrderDataFactory.create_order(plan_id=plan_2.id, techcard_id=techcard_2.id, status=cfg.ProductionStatuses.WORK)

    # test get orders
    api_response = client.get('/api/orders', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await OrderDAO.paginate()
    assert len(api_response.json()['values']) == 2 == len(db_response.values)
    assert api_response.json()['values'][0]['id'] == order_1.id == db_response.values[0].id
    assert api_response.json()['values'][0]['plan_id'] == order_1.plan_id == db_response.values[0].plan_id
    assert api_response.json()['values'][0]['techcard_id'] == techcard_1.id == db_response.values[0].techcard_id == api_response.json()['values'][0]['techcard']['id']
    assert api_response.json()['values'][0]['distributions'][0]['name'] == db_response.values[0].distributions[0].name
    assert api_response.json()['values'][0]['distributions'][0]['count'] == db_response.values[0].distributions[0].count
    assert api_response.json()['values'][1]['id'] == order_2.id == db_response.values[1].id
    assert api_response.json()['values'][1]['plan_id'] == order_2.plan_id == db_response.values[1].plan_id
    assert api_response.json()['values'][1]['techcard_id'] == techcard_2.id == db_response.values[1].techcard_id == api_response.json()['values'][1]['techcard']['id']
    assert api_response.json()['values'][1]['distributions'][1]['name'] == db_response.values[1].distributions[1].name
    assert api_response.json()['values'][1]['distributions'][1]['count'] == db_response.values[1].distributions[1].count

    # test get orders with status
    api_response = client.get(f'/api/orders?status={cfg.ProductionStatuses.WORK.value}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = (await OrderDAO.paginate(status=cfg.ProductionStatuses.WORK))
    assert len(api_response.json()['values']) == len(db_response.values)
    assert api_response.json()['values'][0]['id'] == db_response.values[0].id == order_2.id

    # test get orders with plan_id
    await OrderDataFactory.create_order(plan_id=plan_1.id, techcard_id=techcard_2.id)
    api_response = client.get(f'/api/orders?plan_id={plan_1.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = (await OrderDAO.paginate(plan_id=plan_1.id))
    assert len(api_response.json()['values']) == len(db_response.values) == 2

    api_response = client.get('/api/orders?distributions=ВВ Вешки', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['values'][0]['distributions'][0]['name'] == 'ВВ Вешки'

    api_response = client.get('/api/orders?shipment_dates=2025-02-26', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['values'][0]['distributions'][0]['shipment_date'] == '2025-02-26T00:00:00'


async def test_get_order(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan = await PlanDataFactory.create_plan(execution_date="2024-12-10")
    order = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id)

    # test get exist order
    api_response = client.get(f'/api/orders/{order.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await OrderDAO.get(id=order.id)
    assert api_response.json()['techcard_id'] == techcard.id == db_response.techcard_id == api_response.json()['techcard']['id']
    assert api_response.json()['plan_id'] == plan.id == db_response.plan_id
    assert api_response.json()['distributions'][0]['name'] == db_response.distributions[0].name
    assert api_response.json()['distributions'][1]['name'] == db_response.distributions[1].name

    # test get not exist order
    api_response = client.get('/api/orders/10', headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Заказ не существует'


async def test_update_order(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard_1 = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan_1 = await PlanDataFactory.create_plan(execution_date="2024-12-10")
    order_1 = await OrderDataFactory.create_order(plan_id=plan_1.id, techcard_id=techcard_1.id)
    techcard_2 = await TechcardDataFactory.build_second_techcard(status=cfg.TechcardStatuses.DONE.value)

    # test update order
    data = {
      "count": 100,
    }
    api_response = client.put(f'/api/orders/{order_1.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await OrderDAO.get(id=order_1.id)
    assert api_response.json()['techcard_id'] == db_response.techcard_id == api_response.json()['techcard']['id']
    assert api_response.json()['customer'] == db_response.customer
    assert api_response.json()['count'] == data['count'] == db_response.count


async def test_delete_order(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan = await PlanDataFactory.create_plan(execution_date="2024-12-10")
    order = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id)

    # test delete order
    api_response = client.delete(f'/api/orders/{order.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['techcard_id'] == order.techcard_id
    assert api_response.json()['customer'] == order.customer
    assert api_response.json()['count'] == order.count
    db_response = (await OrderDAO.paginate(id=order.id)).values
    assert db_response == []

    # test delete order again
    api_response = client.delete(f'/api/orders/{order.id}', headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Заказ не существует'


async def test_order_tasks(client, headers):
    # --- SETUP ---
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_third_techcard(
        status=cfg.TechcardStatuses.DONE.value
    )
    plan = await PlanDataFactory.create_plan(execution_date="2024-12-10")
    payload = {
        "plan_id": plan.id,
        "techcard_id": techcard.id,
        "count": 20,
        "customer": cfg.Providers.VKUSVILL.value
    }
    resp = client.post("/api/orders", headers=headers, json=payload)
    assert resp.status_code == 200, resp.text

    # --- базовая проверка total ---
    db_tasks = (await TaskDAO.tasks_paginate(plan_id=plan.id)).values
    order_struct = await TaskDAO.get_order_tasks_structure(
        count=payload["count"], techcard_id=techcard.id
    )
    expected_total = sum(order_struct.values())
    assert sum(t.count_total for t in db_tasks) == expected_total

    # --- получаем первый вариант расписания ---
    split = await WorkshopsDAO.get_split_structure()
    schedule1 = await TaskDAO.get_schedule_tasks_structure(
        plan_id=plan.id, split_workshops=split
    )

    # 1) Проверка start < end
    all_tasks1 = [
        task
        for block in schedule1.values()
        for line in block["lines"].values()
        for task in line["tasks"]
    ]
    for t in all_tasks1:
        assert isinstance(t["start_datetime"], datetime)
        assert isinstance(t["end_datetime"], datetime)
        assert t["start_datetime"] < t["end_datetime"], f"{t['id']} start>=end"

    # 2) и 3) Проверяем расположение новых задач по
    prod_to_lines_1 = {}
    prod_importance = {}
    for t in all_tasks1:
        pid = t["product_id"]
        lid = t["workshop_cooking_id"]
        prod_to_lines_1.setdefault(pid, set()).add(lid)
        prod_importance[pid] = t["importance"]

    # 4) Проверяем, что старые задачи не теряют свои линии при повторном вызове
    schedule2 = await TaskDAO.get_schedule_tasks_structure(
        plan_id=plan.id, split_workshops=split
    )
    all_tasks2 = [
        task
        for block in schedule2.values()
        for line in block["lines"].values()
        for task in line["tasks"]
    ]

    prod_to_lines_2 = {}
    for t in all_tasks2:
        pid = t["product_id"]
        lid = t["workshop_cooking_id"]
        prod_to_lines_2.setdefault(pid, set()).add(lid)

    for pid, lines1 in prod_to_lines_1.items():
        lines2 = prod_to_lines_2.get(pid, set())
        # старые линии должны сохраняться (могут добавиться новые, но не потеряться старые)
        assert lines1.issubset(lines2), (
            f"Product {pid} потерял линии {lines1 - lines2}, осталось {lines2}"
        )


async def test_create_distribution_order(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan = await PlanDataFactory.create_plan(execution_date="2024-12-10")
    order = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id, distributions=[])

    data = {
      "name": "Лефортово",
      "shipment_date": "2025-02-27T00:00:00",
      "count": 50,
      "order_id": order.id
    }
    api_response = client.post(f'/api/orders/{order.id}/distribution', headers=headers, json=data)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Недопустимый распределительный центр:\nЛефортово\n'
    data['name'] = cfg.DistributionCenters.VKUSVILL.value[0]
    api_response = client.post(f'/api/orders/{order.id}/distribution', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await DistributionDAO.get(id=api_response.json()['id'])
    assert api_response.json()['order_id'] == db_response.order_id == data['order_id']
    assert api_response.json()['name'] == db_response.name == data['name']
    assert api_response.json()['count'] == db_response.count == data['count']
    assert api_response.json()['shipment_date'] == data['shipment_date']


async def test_update_distribution_order(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan = await PlanDataFactory.create_plan(execution_date="2024-12-10")
    order = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id, distributions=[])
    distribution = await DistributionOrderDataFactory.create_distribution_order()

    api_response = client.put(f'/api/orders/{order.id}/distribution/{distribution.id}', headers=headers, json={"count": 100})
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await DistributionDAO.get(id=distribution.id)
    assert api_response.json()['count'] == db_response.count == 100


async def test_delete_distribution_order(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan = await PlanDataFactory.create_plan(execution_date="2024-12-10")
    order = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id, distributions=[])
    distribution = await DistributionOrderDataFactory.create_distribution_order()

    api_response = client.delete(f'/api/orders/{order.id}/distribution/{distribution.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await DistributionDAO.paginate()
    assert len(db_response.values) == 0

    api_response = client.delete(f'/api/orders/{order.id}/distribution/{distribution.id}', headers=headers)
    assert api_response.status_code == 404, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == 'Заказ на РЦ не существует'


async def test_delete_many_distributions(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE.value)
    plan = await PlanDataFactory.create_plan(execution_date="2024-12-10")
    order = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id, distributions=[])
    distribution_1 = await DistributionOrderDataFactory.create_distribution_order(order_id=order.id)
    distribution_2 = await DistributionOrderDataFactory.create_distribution_order(
        name=cfg.DistributionCenters.VKUSVILL.value[1],
        shipment_date=datetime(2025, 2, 26),
        count=100,
        order_id=order.id,
        modifier_id=1
    )
    api_response = client.delete(f'/api/orders?distribution_ids={distribution_1.id},{distribution_2.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await DistributionDAO.paginate()
    assert len(db_response.values) == 0
