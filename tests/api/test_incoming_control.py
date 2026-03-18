from datetime import datetime

from src.incoming_control.dao import IncomingControlDAO, PalletCheckDAO
from src.config import pallet_check_types
from tests.utils import WorkshopDataFactory, ProductDataFactory, \
    PalletCheckTypeDataFactory, IncomingControlDataFactory, \
    PalletCheckDataFactory


async def test_create_incoming_control(client, headers):
    workshop = await WorkshopDataFactory.create_workshop(name='Цех кондитерский')
    product = await ProductDataFactory.create_product(workshop_id=workshop.id)
    pallet_check = await PalletCheckTypeDataFactory.create_pallet_check_types(pallet_check_types)

    data = {
      "product_id": product.id,
      "arrival_date": "2025-03-15",
      "pallet_number": "12-34",
      "vet_san_cert_number": "123-456-7890",
      "count": 20,
      "temperature": 18,
      "pallet_checks": [
        {
          "type_id": pallet_check[0].id,
          "status": True
        },
        {
          "type_id": pallet_check[1].id,
          "status": True
        },
        {
          "type_id": pallet_check[2].id,
          "status": True
        },
        {
          "type_id": pallet_check[3].id,
          "status": False,
          "mismatch_info": "обнаружена плесень"
        }
      ]
    }
    api_response = client.post('/api/incoming-control', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await IncomingControlDAO.get(id=api_response.json()['id'])
    assert api_response.json()['user_creator_id'] == 1 == db_response.user_creator_id
    assert api_response.json()['product_id'] == data['product_id'] == db_response.product_id
    assert api_response.json()['pallet_number'] == data['pallet_number'] == db_response.pallet_number
    assert api_response.json()['vet_san_cert_number'] == data['vet_san_cert_number'] == db_response.vet_san_cert_number
    assert api_response.json()['count'] == data['count'] == db_response.count
    assert api_response.json()['temperature'] == data['temperature'] == db_response.temperature
    assert len(api_response.json()['pallet_checks']) == len(data['pallet_checks']) == len(db_response.pallet_checks)
    assert api_response.json()['pallet_checks'][0]['type_id'] == data['pallet_checks'][0]['type_id'] == db_response.pallet_checks[0].type_id
    assert api_response.json()['pallet_checks'][0]['incoming_control_id'] == api_response.json()['id'] == db_response.pallet_checks[0].incoming_control_id
    assert api_response.json()['pallet_checks'][0]['status'] == data['pallet_checks'][0]['status'] == db_response.pallet_checks[0].status
    assert api_response.json()['pallet_checks'][0]['mismatch_info'] == db_response.pallet_checks[0].mismatch_info == db_response.pallet_checks[0].mismatch_info
    assert api_response.json()['pallet_checks'][0]['check_type']['name'] == pallet_check[0].name == db_response.pallet_checks[0].check_type.name
    assert api_response.json()['pallet_checks'][3]['type_id'] == data['pallet_checks'][3]['type_id'] == db_response.pallet_checks[3].type_id
    assert api_response.json()['pallet_checks'][3]['incoming_control_id'] == api_response.json()['id'] == db_response.pallet_checks[3].incoming_control_id
    assert api_response.json()['pallet_checks'][3]['status'] == data['pallet_checks'][3]['status'] == db_response.pallet_checks[3].status
    assert api_response.json()['pallet_checks'][3]['mismatch_info'] == db_response.pallet_checks[3].mismatch_info == db_response.pallet_checks[3].mismatch_info
    assert api_response.json()['pallet_checks'][3]['check_type']['name'] == pallet_check[3].name == db_response.pallet_checks[3].check_type.name

    api_response = client.post('/api/incoming-control', headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Такой входной контроль уже существует'


async def test_get_incoming_controls(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop(name='Цех кондитерский')
    workshop_2 = await WorkshopDataFactory.create_workshop(name='Цех теста')
    product_1 = await ProductDataFactory.create_product(workshop_id=workshop_1.id, name='test1')
    product_2 = await ProductDataFactory.create_product(workshop_id=workshop_2.id, code="МН-0002", name='test2')
    await PalletCheckTypeDataFactory.create_pallet_check_types(pallet_check_types)
    incoming_control_1 = await IncomingControlDataFactory.create_incoming_control(product_id=product_1.id)
    incoming_control_2 = await IncomingControlDataFactory.create_incoming_control(product_id=product_2.id)

    api_response = client.get('/api/incoming-control', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await IncomingControlDAO.paginate()
    assert api_response.json()['values'][0]['id'] == db_response.values[0].id == incoming_control_1.id
    assert api_response.json()['values'][0]['product_id'] == db_response.values[0].product_id == incoming_control_1.product_id
    assert api_response.json()['values'][1]['id'] == db_response.values[1].id == incoming_control_2.id
    assert api_response.json()['values'][1]['product_id'] == db_response.values[1].product_id == incoming_control_2.product_id
    api_response = client.get('/api/incoming-control?created_date=2025-02-26', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    # Test archive incoming control
    await IncomingControlDAO.update(id=incoming_control_1.id, created_date=datetime(2025, 5, 1))
    api_response = client.get(f"/api/incoming-control?archive=True", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    result = api_response.json()
    assert len(result['values']) == 1


async def test_get_incoming_control(client, headers):
    workshop = await WorkshopDataFactory.create_workshop(name='Цех кондитерский')
    product = await ProductDataFactory.create_product(workshop_id=workshop.id, name='test1')
    check_types = await PalletCheckTypeDataFactory.create_pallet_check_types(pallet_check_types)
    incoming_control = await IncomingControlDataFactory.create_incoming_control(product_id=product.id)
    await PalletCheckDataFactory.create_pallet_check(incoming_control_id=incoming_control.id)

    api_response = client.get(f'/api/incoming-control/{incoming_control.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await IncomingControlDAO.get(id=incoming_control.id)
    assert api_response.json()['id'] == incoming_control.id == db_response.id
    assert api_response.json()['product_id'] == incoming_control.product_id == db_response.product_id
    assert api_response.json()['product']['id'] == incoming_control.product.id == db_response.product.id == product.id
    assert api_response.json()['product']['name'] == incoming_control.product.name == db_response.product.name == product.name
    assert api_response.json()['product']['workshop']['id'] == incoming_control.product.workshop.id == db_response.product.workshop.id == product.workshop.id == workshop.id
    assert api_response.json()['pallet_number'] == incoming_control.pallet_number == db_response.pallet_number
    assert api_response.json()['vet_san_cert_number'] == incoming_control.vet_san_cert_number == db_response.vet_san_cert_number
    assert api_response.json()['count'] == incoming_control.count == db_response.count
    assert api_response.json()['temperature'] == incoming_control.temperature == db_response.temperature
    assert len(api_response.json()['pallet_checks']) == len(db_response.pallet_checks)
    assert api_response.json()['pallet_checks'][0]['id'] == db_response.pallet_checks[0].id == check_types[0].id
    assert api_response.json()['pallet_checks'][1]['id'] == db_response.pallet_checks[1].id == check_types[1].id
    assert api_response.json()['pallet_checks'][2]['id'] == db_response.pallet_checks[2].id == check_types[2].id
    assert api_response.json()['pallet_checks'][3]['id'] == db_response.pallet_checks[3].id == check_types[3].id


async def test_update_incoming_control(client, headers):
    workshop_1 = await WorkshopDataFactory.create_workshop(name='Цех кондитерский')
    workshop_2 = await WorkshopDataFactory.create_workshop(name='Цех теста')
    product_1 = await ProductDataFactory.create_product(workshop_id=workshop_1.id, name='test1')
    product_2 = await ProductDataFactory.create_product(workshop_id=workshop_2.id, code="МН-0002", name='test2')
    await PalletCheckTypeDataFactory.create_pallet_check_types(pallet_check_types)
    incoming_control_1 = await IncomingControlDataFactory.create_incoming_control(product_id=product_1.id)
    incoming_control_2 = await IncomingControlDataFactory.create_incoming_control(product_id=product_1.id, pallet_number = "12-35")
    pallet_checks = await PalletCheckDataFactory.create_pallet_check(incoming_control_id=incoming_control_2.id)

    data = {
        "pallet_number": "12-35"
    }
    api_response = client.put(f'/api/incoming-control/{incoming_control_1.id}', headers=headers, json=data)
    assert api_response.status_code == 409, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Такой входной контроль уже существует'

    data = {
        "pallet_number": "56-78",
        "vet_san_cert_number": "0987-654-32-1",
        "count": 100,
        "temperature": 15,
        "pallet_checks": [
            {
                "id": pallet_checks[0].id,
                "status": False,
                "mismatch_info": "не прошло проверку"
            },
            {
                "id": pallet_checks[3].id,
                "status": True,
                "mismatch_info": None
            }
        ]
    }
    api_response = client.put(f'/api/incoming-control/{incoming_control_2.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await IncomingControlDAO.get(id=incoming_control_2.id)
    assert api_response.json()['id'] == db_response.id == incoming_control_2.id
    assert api_response.json()['pallet_number'] == db_response.pallet_number == data['pallet_number']
    assert api_response.json()['vet_san_cert_number'] == db_response.vet_san_cert_number == data['vet_san_cert_number']
    assert api_response.json()['count'] == db_response.count == data['count']
    assert api_response.json()['temperature'] == db_response.temperature == data['temperature']
    assert len(api_response.json()['pallet_checks']) == len(db_response.pallet_checks)
    assert api_response.json()['pallet_checks'][2]['status'] == db_response.pallet_checks[2].status == data['pallet_checks'][0]['status']
    assert api_response.json()['pallet_checks'][2]['mismatch_info'] == db_response.pallet_checks[2].mismatch_info == data['pallet_checks'][0]['mismatch_info']
    assert api_response.json()['pallet_checks'][3]['status'] == db_response.pallet_checks[3].status == data['pallet_checks'][1]['status']
    assert api_response.json()['pallet_checks'][2]['mismatch_info'] == db_response.pallet_checks[2].mismatch_info == data['pallet_checks'][0]['mismatch_info']


async def test_delete_incoming_control(client, headers):
    workshop = await WorkshopDataFactory.create_workshop(name='Цех кондитерский')
    product = await ProductDataFactory.create_product(workshop_id=workshop.id, name='test1')
    check_types = await PalletCheckTypeDataFactory.create_pallet_check_types(pallet_check_types)
    incoming_control = await IncomingControlDataFactory.create_incoming_control(product_id=product.id)
    await PalletCheckDataFactory.create_pallet_check(incoming_control_id=incoming_control.id)

    db_response = await IncomingControlDAO.paginate()
    assert len(db_response.values) != 0
    db_response = await PalletCheckDAO.paginate()
    assert len(db_response.values) != 0
    api_response = client.delete(f'/api/incoming-control/{incoming_control.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await IncomingControlDAO.paginate()
    assert len(db_response.values) == 0
    db_response = await PalletCheckDAO.paginate()
    assert len(db_response.values) == 0
    assert api_response.json()['id'] == incoming_control.id
    assert api_response.json()['product_id'] == incoming_control.product_id
    assert api_response.json()['product']['id'] == incoming_control.product.id == product.id
    assert api_response.json()['product']['name'] == incoming_control.product.name == product.name
    assert api_response.json()['product']['workshop']['id'] == incoming_control.product.workshop.id == product.workshop.id == workshop.id
    assert api_response.json()['pallet_number'] == incoming_control.pallet_number
    assert api_response.json()['vet_san_cert_number'] == incoming_control.vet_san_cert_number
    assert api_response.json()['count'] == incoming_control.count
    assert api_response.json()['temperature'] == incoming_control.temperature

    api_response = client.delete(f'/api/incoming-control/{incoming_control.id}', headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert api_response.json()['detail'] == 'Входной контроль не существует'


async def test_get_pallet_check(client, headers):
    check_types = await PalletCheckTypeDataFactory.create_pallet_check_types(pallet_check_types)
    api_response = client.get(f'/api/pallet-check/type', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == len(check_types)
    assert api_response.json()['values'][0]['id'] == check_types[0].id
    assert api_response.json()['values'][0]['name'] == check_types[0].name
    assert api_response.json()['values'][1]['id'] == check_types[1].id
    assert api_response.json()['values'][1]['name'] == check_types[1].name
    assert api_response.json()['values'][2]['id'] == check_types[2].id
    assert api_response.json()['values'][2]['name'] == check_types[2].name
    assert api_response.json()['values'][3]['id'] == check_types[3].id
    assert api_response.json()['values'][3]['name'] == check_types[3].name
