from uuid import uuid4

from src.customer.dao import CustomerDAO
from tests.utils import CustomerDataFactory


async def test_create_customer(client, headers):
    data = {
        "name": "ООО Ромашка"
    }
    api_response = client.post('/api/customer/', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    db_customer = await CustomerDAO.get(id=api_response.json()['id'])
    assert api_response.json()['name'] == data['name'] == db_customer.name
    assert api_response.json()['id'] == str(db_customer.id)


async def test_get_customers(client, headers):
    customer_1 = await CustomerDataFactory.create_customer(name='ООО Альфа')
    customer_2 = await CustomerDataFactory.create_customer(name='ИП Бета')
    customer_3 = await CustomerDataFactory.create_customer(name='ЗАО Гамма')

    api_response = client.get('/api/customer/', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    db_response = (await CustomerDAO.paginate()).values
    assert len(api_response.json()['values']) == len(db_response) == 3
    assert api_response.json()['total'] == 3
    assert api_response.json()['page'] == 1
    assert api_response.json()['pages'] == 1

    # Проверяем, что все созданные заказчики есть в ответе
    response_names = [customer['name'] for customer in api_response.json()['values']]
    assert customer_1.name in response_names
    assert customer_2.name in response_names
    assert customer_3.name in response_names


async def test_get_customer(client, headers):
    customer = await CustomerDataFactory.create_customer(name='ООО Тестовая компания')

    api_response = client.get(f'/api/customer/{customer.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    db_customer = await CustomerDAO.get(id=customer.id)
    assert api_response.json()['id'] == str(db_customer.id) == str(customer.id)
    assert api_response.json()['name'] == db_customer.name == customer.name

    # Проверка на несуществующий ID
    non_existent_id = uuid4()
    api_response = client.get(f'/api/customer/{non_existent_id}', headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert 'не существует' in api_response.json()['detail'] or 'not found' in api_response.json()['detail'].lower()


async def test_update_customer(client, headers):
    customer = await CustomerDataFactory.create_customer(name='Старое название')

    data = {
        'name': 'Новое название ООО'
    }
    api_response = client.put(f'/api/customer/{customer.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    db_customer = await CustomerDAO.get(id=customer.id)
    assert api_response.json()['name'] == data['name'] == db_customer.name
    assert api_response.json()['id'] == str(customer.id)

    # Проверка на несуществующий ID
    non_existent_id = uuid4()
    api_response = client.put(f'/api/customer/{non_existent_id}', headers=headers, json=data)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert 'не существует' in api_response.json()['detail'] or 'not found' in api_response.json()['detail'].lower()


async def test_delete_customer(client, headers):
    customer = await CustomerDataFactory.create_customer(name='Компания для удаления')

    api_response = client.delete(f'/api/customer/{customer.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['name'] == customer.name
    assert api_response.json()['id'] == str(customer.id)

    # Проверяем, что заказчик удален из БД
    db_customers = (await CustomerDAO.paginate()).values
    assert len(db_customers) == 0

    # Проверка повторного удаления
    api_response = client.delete(f'/api/customer/{customer.id}', headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert 'не существует' in api_response.json()['detail'] or 'not found' in api_response.json()['detail'].lower()
