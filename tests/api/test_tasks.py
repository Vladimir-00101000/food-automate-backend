from time import sleep

from asyncpg.pgproto.pgproto import timedelta

from src.plans.dao import PlanDAO
from src.supplies.dao import SupplyDAO
from tests.utils import (
    WorkshopDataFactory, PlanDataFactory, TechcardDataFactory, TaskDataFactory,
    UserDataFactory, AuthDataFactory, ProductDataFactory, SupplyDataFactory
)
from src.config import Config as cfg
from src.products.dao import ProductDAO
from src.workshops.dao import WorkshopsDAO
from src.tasks.dao import TaskDAO


async def test_create_task(client, headers):
    await WorkshopDataFactory.create_workshops()
    await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE)
    plan = await PlanDataFactory.create_plan()
    workshop = (await WorkshopsDAO.paginate(
        workshop_type=cfg.WorkshopType.ACCEPTANCEWORKSHOP
    )).values[1]
    product = (await ProductDAO.paginate(
        workshop_id=workshop.id
    )).values[0]
    data = {
        "workshop_recipient_id": 5,
        "workshop_cooking_id": product.workshop_id,
        "product_id": product.id,
        "count_total": 44,
        "start_datetime": "2024-12-10T03:03:03",
        "plan_id": plan.id
    }
    api_response = client.post("/api/tasks", json=data, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['start_datetime'] == '2024-12-10T03:03:03'

    data = {
        "workshop_recipient_id": 5,
        "workshop_cooking_id": 18,
        "product_id": 1,
        "count_total": 44,
        "start_datetime": "2024-12-10T03:03:03",
        "plan_id": plan.id
    }
    api_response = client.post("/api/tasks", json=data, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['start_datetime'] == '2024-12-10T03:03:03'

    api_response = client.post("/api/tasks", json=data, headers=headers)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == 'Такая задача уже существует'

    api_response = client.post("/api/tasks", json=data, headers=headers)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == 'Такая задача уже существует'


async def test_update_task_count(client, headers):
    await WorkshopDataFactory.create_workshops()
    plan = await PlanDataFactory.create_plan()
    techcard_1 = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE)
    task = await TaskDataFactory.create_task(status=cfg.TaskStatuses.CLOSED.value, plan_id=plan.id)
    api_response = client.put(f"/api/tasks/{task.id}", json={"count_total": 999}, headers=headers)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()["detail"] == "Запрещено редактировать завершенные задачи"

    task = await TaskDataFactory.create_task(status=cfg.TaskStatuses.WORK.value, count_accepted=9, plan_id=plan.id)
    api_response = client.put(f"/api/tasks/{task.id}", json={"count_total": 8}, headers=headers)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()["detail"] == "Количество продукции, которая уже отправлена, больше, чем вы пытаетесь установить в задаче."

    api_response = client.put(f"/api/tasks/{task.id}", json={"count_total": 9}, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.get(id=task.id)
    assert api_response.json()["status"] == cfg.TaskStatuses.DONE == db_response.status
    assert api_response.json()["count_total"] == 9 == db_response.count_total

    api_response = client.put(f"/api/tasks/{task.id}", json={"count_total": 11}, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.get(id=task.id)
    assert api_response.json()["status"] == cfg.TaskStatuses.WORK == db_response.status
    assert api_response.json()["count_total"] == 11 == db_response.count_total

    api_response = client.put(f"/api/tasks/{task.id}", json={"count_total": 10}, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.get(id=task.id)
    assert api_response.json()["status"] == cfg.TaskStatuses.WORK == db_response.status
    assert api_response.json()["count_total"] == 10 == db_response.count_total
    api_response = client.put(f"/api/tasks/{task.id}", json={"start_datetime": "2024-12-10T03:03:03"}, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['start_datetime'] == '2024-12-10T03:03:03'


async def test_update_task_status(client, headers):
    await WorkshopDataFactory.create_workshops()
    await TechcardDataFactory.build_first_techcard()
    task = await TaskDataFactory.create_task(status=cfg.TaskStatuses.WORK.value)
    api_response = client.put(f"/api/tasks/{task.id}/status", json={"status": cfg.TaskStatuses.PAUSED.value}, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.get(id=task.id)
    assert api_response.json()['status'] == cfg.TaskStatuses.PAUSED.value == db_response.status
    api_response = client.put(f"/api/tasks/{task.id}/status", json={"is_started": True}, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.get(id=task.id)
    assert api_response.json()['is_started'] == True == db_response.is_started
    assert timedelta() == db_response.fact_runtime
    api_response = client.put(f"/api/tasks/{task.id}/status", json={"is_started": False}, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.get(id=task.id)
    assert api_response.json()['is_started'] == False == db_response.is_started
    api_response = client.put(f"/api/tasks/{task.id}/status", json={"status": cfg.TaskStatuses.WORK.value}, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.get(id=task.id)
    assert api_response.json()['status'] == cfg.TaskStatuses.WORK.value == db_response.status
    api_response = client.put(f"/api/tasks/{task.id}/status", json={"status": cfg.TaskStatuses.DONE.value}, headers=headers)
    assert api_response.status_code == 422, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == f'Недопустимый статус'


async def test_update_task_plan(client, headers):
    await WorkshopDataFactory.create_workshops()
    await TechcardDataFactory.build_first_techcard()
    plan_1 = await PlanDataFactory.create_plan()
    plan_2 = await PlanDataFactory.create_plan(daily_plan_number=2)
    task = await TaskDataFactory.create_task(status=cfg.TaskStatuses.WORK.value, plan_id=plan_1.id)
    api_response = client.put(f"/api/tasks/{task.id}/plans", json={"plan_id": plan_2.id}, headers=headers)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == 'Недопустимая смена плана'
    task = await TaskDataFactory.create_task( status=cfg.TaskStatuses.ARCHIVE.value, plan_id=plan_1.id)
    api_response = client.put(f"/api/tasks/{task.id}/plans", json={"plan_id": plan_2.id}, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.get(id=task.id)
    assert api_response.json()['plan_id'] == plan_2.id == db_response.plan_id


async def test_update_task_comment(client, headers):
    await WorkshopDataFactory.create_workshops()
    await TechcardDataFactory.build_first_techcard()
    task = await TaskDataFactory.create_task(status=cfg.TaskStatuses.WORK.value)
    assert task.comment==''
    api_response = client.put(f"/api/tasks/{task.id}", json={"comment": "test"}, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['comment'] == 'test'


async def test_get_tasks(client, headers):
    plan = await TaskDataFactory.create_plan_tasks()
    plan_2 = await PlanDataFactory.create_plan(daily_plan_number=2)
    await TaskDataFactory.create_task(status=cfg.TaskStatuses.WORK.value, plan_id=plan_2.id)
    api_response = client.get(f"/api/tasks", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = (await TaskDAO.paginate()).values
    assert api_response.json()['total_stats'] == {'ctn': 0.0, 'kg': 10.0, 'l': 0.0, 'm': 200.0, 'pcg': 0.0, 'psc': 280.0}
    assert len(api_response.json()['values']) == 11 == len(db_response)
    api_response = client.get(f"/api/tasks?plan_id={plan.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = (await TaskDAO.paginate(plan_id=plan.id)).values
    assert len(api_response.json()['values']) == 9 == len(db_response)
    api_response = client.get(f"/api/tasks?without_plan=true", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 11
    api_response = client.get(f"/api/tasks?query=вата", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 7
    await PlanDAO.update(id=plan.id, status=cfg.ProductionStatuses.WORK)
    api_response = client.get(f"/api/tasks?on_going=true", headers=headers)
    assert len(api_response.json()['values']) == 9
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    api_response = client.get(f"/api/tasks?distribution=ВВ Вешки", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 2
    api_response = client.get(f"/api/tasks?shipment_date=2025-02-26", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 2
    await SupplyDAO.create(
        workshop_id=19,
        product_id=api_response.json()['values'][0]['product']['id'],
        distribution=api_response.json()['values'][0]['distribution'],
        count_stock=100
    )
    api_response = client.get(f"/api/tasks?workshop_id=19", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    api_response = client.get(f"/api/tasks?workshop_id=18", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['values'][0]['supply_count_stock'] == 0

    task_id = api_response.json()['values'][0]['id']
    api_response = client.get(f"/api/tasks/{task_id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['supply_count_stock'] == 0
    api_response = client.get(f"/api/tasks/{task_id}?time_distribution=true", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['supply_count_stock'] == 0


async def test_get_tasks_stats(client, headers):
    await UserDataFactory.create_production_manager()
    pm_headers = await AuthDataFactory.get_headers(client, email='productionmanager@productionmanager.ru', password='productionmanager')
    plan = await TaskDataFactory.create_plan_tasks()
    api_response = client.get(f"/api/tasks/{plan.id}/stats", headers=pm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 21


async def test_delete_tasks(client, headers):
    await WorkshopDataFactory.create_workshops()
    await TechcardDataFactory.build_first_techcard()
    task = await TaskDataFactory.create_task(status=cfg.TaskStatuses.WORK.value)
    api_response = client.delete(f"/api/tasks/{task.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_tasks = (await TaskDAO.paginate()).values
    assert len(db_tasks) == 0


async def test_create_task_for_warehouse(client, headers):
    await WorkshopDataFactory.create_workshops()
    product_1 = await ProductDataFactory.create_product('Мука', 'kg', 2, 'МН-0001')
    product_2 = await ProductDataFactory.create_product('Блины', 'kg', 5, 'МН-0002')
    await UserDataFactory.create_workshop_manager(workshop_ids=[16])
    wm_headers = await AuthDataFactory.get_headers(client, email='workshopmanager@workshopmanager.ru', password='workshopmanager')
    plan = await PlanDataFactory.create_plan()

    # test create order(tasks) for warehouse by workshop manager (not exist tasks)
    data = {
        "products_list": [
            {
                "product_id": product_1.id,
                "count": 100
            },
            {
                "product_id": product_2.id,
                "count": 50
            }
        ],
        "workshop_recipient_id": 10,
        "plan_id": plan.id
    }
    api_response = client.put("/api/tasks/reorders", headers=wm_headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.paginate()
    assert len(api_response.json()['values']) == len(db_response.values) == 2
    assert api_response.json()['values'][0]['product']['id'] == product_1.id
    assert api_response.json()['values'][0]['count_total'] == db_response.values[0].count_total == data['products_list'][0]['count']
    assert api_response.json()['values'][0]['workshop_recipient']['id'] == db_response.values[0].workshop_recipient_id == data['workshop_recipient_id']
    assert api_response.json()['values'][0]['plan_id'] == db_response.values[0].plan_id == data['plan_id']
    assert api_response.json()['values'][1]['product']['id'] == product_2.id
    assert api_response.json()['values'][1]['count_total'] == db_response.values[1].count_total == data['products_list'][1]['count']
    assert api_response.json()['values'][1]['workshop_recipient']['id'] == db_response.values[1].workshop_recipient_id == data['workshop_recipient_id']
    assert api_response.json()['values'][1]['plan_id'] == db_response.values[1].plan_id == data['plan_id']

    # test create order(tasks) for warehouse by workshop manager (exist tasks)
    api_response = client.put("/api/tasks/reorders", headers=wm_headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.paginate()
    assert len(api_response.json()['values']) == len(db_response.values) == 2
    assert api_response.json()['values'][0]['product']['id'] == product_1.id
    assert api_response.json()['values'][0]['count_total'] == db_response.values[0].count_total == data['products_list'][0]['count']
    assert api_response.json()['values'][0]['workshop_recipient']['id'] == db_response.values[0].workshop_recipient_id == data['workshop_recipient_id']
    assert api_response.json()['values'][0]['plan_id'] == db_response.values[0].plan_id == data['plan_id']
    assert api_response.json()['values'][1]['product']['id'] == product_2.id
    assert api_response.json()['values'][1]['count_total'] == db_response.values[1].count_total == data['products_list'][1]['count']
    assert api_response.json()['values'][1]['workshop_recipient']['id'] == db_response.values[1].workshop_recipient_id == data['workshop_recipient_id']
    assert api_response.json()['values'][1]['plan_id'] == db_response.values[1].plan_id == data['plan_id']

    # test create tasks for warehouse by workshop manager with different workshop_id
    data['workshop_recipient_id'] = 11
    api_response = client.put('/api/tasks/reorders', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.paginate()
    assert len(api_response.json()['values']) == 2
    assert api_response.json()['values'][0]['count_total'] == data['products_list'][0]['count'] == db_response.values[2].count_total
    assert api_response.json()['values'][1]['count_total'] == data['products_list'][1]['count'] == db_response.values[3].count_total
    db_response = await TaskDAO.paginate()
    assert len(db_response.values) == 4

    # test create task for warehouse by workshop manager with done task in workshop
    task = await TaskDAO.get(id=db_response.values[0].id)
    await TaskDAO.update(
        id=task.id,
        count_shipped=30,
        count_accepted=db_response.values[0].count_total,
        status=cfg.TaskStatuses.DONE
    )
    data = {
        "products_list": [
            {
                "product_id": product_1.id,
                "count": 100
            }
        ],
        "workshop_recipient_id": 10,
        "plan_id": plan.id
    }
    api_response = client.put('/api/tasks/reorders', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await TaskDAO.get(id=task.id)
    assert api_response.json()['values'][0]['id'] == task.id
    assert api_response.json()['values'][0]['status'] == db_response.status == cfg.TaskStatuses.WORK
    assert api_response.json()['values'][0]['count_accepted'] == db_response.count_accepted
    assert api_response.json()['values'][0]['count_total'] == db_response.count_total == 130
    assert api_response.json()['values'][0]['plan_id'] == db_response.plan_id == data['plan_id']


async def test_update_task_order(client, headers):
    await WorkshopDataFactory.create_workshops()
    await TechcardDataFactory.build_first_techcard()
    task = await TaskDataFactory.create_task(status=cfg.TaskStatuses.WORK.value)
    await SupplyDataFactory.create_supply()
    # test update task order
    data = {
      "product_id": 1,
      "workshop_recipient_id": 5,
      "count_reorder": 100,
      "comment": "Reorder"
    }
    api_response = client.put('/api/tasks', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response_1 = await TaskDAO.get(id=task.id)
    assert api_response.json()['count_total'] == task.count_total + data['count_reorder'] == db_response_1.count_total

    data["workshop_recipient_id"] = 4
    api_response = client.put('/api/tasks', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response_2 = await TaskDAO.get(id=api_response.json()['id'])
    assert db_response_1.id != db_response_2.id
    assert api_response.json()['count_total'] == db_response_2.count_total == data['count_reorder']

async def test_delete_task_many(client, headers):
    plan = await TaskDataFactory.create_plan_tasks()
    tasks = await TaskDAO.paginate()
    delete_ids = [tasks.values[0].id, tasks.values[1].id, tasks.values[2].id]
    data = {
        "tasks_ids": delete_ids
    }
    api_response = client.request('DELETE', '/api/tasks', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    deleted_ids = [
        api_response.json()['values'][0]['id'],
        api_response.json()['values'][1]['id'],
        api_response.json()['values'][2]['id']
    ]
    assert sorted(delete_ids) == sorted(deleted_ids)
    new_tasks = await TaskDAO.paginate()
    assert len(new_tasks.values) == len(tasks.values) - 3


async def test_rearrange_tasks(client, headers):
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_third_techcard(
        status=cfg.TechcardStatuses.DONE.value
    )
    plan = await PlanDataFactory.create_plan(execution_date="2024-12-10")
    data = {
        "plan_id": plan.id,
        "techcard_id": techcard.id,
        "count": 20,
        "customer": cfg.Providers.VKUSVILL.value
    }
    response = client.post("/api/orders", headers=headers, json=data)
    assert response.status_code == 200
    response = client.get("/api/tasks?workshop_id=20", headers=headers)
    assert response.status_code == 200
    arrangment = [
        response.json()['values'][1]['id'],
        response.json()['values'][0]['id']
    ]
    tasks_len = len(response.json()['values'])
    data = {
        'arrangement': arrangment,
        'workshop_id': 20,
        'plan_id': plan.id
    }
    response = client.put("/api/tasks/rearrange", headers=headers, json=data)
    assert response.status_code == 200
    assert response.json()['values'][0]['id'] == arrangment[0]
    assert response.json()['values'][1]['id'] == arrangment[1]
    assert len(response.json()['values']) == tasks_len
