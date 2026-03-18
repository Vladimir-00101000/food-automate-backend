from datetime import datetime
from uuid import UUID
from src.config import Config as cfg
from src.tasting_list.dao import TastingListDAO
from src.tasting_list.schemas import TastingListRequest, TastingListUpdateRequest
from tests.utils import AuthDataFactory, TechcardDataFactory, \
    WorkshopDataFactory, UserDataFactory, InspectionDataFactory


async def test_create_tasting_list(client, headers):
    await InspectionDataFactory.create_bucket()
    # Setup test data
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.create_techcard(name='Карамельный торт', status=cfg.TechcardStatuses.WORK.value, normal_weight=3)
    user = await UserDataFactory.create_quality_control_manager()
    qcm_headers = await AuthDataFactory.get_headers(client, email=user.email, password="qualitycontrolmanager")
    
    # Test creating a tasting list
    data: TastingListRequest = {
        "techcard_id": techcard.id,
        "appearance": 8,
        "flavour": 9,
        "consinstution": 7,
        "organoleptics": 8,
        "mismatch_info": "Небольшие замечания по текстуре",
        "weight": 9.4,
        "photo_names": ['world.png', 'car.jpeg']
    }
    
    api_response = client.post("/api/tasting-list", headers=qcm_headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    
    # Verify response data
    response_data = api_response.json()
    assert response_data['techcard']['id'] == techcard.id
    assert response_data['techcard']['normal_weight'] == 3
    assert response_data['appearance'] == data['appearance']
    assert response_data['flavour'] == data['flavour']
    assert response_data['consinstution'] == data['consinstution']
    assert response_data['organoleptics'] == data['organoleptics']
    assert response_data['mismatch_info'] == data['mismatch_info']
    assert 'user' in response_data
    assert 'created_date' in response_data
    
    # Verify database record
    db_response = await TastingListDAO.get_by_id(tasting_list_id=response_data['id'])
    assert db_response.techcard_id == techcard.id
    assert db_response.appearance == data['appearance']
    assert db_response.flavour == data['flavour']
    assert db_response.consinstution == data['consinstution']
    assert db_response.organoleptics == data['organoleptics']
    assert db_response.mismatch_info == data['mismatch_info']
    
    # Test creating with invalid techcard_id
    data['techcard_id'] = 999
    api_response = client.post("/api/tasting-list", headers=qcm_headers, json=data)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json() == {"detail": 'Технологическая карта не существует'}


async def test_update_tasting_list(client, headers):
    await InspectionDataFactory.create_bucket()
    # Setup test data
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.create_techcard(name='Шоколадный пирог', status=cfg.TechcardStatuses.WORK.value)
    user = await UserDataFactory.create_quality_control_manager()
    qcm_headers = await AuthDataFactory.get_headers(client, email=user.email, password="qualitycontrolmanager")
    
    data = TastingListRequest(**{
        "techcard_id": techcard.id,
        "appearance": 8,
        "flavour": 9,
        "consinstution": 7,
        "organoleptics": 8,
        "mismatch_info": "Небольшие замечания по текстуре"
    })

    tasting_list = await TastingListDAO.create_tasting_list(
        current_user=user,
        tasting_list_data=data
    )
    
    # Test updating a tasting list
    update_data: TastingListUpdateRequest = {
        "appearance": 9,
        "flavour": 9,
        "consinstution": 8,
        "organoleptics": 9,
        "mismatch_info": "Обновленные замечания",
        "wight": 8.1
    }
    
    api_response = client.put(f"/api/tasting-list/{tasting_list.id}", headers=qcm_headers, json=update_data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    
    # Verify response data
    response_data = api_response.json()
    assert response_data['appearance'] == update_data['appearance']
    assert response_data['flavour'] == update_data['flavour']
    assert response_data['consinstution'] == update_data['consinstution']
    assert response_data['organoleptics'] == update_data['organoleptics']
    assert response_data['mismatch_info'] == update_data['mismatch_info']
    assert response_data['techcard']['id'] == techcard.id  # Should remain unchanged
    
    # Verify database record
    db_response = await TastingListDAO.get_by_id(tasting_list_id=tasting_list.id)
    assert db_response.appearance == update_data['appearance']
    assert db_response.flavour == update_data['flavour']
    assert db_response.consinstution == update_data['consinstution']
    assert db_response.organoleptics == update_data['organoleptics']
    assert db_response.mismatch_info == update_data['mismatch_info']
    
    # Test updating a non-existent tasting list
    api_response = client.put(f"/api/tasting-list/{UUID('00000000-0000-0000-0000-000000000000')}", headers=qcm_headers, json=update_data)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json() == {"detail": 'Дегустационный лист не существует'}


async def test_get_tasting_lists(client, headers):
    await InspectionDataFactory.create_bucket()
    # Setup test data
    await WorkshopDataFactory.create_workshops()
    techcard1 = await TechcardDataFactory.create_techcard(name='Яблочный пирог', status=cfg.TechcardStatuses.WORK.value)
    techcard2 = await TechcardDataFactory.create_techcard(name='Вишневый пирог', status=cfg.TechcardStatuses.WORK.value)
    user = await UserDataFactory.create_quality_control_manager()
    qcm_headers = await AuthDataFactory.get_headers(client, email=user.email, password="qualitycontrolmanager")

    data1 = TastingListRequest(**{
        "techcard_id": techcard1.id,
        "appearance": 8,
        "flavour": 9,
        "consinstution": 7,
        "organoleptics": 8,
        "mismatch_info": "Тестовые замечания",
        "weight": 5.7
    })
    data2 = TastingListRequest(**{
        "techcard_id": techcard2.id,
        "appearance": 7,
        "flavour": 8,
        "consinstution": 8,
        "organoleptics": 7,
        "mismatch_info": "Тестовые замечания"
    })
    data3 = TastingListRequest(**{
        "techcard_id": techcard1.id,
        "appearance": 9,
        "flavour": 9,
        "consinstution": 8,
        "organoleptics": 9,
        "mismatch_info": "Тестовые замечания"
    })
    
    tasting1 = await TastingListDAO.create_tasting_list(
        current_user=user,
        tasting_list_data=data1
    )
    await TastingListDAO.create_tasting_list(
        current_user=user,
        tasting_list_data=data2
    )
    await TastingListDAO.create_tasting_list(
        current_user=user,
        tasting_list_data=data3
    )
    
    # Test getting all tasting lists
    api_response = client.get("/api/tasting-list", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    result = api_response.json()
    assert result['page'] == 1
    assert len(result['values']) == 3

    api_response = client.get("/api/tasting-list?created_date=2020-05-15", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 0

    api_response = client.get("/api/tasting-list?user_creator_id=1", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 0

    api_response = client.get("/api/tasting-list?user_creator_id=2", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 3

    # Test filtering by techcard_id
    api_response = client.get(f"/api/tasting-list?techcard_id={techcard1.id}", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    result = api_response.json()
    assert len(result['values']) == 2
    for item in result['values']:
        assert item['techcard']['id'] == techcard1.id
    
    # Test search query (assuming search works on techcard name)
    api_response = client.get("/api/tasting-list?query=яблочный", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    result = api_response.json()
    assert len(result['values']) > 0
    for item in result['values']:
        assert "яблочный" in item['techcard']['name'].lower()
    
    # Test sorting by techcard name (alphabetical)
    api_response = client.get("/api/tasting-list?alphabet_sort=true", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    result = api_response.json()
    names = [item['techcard']['name'] for item in result['values']]
    assert names == sorted(names)
    
    # Test reverse sorting
    api_response = client.get("/api/tasting-list?alphabet_sort=false", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    result = api_response.json()
    names = [item['techcard']['name'] for item in result['values']]
    assert names == sorted(names, reverse=True)

    # Test archive tasting-list
    await TastingListDAO.update(id=tasting1.id, created_date=datetime(2025, 5, 1))
    api_response = client.get(f"/api/tasting-list?archive=True", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    result = api_response.json()
    assert len(result['values']) == 1


async def test_get_tasting_list(client, headers):
    await InspectionDataFactory.create_bucket()
    # Setup test data
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.create_techcard(name='Клубничный торт', status=cfg.TechcardStatuses.WORK.value)
    user = await UserDataFactory.create_quality_control_manager()
    qcm_headers = await AuthDataFactory.get_headers(client, email=user.email, password="qualitycontrolmanager")

    data = TastingListRequest(**{
        "techcard_id": techcard.id,
        "appearance": 8,
        "flavour": 9,
        "consinstution": 7,
        "organoleptics": 8,
        "mismatch_info": "Тестовые замечания"
    })
    
    tasting_list = await TastingListDAO.create_tasting_list(
        current_user=user,
        tasting_list_data=data
    )
    
    # Test getting a specific tasting list
    api_response = client.get(f"/api/tasting-list/{tasting_list.id}", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    
    # Verify response data
    response_data = api_response.json()
    assert response_data['id'] == str(tasting_list.id)
    assert response_data['techcard']['id'] == techcard.id
    assert response_data['techcard']['name'] == techcard.name
    assert response_data['user']['id'] == user.id
    assert response_data['appearance'] == tasting_list.appearance
    assert response_data['flavour'] == tasting_list.flavour
    assert response_data['consinstution'] == tasting_list.consinstution
    assert response_data['organoleptics'] == tasting_list.organoleptics
    assert response_data['mismatch_info'] == tasting_list.mismatch_info
    
    # Test getting a non-existent tasting list
    api_response = client.get(f"/api/tasting-list/{UUID('00000000-0000-0000-0000-000000000000')}", headers=qcm_headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json() == {"detail": 'Дегустационный лист не существует'}


async def test_delete_tasting_list(client, headers):
    await InspectionDataFactory.create_bucket()
    # Setup test data
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.create_techcard(name='Медовый торт', status=cfg.TechcardStatuses.WORK.value)
    user = await UserDataFactory.create_quality_control_manager()
    qcm_headers = await AuthDataFactory.get_headers(client, email=user.email, password="qualitycontrolmanager")

    data = TastingListRequest(**{
        "techcard_id": techcard.id,
        "appearance": 8,
        "flavour": 9,
        "consinstution": 7,
        "organoleptics": 8,
        "mismatch_info": "Тестовые замечания"
    })
    
    tasting_list = await TastingListDAO.create_tasting_list(
        current_user=user,
        tasting_list_data=data
    )
    
    # Verify tasting list exists before deletion
    api_response = client.get(f"/api/tasting-list/{tasting_list.id}", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    
    # Test deleting a tasting list
    api_response = client.delete(f"/api/tasting-list/{tasting_list.id}", headers=qcm_headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    
    # Verify response data
    response_data = api_response.json()
    assert response_data['id'] == str(tasting_list.id)
    assert response_data['techcard']['id'] == techcard.id
    assert response_data['user']['id'] == user.id
    assert response_data['appearance'] == tasting_list.appearance
    assert response_data['flavour'] == tasting_list.flavour
    
    # Verify tasting list no longer exists
    api_response = client.get(f"/api/tasting-list/{tasting_list.id}", headers=qcm_headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json() == {"detail": 'Дегустационный лист не существует'}
    
    # Test deleting a non-existent tasting list
    api_response = client.delete(f"/api/tasting-list/{UUID('00000000-0000-0000-0000-000000000000')}", headers=qcm_headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json() == {"detail": 'Дегустационный лист не существует'}