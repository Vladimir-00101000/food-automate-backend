from tests.utils import (
    WorkshopDataFactory,
    TechcardDataFactory,
    SupplyDataFactory,
    TaskDataFactory,
    PlanDataFactory,
    ProductDataFactory,
    TechcardProductDataFactory,
    BatchDataFactory,
    OrderDataFactory,
    BatchUnitDataFactory,
)
from src.techcards.dao import TechcardProductDAO
from src.supplies.dao import SupplyDAO
from src.batches.dao import BatchDAO, BatchUnitDAO
from src.tasks.dao import TaskDAO
from src.workshops.dao import WorkshopsDAO

from src.config import cfg

async def test_create_batch(client, headers):
    plan = await TaskDataFactory.create_plan_tasks()
    techcard_products = (await TechcardProductDAO.paginate()).values
    techcard_product_acceptance, techcard_product_intermedia = None, None
    for techcard_product in techcard_products:
        if techcard_product.product.workshop.workshop_type == cfg.WorkshopType.ACCEPTANCEWORKSHOP:
            techcard_product_acceptance = techcard_product
            techcard_product_intermedia = await TechcardProductDAO.get(id=techcard_product.parent_techcard_product.id)
    task_acceptance = await TaskDataFactory.create_task(
        workshop_recipient_id=techcard_product_acceptance.parent_techcard_product.product.workshop_id,
        plan_id=plan.id, product_id=techcard_product_acceptance.product_id,
        count_total=100
    )
    data = {
        "task_id": task_acceptance.id,
        "count_sent": 50
    }
    api_response = client.post("/api/batches", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    supply_id = api_response.json()['id']
    api_response = client.post("/api/batches", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    await SupplyDAO.update(id=supply_id, count_stock=60)
    api_response = client.post("/api/batches", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = (await BatchDAO.paginate()).values[0]
    assert api_response.json()['count_sent'] == db_response.count_sent == data["count_sent"]
    supply = await SupplyDAO.get(id=supply_id)
    assert supply.count_stock == 10
    task_intermedia = (await TaskDAO.paginate(workshop_id=task_acceptance.workshop_recipient_id)).values[0]
    data = {
        "task_id": task_intermedia.id,
        "count_sent": 50
    }
    api_response = client.post("/api/batches", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'


async def test_update_batch(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard_1 = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE)

    # create batch deviations
    plan = await PlanDataFactory.create_plan()
    order_1 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard_1.id, count=10)
    workshop = (await WorkshopsDAO.paginate(
        name='Склад сырья'
    )).values[0]
    task = await TaskDataFactory.create_task(
        plan_id=plan.id,
        workshop_recipient_id=5,
        product_id=5,
        count_total=100
    )
    client.put(f'/api/plans/{plan.id}', headers=headers, json={"status": "work"})
    batch = await BatchDataFactory.create_batch(task_id=task.id, count_sent=50)
    data = {
      "count_received": 50
    }
    api_response = client.put(f'/api/batches/{batch.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await BatchDAO.get(id=batch.id)
    assert api_response.json()['status'] == db_response.status == cfg.ProductionStatuses.DONE
    assert api_response.json()['count_received'] == db_response.count_received == data['count_received']
    supply = (await SupplyDAO.paginate(workshop_id=5, product_id=5)).values[0]
    assert supply.count_stock == data['count_received']
    task = await TaskDAO.get(id=task.id)
    assert task.count_accepted == 50
    assert task.count_shipped == 0

    api_response = client.put(f'/api/batches/{batch.id}', headers=headers, json=data)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == "Невозможно повторно принять партию"

    batch = await BatchDataFactory.create_batch(task_id=task.id, count_sent=40)
    api_response = client.put(f'/api/batches/{batch.id}', headers=headers, json=data)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == "Невозможно принять и отклонить больше, чем было отправлено"

    data_rec = {
      "count_received": 20
    }
    api_response = client.put(f'/api/batches/{batch.id}', headers=headers, json=data_rec)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await BatchDAO.get(id=batch.id)
    assert api_response.json()['status'] == db_response.status == cfg.ProductionStatuses.WORK
    assert api_response.json()['count_received'] == db_response.count_received == data_rec['count_received']
    supply = (await SupplyDAO.paginate(workshop_id=5, product_id=5)).values[0]
    assert supply.count_stock == 70
    task = await TaskDAO.get(id=task.id)
    assert task.count_accepted == 70
    supply = (await SupplyDAO.paginate(workshop_id=workshop.id)).values[0]
    assert supply.count_stock == -90

    data_rej = {
        "count_rejected": 10
    }
    api_response = client.put(f'/api/batches/{batch.id}', headers=headers,json=data_rej)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == "Укажите причину по который часть поставки не принята"

    data_rej['comment'] = "Просыпали"
    api_response = client.put(f'/api/batches/{batch.id}', headers=headers,json=data_rej)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await BatchDAO.get(id=batch.id)
    assert api_response.json()['status'] == db_response.status == cfg.ProductionStatuses.WORK
    assert api_response.json()['count_received'] == db_response.count_received == data_rec['count_received']
    assert api_response.json()['count_rejected'] == db_response.count_rejected == data_rej['count_rejected']
    supply = (await SupplyDAO.paginate(workshop_id=5, product_id=5)).values[0]
    assert supply.count_stock == 70
    task = await TaskDAO.get(id=task.id)
    assert task.count_shipped == 10

    data_rej["count_rejected"] = 20
    api_response = client.put(f'/api/batches/{batch.id}', headers=headers, json=data)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == "Невозможно принять и отклонить больше, чем было отправлено"

    workshop = (await WorkshopsDAO.paginate(workshop_type=cfg.WorkshopType.DELIVERYWORKSHOP)).values[0]
    task = (await TaskDAO.paginate(workshop_recipient_id=workshop.id)).values[0]
    batch = await BatchDataFactory.create_batch(task_id=task.id, count_sent=60)
    api_response = client.put(f'/api/batches/{batch.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    api_response = client.put(f'/api/batches/{batch.id}', headers=headers, json={"count_sent": 50})
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    task = await TaskDAO.get(id=task.id)
    assert task.count_shipped == 0
    api_response = client.put(f'/api/batches/{batch.id}', headers=headers, json={"count_sent": 60})
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    task = await TaskDAO.get(id=task.id)
    assert task.count_shipped == 10
    supply = (await SupplyDAO.paginate(workshop_id=workshop.id, distribution=task.distribution)).values[0]
    supply_api_response = client.get(f'/api/supplies?workshop_id={workshop.id}', headers=headers)
    assert supply.count_stock == 50
    if supply_api_response.json()['values'][0]['distribution'] == task.distribution:
        api_supply = supply_api_response.json()['values'][0]
    else:
        api_supply = supply_api_response.json()['values'][1]
    assert api_supply['count_shipped'] == 0
    assert api_supply['count_expected'] == 0
    assert api_supply['count_stock'] == 50
    assert supply.product.workshop_id == workshop.id

    task = (await TaskDAO.paginate(workshop_recipient_id=None, product_id=supply.product_id)).values[0]
    api_response = client.post(f'/api/batches', headers=headers, json={"count_sent": 50, "task_id": task.id})
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['status'] == 'done'
    supply = (await SupplyDAO.paginate(workshop_id=workshop.id)).values[0]
    assert supply.count_stock == 0

async def test_get_batches(client, headers):
    workshop = await WorkshopDataFactory.create_workshop('Кондитерский цех', None, cfg.WorkshopType.INTERMEDIATEWORKSHOP.value)
    workshop_recipient = await WorkshopDataFactory.create_workshop('Склад', None, cfg.WorkshopType.ACCEPTANCEWORKSHOP.value)
    product = await ProductDataFactory.create_product('Мука', 'kg', workshop.id, workshop_storage_id=workshop.id)
    techcard = await TechcardDataFactory.create_techcard('Мука готовая')
    techard_product = await TechcardProductDataFactory.create_techcard_product(techcard.id, product_id=product.id)
    supply = await SupplyDataFactory.create_supply(product.id, workshop.id, 100)

    # create batch deviations
    plan = await PlanDataFactory.create_plan()
    task = await TaskDataFactory.create_task(workshop_recipient.id, plan.id, product.id, 100)
    batch = await BatchDataFactory.create_batch(task_id=task.id, count_sent=50)
    api_response = client.get(f'/api/batches', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'


async def test_create_distribution_batch(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE)
    plan = await PlanDataFactory.create_plan()
    await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id, count=10)
    task = (await TaskDAO.paginate(workshop_recipient_id=19)).values[0]
    data = {
        "task_id": task.id,
        "count_sent": 50
    }
    api_response = client.post("/api/batches", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['distribution'] == task.distribution
    db_response = (await SupplyDAO.paginate(workshop_id=api_response.json()['workshop_recipient']['id'])).values[0]
    assert db_response.distribution is None

    task = (await TaskDAO.paginate(workshop_recipient_id=18)).values[0]
    data = {
        "task_id": task.id,
        "count_sent": 50
    }
    api_response = client.post("/api/batches", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['distribution'] is None
    db_response = (await SupplyDAO.paginate(workshop_id=api_response.json()['workshop_sender_id'])).values[0]
    assert db_response.distribution is None

async def test_delete_batches(client, headers):
    workshop = await WorkshopDataFactory.create_workshop('Кондитерский цех', None, cfg.WorkshopType.INTERMEDIATEWORKSHOP.value)
    workshop_recipient = await WorkshopDataFactory.create_workshop('Склад', None, cfg.WorkshopType.ACCEPTANCEWORKSHOP.value)
    product = await ProductDataFactory.create_product('Мука', 'kg', workshop.id, workshop_storage_id=workshop.id)
    techcard = await TechcardDataFactory.create_techcard('Мука готовая')
    techard_product = await TechcardProductDataFactory.create_techcard_product(techcard.id, product_id=product.id)
    supply = await SupplyDataFactory.create_supply(product.id, workshop.id, 100)

    # create batch deviations
    plan = await PlanDataFactory.create_plan()
    task = await TaskDataFactory.create_task(workshop_recipient.id, plan.id, product.id, 100)
    batch = await BatchDataFactory.create_batch(task_id=task.id, count_sent=50)
    api_response = client.get(f'/api/batches', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    task = await TaskDAO.get(id=batch.task_id)
    assert task.count_shipped == 50
    api_response = client.delete(f'/api/batches/{batch.id}', headers=headers)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'


async def test_create_batch_unit(client, headers):
    plan = await TaskDataFactory.create_plan_tasks()
    techcard_products = (await TechcardProductDAO.paginate()).values
    techcard_product_acceptance, techcard_product_intermedia = None, None
    for techcard_product in techcard_products:
        if techcard_product.product.workshop.workshop_type == cfg.WorkshopType.ACCEPTANCEWORKSHOP:
            techcard_product_acceptance = techcard_product
            techcard_product_intermedia = await TechcardProductDAO.get(id=techcard_product.parent_techcard_product.id)
    task_acceptance = await TaskDataFactory.create_task(
        workshop_recipient_id=techcard_product_acceptance.parent_techcard_product.product.workshop_id,
        plan_id=plan.id, product_id=techcard_product_acceptance.product_id,
        count_total=100
    )
    batch = await BatchDataFactory.create_batch(
        task_id=task_acceptance.id,
        count_sent=50
    )

    # создаём первый контейнер – 60 кг
    unit_payload_1 = {"container_id": 111, "count": 60}
    r = client.post(
        f"/api/batches/{batch.id}/batch-units",
        headers=headers,
        json=unit_payload_1
    )
    assert r.status_code == 200, r.text
    assert r.json()["container_id"] == unit_payload_1["container_id"]
    assert r.json()["count"] == unit_payload_1["count"]

    # и второй – 40 кг
    unit_payload_2 = {"container_id": 112, "count": 40}
    r2 = client.post(
        f"/api/batches/{batch.id}/batch-units/",
        headers=headers,
        json=unit_payload_2
    )
    assert r2.status_code == 200

    # в базе теперь две записи
    units = (await BatchUnitDAO.paginate(batch_id=batch.id)).values
    assert len(units) == 2
    assert sum(u.count for u in units) == 100

async def test_get_batch_units(client, headers):
    plan = await TaskDataFactory.create_plan_tasks()
    techcard_products = (await TechcardProductDAO.paginate()).values
    techcard_product_acceptance, techcard_product_intermedia = None, None
    for techcard_product in techcard_products:
        if techcard_product.product.workshop.workshop_type == cfg.WorkshopType.ACCEPTANCEWORKSHOP:
            techcard_product_acceptance = techcard_product
            techcard_product_intermedia = await TechcardProductDAO.get(id=techcard_product.parent_techcard_product.id)
    task_acceptance = await TaskDataFactory.create_task(
        workshop_recipient_id=techcard_product_acceptance.parent_techcard_product.product.workshop_id,
        plan_id=plan.id, product_id=techcard_product_acceptance.product_id,
        count_total=100
    )
    batch = await BatchDataFactory.create_batch(
        task_id=task_acceptance.id,
        count_sent=50
    )
    await BatchUnitDataFactory.create_batch_unit(batch.id, 111, 50)
    await BatchUnitDataFactory.create_batch_unit(batch.id, 112, 50)

    r = client.get(
        f"/api/batches/{batch.id}/batch-units?page=1&page_size=-1",
        headers=headers
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total"] == 2
    assert len(data["values"]) == 2
    container_ids = {u["container_id"] for u in data["values"]}
    assert container_ids == {111, 112}

async def test_update_batch_unit(client, headers):
    plan = await TaskDataFactory.create_plan_tasks()
    techcard_products = (await TechcardProductDAO.paginate()).values
    techcard_product_acceptance, techcard_product_intermedia = None, None
    for techcard_product in techcard_products:
        if techcard_product.product.workshop.workshop_type == cfg.WorkshopType.ACCEPTANCEWORKSHOP:
            techcard_product_acceptance = techcard_product
            techcard_product_intermedia = await TechcardProductDAO.get(id=techcard_product.parent_techcard_product.id)
    task_acceptance = await TaskDataFactory.create_task(
        workshop_recipient_id=techcard_product_acceptance.parent_techcard_product.product.workshop_id,
        plan_id=plan.id, product_id=techcard_product_acceptance.product_id,
        count_total=100
    )
    batch = await BatchDataFactory.create_batch(
        task_id=task_acceptance.id,
        count_sent=50
    )
    unit = await BatchUnitDataFactory.create_batch_unit(batch.id, 777, 30)

    payload = {"container_id": 888, "count": 25}
    r = client.put(
        f"/api/batches/{batch.id}/batch-units/{unit.id}",
        headers=headers, json=payload
    )
    assert r.status_code == 200
    resp = r.json()
    assert resp["container_id"] == payload["container_id"]
    assert resp["count"] == payload["count"]

    # проверяем DAO
    db_unit = await BatchUnitDAO.get(id=unit.id)
    assert db_unit.container_id == payload["container_id"]
    assert db_unit.count == payload["count"]

async def test_delete_batch_unit(client, headers):
    plan = await TaskDataFactory.create_plan_tasks()
    techcard_products = (await TechcardProductDAO.paginate()).values
    techcard_product_acceptance, techcard_product_intermedia = None, None
    for techcard_product in techcard_products:
        if techcard_product.product.workshop.workshop_type == cfg.WorkshopType.ACCEPTANCEWORKSHOP:
            techcard_product_acceptance = techcard_product
            techcard_product_intermedia = await TechcardProductDAO.get(id=techcard_product.parent_techcard_product.id)
    task_acceptance = await TaskDataFactory.create_task(
        workshop_recipient_id=techcard_product_acceptance.parent_techcard_product.product.workshop_id,
        plan_id=plan.id, product_id=techcard_product_acceptance.product_id,
        count_total=100
    )
    batch = await BatchDataFactory.create_batch(
        task_id=task_acceptance.id,
        count_sent=50
    )
    unit = await BatchUnitDataFactory.create_batch_unit(batch.id, 321, 10)

    # удаляем
    r = client.delete(
        f"/api/batches/{batch.id}/batch-units/{unit.id}",
        headers=headers
    )
    assert r.status_code == 200

    # в DAO записи нет
    units = (await BatchUnitDAO.paginate(batch_id=batch.id)).values
    assert all(u.id != unit.id for u in units)

async def test_cascade_on_batch_delete(client, headers):
    plan = await TaskDataFactory.create_plan_tasks()
    techcard_products = (await TechcardProductDAO.paginate()).values
    techcard_product_acceptance, techcard_product_intermedia = None, None
    for techcard_product in techcard_products:
        if techcard_product.product.workshop.workshop_type == cfg.WorkshopType.ACCEPTANCEWORKSHOP:
            techcard_product_acceptance = techcard_product
            techcard_product_intermedia = await TechcardProductDAO.get(id=techcard_product.parent_techcard_product.id)
    task_acceptance = await TaskDataFactory.create_task(
        workshop_recipient_id=techcard_product_acceptance.parent_techcard_product.product.workshop_id,
        plan_id=plan.id, product_id=techcard_product_acceptance.product_id,
        count_total=100
    )
    batch = await BatchDataFactory.create_batch(
        task_id=task_acceptance.id,
        count_sent=50
    )
    await BatchUnitDataFactory.create_batch_unit(batch.id, 123, 100)

    # удаляем всю партию
    r = client.delete(f"/api/batches/{batch.id}", headers=headers)
    assert r.status_code == 200

    units = (await BatchUnitDAO.paginate(batch_id=batch.id)).values
    assert len(units) == 0, "Контейнеры должны удалиться каскадно"