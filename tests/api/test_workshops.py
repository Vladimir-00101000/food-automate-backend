from datetime import time, datetime

from src.workshops.dao import WorkshopsDAO
from src.config import workshops as cfg_workshops
from tests.utils import WorkshopDataFactory, UserDataFactory, \
    ProductDataFactory


async def test_create_workshop(client, headers):

    # test create acceptance workshop
    data = {
        "name": "test acceptance workshop",
        "parent_id": None,
        "workshop_type": "acceptanceworkshop"
    }
    api_response = client.post("/api/workshops", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await WorkshopsDAO.get(id=api_response.json()['id'])
    assert db_response is not None
    assert api_response.json()['name'] == db_response.name == data['name']
    assert api_response.json()['parent_id'] == db_response.parent_id == data['parent_id']
    assert api_response.json()['workshop_type'] == db_response.workshop_type == data['workshop_type']
    assert api_response.json()['is_splitting'] == db_response.is_splitting == False
    assert api_response.json()['is_queue'] == db_response.is_queue == False
    assert api_response.json()['start_time'] == time.strftime(db_response.start_time, "%H:%M:%S") == "07:15:00"

    # test create acceptance workshop
    data = {
        "name": "test intermediate workshop",
        "parent_id": api_response.json()['id'],
        "workshop_type": "intermediateworkshop",
        "is_splitting": True,
        "is_queue": True
    }
    api_response = client.post("/api/workshops", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await WorkshopsDAO.get(id=api_response.json()['id'])
    assert db_response is not None
    assert api_response.json()['name'] == db_response.name == data['name']
    assert api_response.json()['parent_id'] == db_response.parent_id == data['parent_id']
    assert api_response.json()['workshop_type'] == db_response.workshop_type == data['workshop_type']
    assert api_response.json()['is_splitting'] == db_response.is_splitting == data['is_splitting']
    assert api_response.json()['is_queue'] == db_response.is_queue == True

    # test create delivery workshop
    data = {
        "name": "test delivery workshop",
        "parent_id": api_response.json()['id'],
        "workshop_type": "deliveryworkshop",
        "start_time": "08:30:00"
    }
    api_response = client.post("/api/workshops", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await WorkshopsDAO.get(id=api_response.json()['id'])
    assert db_response is not None
    assert api_response.json()['name'] == db_response.name == data['name']
    assert api_response.json()['parent_id'] == db_response.parent_id == data['parent_id']
    assert api_response.json()['workshop_type'] == db_response.workshop_type == data['workshop_type']
    assert api_response.json()['start_time'] == time.strftime(db_response.start_time, "%H:%M:%S") == data['start_time']


async def test_get_all_workshops(client, headers):
    await WorkshopDataFactory.create_workshops()

    # test get workshops
    api_response = client.get("api/workshops", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert isinstance(api_response.json()['values'], list)
    assert api_response.json()['total'] == len(cfg_workshops)

    # test get workshops with query
    api_response = client.get("api/workshops?query=цех", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert isinstance(api_response.json()['values'], list)
    assert api_response.json()['total'] == 9


async def test_update_workshop(client, headers):
    acceptance_workshop = await WorkshopDataFactory.create_workshop()
    intermediate_workshop = await WorkshopDataFactory.create_workshop(name='second workshop', workshop_type='intermediateworkshop')

    # test update intermediate workshop
    data = {
        "name": "new workshop",
        "parent_id": acceptance_workshop.id,
        "workshop_type": "acceptanceworkshop"
    }
    api_response = client.put(f'/api/workshops/{intermediate_workshop.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await WorkshopsDAO.get(id=intermediate_workshop.id)
    assert api_response.json()['name'] == db_response.name == data['name']
    assert api_response.json()['parent_id'] == db_response.parent_id == data['parent_id']
    assert api_response.json()['workshop_type'] == db_response.workshop_type == data['workshop_type']
    assert api_response.json()['start_time'] == time.strftime(db_response.start_time, "%H:%M:%S") == "07:15:00"
    assert api_response.json()['is_splitting'] == db_response.is_splitting == False
    assert api_response.json()['is_queue'] == db_response.is_queue == False

    # test update acceptance workshop
    data = {
        "name": "another new workshop",
        "parent_id": intermediate_workshop.id,
        "workshop_type": "intermediateworkshop",
        "is_splitting": True,
        "start_time": "08:30:00",
        "is_queue": True
    }
    api_response = client.put(f'/api/workshops/{acceptance_workshop.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await WorkshopsDAO.get(id=acceptance_workshop.id)
    assert api_response.json()['name'] == db_response.name == data['name']
    assert api_response.json()['parent_id'] == db_response.parent_id == data['parent_id']
    assert api_response.json()['workshop_type'] == db_response.workshop_type == data['workshop_type']
    assert api_response.json()['is_splitting'] == db_response.is_splitting == data['is_splitting']
    assert api_response.json()['start_time'] == time.strftime(db_response.start_time, "%H:%M:%S") == "08:30:00"
    assert api_response.json()['is_queue'] == db_response.is_queue == True


async def test_get_workshop(client, headers):
    acceptance_workshop = await WorkshopDataFactory.create_workshop()
    intermediate_workshop = await WorkshopDataFactory.create_workshop(name='second workshop', parent_id=acceptance_workshop.id, workshop_type='intermediateworkshop')
    workshop_manager = await UserDataFactory.create_workshop_manager(workshop_ids=[1])
    product = await ProductDataFactory.create_product(workshop_id=1)

    # test get workshop
    api_response = client.get(f"api/workshops/{acceptance_workshop.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()["managers"] == [{
      "id": workshop_manager.id,
      "email": workshop_manager.email,
      "phone": workshop_manager.phone,
      "fio": workshop_manager.fio,
      "role": workshop_manager.role
    }]
    assert api_response.json()['products'] == [{
        "id": product.id,
        "name": product.name,
        "code": product.code,
        "measure": product.measure
    }]
    assert api_response.json()['structure'] == [{
        "id": intermediate_workshop.id,
        "name": intermediate_workshop.name,
        "parent_id": intermediate_workshop.parent_id,
        "workshop_type": intermediate_workshop.workshop_type,
        "is_splitting": False,
        "is_queue": False,
        "start_time": "07:15:00",
        "parent_workshop": {
            "id": intermediate_workshop.parent_workshop.id,
            "name": intermediate_workshop.parent_workshop.name,
            "parent_id": intermediate_workshop.parent_workshop.parent_id,
            "workshop_type": intermediate_workshop.parent_workshop.workshop_type,
            "is_splitting": intermediate_workshop.is_splitting,
            "is_queue": intermediate_workshop.is_queue,
            "start_time": "07:15:00",
        } if intermediate_workshop.parent_id else None
    }]
    assert api_response.json()['is_splitting'] == False
    assert api_response.json()['start_time'] == "07:15:00"


async def test_delete_workshop(client, headers):
    workshop = await WorkshopDataFactory.create_workshop()

    api_response = client.delete(f'/api/workshops/{workshop.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['id'] == workshop.id
    assert api_response.json()['name'] == workshop.name
    assert api_response.json()['parent_id'] == workshop.parent_id
    assert api_response.json()['workshop_type'] == workshop.workshop_type
    assert api_response.json()['is_splitting'] == False
    assert api_response.json()['start_time'] == "07:15:00"
    db_response = await WorkshopsDAO.paginate(id=workshop.id)
    assert db_response.values == []
