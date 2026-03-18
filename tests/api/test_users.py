from src.users.dao import UsersDAO
from src.workshops.dao import WorkshopMappingDAO
from tests.utils import WorkshopDataFactory, UserDataFactory
from src.config import Config as cfg


async def test_create_different_users(client, headers):

    # test create admin
    data = {
        "email": "admin@admin.ru",
        "password": "admin",
        "fio": "test",
        "phone": "+71234567890",
        "role": "admin"
    }
    api_response = client.post("/api/users", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await UsersDAO.get(id=api_response.json()['id'])
    assert api_response.json()['email'] == db_response.email == data['email']
    assert api_response.json()['fio'] == db_response.fio == data['fio']
    assert api_response.json()['phone'] == db_response.phone == data['phone']
    assert api_response.json()['role'] == db_response.role == data['role']

    # test create workshop manager
    await WorkshopDataFactory.create_workshops()

    data = {
        "email": "workshopmanager@workshopmanager.ru",
        "password": "workshopmanager",
        "fio": "test",
        "phone": "+71234567890",
        "workshop_ids": [1, 2, 3],
        "role": "workshopmanager"
    }
    api_response = client.post("/api/users", headers=headers, json=data)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == "Пользователь с таким ФИО уже существует"
    data['fio'] = 'testov'
    api_response = client.post("/api/users", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await UsersDAO.get(id=api_response.json()['id'])
    assert api_response.json()['email'] == db_response.email == data['email']
    assert api_response.json()['fio'] == db_response.fio == data['fio']
    assert api_response.json()['phone'] == db_response.phone == data['phone']
    assert api_response.json()['workshops'] == [
        {
            'id': workshop.id,
            'name': workshop.name,
            'parent_id': workshop.parent_id,
            'workshop_type': workshop.workshop_type,
            'is_splitting': False,
            "is_queue": False,
            'start_time': "07:15:00",
            "parent_workshop": {
                "id": workshop.parent_workshop.id,
                "name": workshop.parent_workshop.name,
                "parent_id": workshop.parent_workshop.parent_id,
                "workshop_type": workshop.parent_workshop.workshop_type,
                "is_splitting": workshop.is_splitting,
                "is_queue": workshop.is_queue,
                "start_time": "07:15:00",
            } if workshop.parent_id else None
        } for workshop in db_response.workshops]
    assert api_response.json()['role'] == db_response.role == data['role']

    # test create quality control manager
    data = {
        "email": "qualitycontrolmanager@qualitycontrolmanager.ru",
        "password": "qualitycontrolmanager",
        "fio": "testiv",
        "phone": "+71234567890",
        "role": "qualitycontrolmanager"
    }
    api_response = client.post("/api/users", headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await UsersDAO.get(id=api_response.json()['id'])
    assert api_response.json()['email'] == db_response.email == data['email']
    assert api_response.json()['fio'] == db_response.fio == data['fio']
    assert api_response.json()['phone'] == db_response.phone == data['phone']
    assert api_response.json()['role'] == db_response.role == data['role']


async def test_get_all_users(client, headers):
    await WorkshopDataFactory.create_workshops()
    await UserDataFactory.create_admin()
    await UserDataFactory.create_workshop_manager()
    await UserDataFactory.create_quality_control_manager()

    # test get all users
    api_response = client.get("api/users", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = (await UsersDAO.user_paginate()).values
    assert isinstance(api_response.json()['values'], list)
    assert len(api_response.json()["values"]) == 4
    assert api_response.json()['values'][0]['email'] == db_response[0].email
    assert api_response.json()['values'][1]['email'] == db_response[1].email
    assert api_response.json()['values'][2]['email'] == db_response[2].email
    assert api_response.json()['values'][2]['workshops'] == [{
        'id': workshop.id,
        'name': workshop.name,
        'parent_id': workshop.parent_id,
        'workshop_type': workshop.workshop_type
    } for workshop in db_response[2].workshops]
    assert api_response.json()['values'][3]['email'] == db_response[3].email

    # test get all users with query
    api_response = client.get("api/users?query=manager", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert isinstance(api_response.json()['values'], list)
    assert len(api_response.json()["values"]) == 2
    assert api_response.json()['values'][0]['id'] == db_response[2].id
    assert api_response.json()['values'][1]['id'] == db_response[3].id
    # test get all users with role
    api_response = client.get("api/users?role=admin", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert isinstance(api_response.json()['values'], list)
    assert len(api_response.json()["values"]) == 2
    assert api_response.json()['values'][0]['id'] == db_response[0].id
    assert api_response.json()['values'][1]['id'] == db_response[1].id
    # test get all users with workshop_id
    api_response = client.get("api/users?workshop_id=2", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert isinstance(api_response.json()['values'], list)
    assert len(api_response.json()["values"]) == 1
    assert api_response.json()['values'][0]['id'] == db_response[3].id


async def test_update_user(client, headers):
    await WorkshopDataFactory.create_workshops()
    administrator = await UserDataFactory.create_admin()
    workshop_manager = await UserDataFactory.create_workshop_manager()

    # test update admin
    data = {
        "email": "admin2@admin2.ru",
        "phone": "+79999999999",
        "fio": "new admin fio",
        "workshop_ids": [1, 2, 3],
        "role": 'workshopmanager'
    }
    api_response = client.put(f"api/users/{administrator.id}", json=data, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await UsersDAO.get(id=administrator.id)
    assert api_response.json()['email'] == db_response.email == data['email']
    assert api_response.json()['phone'] == db_response.phone == data['phone']
    assert api_response.json()['fio'] == db_response.fio == data['fio']
    assert api_response.json()['workshops'] == [{
        'id': workshop.id,
        'name': workshop.name,
        'parent_id': workshop.parent_id,
        'workshop_type': workshop.workshop_type,
        'is_splitting': False,
        "is_queue": False,
        'start_time': "07:15:00",
        "parent_workshop": {
            "id": workshop.parent_workshop.id,
            "name": workshop.parent_workshop.name,
            "parent_id": workshop.parent_workshop.parent_id,
            "workshop_type": workshop.parent_workshop.workshop_type,
            "is_splitting": workshop.is_splitting,
            "is_queue": workshop.is_queue,
            "start_time": "07:15:00",
        } if workshop.parent_id else None
    } for workshop in db_response.workshops]
    assert api_response.json()['role'] == db_response.role == data['role']

    # test update workshopmanager
    data = {
        "email": "workshopmanager2@workshopmanager2.ru",
        "phone": "+79999999999",
        "fio": "new workshopmanager fio",
        "role": 'admin'
    }
    api_response = client.put(f"api/users/{workshop_manager.id}", json=data, headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await UsersDAO.get(id=workshop_manager.id)
    assert api_response.json()['email'] == db_response.email == data['email']
    assert api_response.json()['phone'] == db_response.phone == data['phone']
    assert api_response.json()['fio'] == db_response.fio == data['fio']
    assert api_response.json()['workshops'] == []
    assert api_response.json()['role'] == db_response.role == data['role']


async def test_get_user(client, headers):
    await WorkshopDataFactory.create_workshops()
    administrator = await UserDataFactory.create_admin()
    workshop_manager = await UserDataFactory.create_workshop_manager()

    # test get admin
    api_response = client.get(f"api/users/{administrator.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await UsersDAO.get(id=administrator.id)
    assert api_response.json()['email'] == db_response.email
    assert api_response.json()['phone'] == db_response.phone
    assert api_response.json()['fio'] == db_response.fio
    assert api_response.json()['workshops'] == []
    assert api_response.json()['role'] == db_response.role

    # test get workshop manager
    api_response = client.get(f"api/users/{workshop_manager.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await UsersDAO.get(id=workshop_manager.id)
    assert api_response.json()['email'] == db_response.email
    assert api_response.json()['phone'] == db_response.phone
    assert api_response.json()['fio'] == db_response.fio
    assert api_response.json()['workshops'] == [{
        'id': workshop.id,
        'name': workshop.name,
        'parent_id': workshop.parent_id,
        'workshop_type': workshop.workshop_type,
        'is_splitting': False,
        "is_queue": False,
        'start_time': "07:15:00",
        "parent_workshop": {
            "id": workshop.parent_workshop.id,
            "name": workshop.parent_workshop.name,
            "parent_id": workshop.parent_workshop.parent_id,
            "workshop_type": workshop.parent_workshop.workshop_type,
            "is_splitting": workshop.is_splitting,
            "is_queue": workshop.is_queue,
            "start_time": "07:15:00",
        } if workshop.parent_id else None
    } for workshop in db_response.workshops]
    assert api_response.json()['role'] == db_response.role


async def test_delete_user(client, headers):
    await WorkshopDataFactory.create_workshops()
    administrator = await UserDataFactory.create_admin()
    workshop_manager = await UserDataFactory.create_workshop_manager()

    # test delete admin
    api_response = client.delete(f"api/users/{administrator.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['email'] == administrator.email
    assert api_response.json()['phone'] == administrator.phone
    assert api_response.json()['fio'] == administrator.fio
    assert api_response.json()['workshops'] == []
    assert api_response.json()['role'] == administrator.role
    db_response = await UsersDAO.paginate(id=administrator.id)
    assert db_response.values == []

    # test delete workshop manager
    api_response = client.delete(f"api/users/{workshop_manager.id}", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['email'] == workshop_manager.email
    assert api_response.json()['phone'] == workshop_manager.phone
    assert api_response.json()['fio'] == workshop_manager.fio
    assert len(api_response.json()['workshops']) == 3
    assert api_response.json()['role'] == workshop_manager.role
    db_response = await UsersDAO.paginate(id=workshop_manager.id)
    assert db_response.values == []
    db_response = (await WorkshopMappingDAO.paginate()).values
    assert  db_response == db_response


async def test_get_all_roles(client, headers):

    api_response = client.get("api/roles", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert isinstance(api_response.json()["roles"], list), 'Вернулся не список'
    assert len(api_response.json()["roles"]) == 4, 'Неправильное количество ролей'
    assert api_response.json() == {
            "roles": [
                {"en_name": role}
                for role in cfg.UserRoles
            ]
        }
