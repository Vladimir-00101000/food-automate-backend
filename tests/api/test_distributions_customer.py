from uuid import uuid4

from src.customer.dao import CustomerDAO
from src.distribution_customer.dao import DistributionCustomerDAO
from tests.utils import CustomerDataFactory, DistributionCustomerDataFactory


async def test_create_distribution_customer(client, headers):
    # Сначала создаем заказчика
    customer = await CustomerDataFactory.create_customer(
        name='ООО Тестовая компания')
    customer_id = str(customer.id)
    data = {
        "name": "ВВ Домодедово"
    }
    api_response = client.post(f'/api/customer/{customer_id}/distribution/', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    db_distribution_customer = await DistributionCustomerDAO.get(id=api_response.json()['id'])
    assert api_response.json()['name'] == data['name'] == db_distribution_customer.name
    assert api_response.json()['customer_id'] == customer_id == str(db_distribution_customer.customer_id)
    assert api_response.json()['id'] == str(db_distribution_customer.id)

    # Проверка с несуществующим customer_id
    data_invalid = {
        "name": "Тестовое распределение"
    }
    api_response = client.post(f'/api/customer/{str(uuid4())}/distribution/', headers=headers, json=data_invalid)
    assert api_response.status_code == 404 or api_response.status_code == 400, 'Должна быть ошибка при несуществующем customer_id'


async def test_get_distribution_customers_by_customer_id(client, headers):
    # Создаем заказчиков
    customer_1 = await CustomerDataFactory.create_customer(name='ООО Альфа')
    customer_1_id = str(customer_1.id)
    customer_2 = await CustomerDataFactory.create_customer(name='ООО Бета')
    customer_2_id = str(customer_2.id)

    # Создаем распределения для первого заказчика
    dist_1 = await DistributionCustomerDataFactory.create_distribution_customer(
        customer_id=customer_1.id,
        name='ВВ Вешки'
    )
    dist_2 = await DistributionCustomerDataFactory.create_distribution_customer(
        customer_id=customer_1.id,
        name='ВВ Химки'
    )
    dist_3 = await DistributionCustomerDataFactory.create_distribution_customer(
        customer_id=customer_1.id,
        name='ВВ Щелково'
    )

    # Создаем распределение для второго заказчика
    dist_4 = await DistributionCustomerDataFactory.create_distribution_customer(
        customer_id=customer_2.id,
        name='Перекресток Центральный'
    )

    # Получаем распределения для первого заказчика
    api_response = client.get(f'/api/customer/{customer_1.id}/distribution', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    assert len(api_response.json()['values']) == 3
    assert api_response.json()['total'] == 3
    assert api_response.json()['page'] == 1
    assert api_response.json()['pages'] == 1

    # Проверяем, что все распределения первого заказчика есть в ответе
    response_names = [dist['name'] for dist in api_response.json()['values']]
    assert dist_1.name in response_names
    assert dist_2.name in response_names
    assert dist_3.name in response_names
    assert dist_4.name not in response_names  # Распределение второго заказчика не должно быть в списке

    # Проверяем customer_id в ответе
    for dist in api_response.json()['values']:
        assert dist['customer_id'] == customer_1_id

    # Получаем распределения для второго заказчика
    api_response = client.get(f'/api/customer/{customer_2_id}/distribution/', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1
    assert api_response.json()['values'][0]['name'] == dist_4.name

    # Проверка с несуществующим customer_id
    api_response = client.get(f'/api/customer/{uuid4()}/distribution', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 0
    assert api_response.json()['total'] == 0


async def test_update_distribution_customer(client, headers):
    customer = await CustomerDataFactory.create_customer(name='ООО Обновление')
    customer_id = str(customer.id)
    dist_customer = await DistributionCustomerDataFactory.create_distribution_customer(
        customer_id=customer.id,
        name='Старое название'
    )

    data = {
        'name': 'Новое название распределения'
    }
    api_response = client.put(f'/api/customer/{customer_id}/distribution/{dist_customer.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    db_distribution_customer = await DistributionCustomerDAO.get(id=dist_customer.id)
    assert api_response.json()['name'] == data['name'] == db_distribution_customer.name
    assert api_response.json()['id'] == str(dist_customer.id)
    assert api_response.json()['customer_id'] == customer_id

    # Проверка на несуществующий ID
    non_existent_id = uuid4()
    api_response = client.put(f'/api/customer/{customer_id}/distribution/{non_existent_id}', headers=headers, json=data)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert 'не существует' in api_response.json()['detail'] or 'not found' in api_response.json()['detail'].lower()


async def test_delete_distribution_customer(client, headers):
    customer = await CustomerDataFactory.create_customer(name='ООО Удаление')
    customer_id = str(customer.id)
    dist_customer = await DistributionCustomerDataFactory.create_distribution_customer(customer_id=customer.id, name='Распределение для удаления')

    api_response = client.delete(f'/api/customer/{customer_id}/distribution/{dist_customer.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['name'] == dist_customer.name
    assert api_response.json()['id'] == str(dist_customer.id)
    assert api_response.json()['customer_id'] == customer_id

    # Проверяем, что распределение удалено из БД
    db_distributions = (await DistributionCustomerDAO.paginate(customer_id=customer_id)).values
    assert len(db_distributions) == 0

    # Проверяем, что заказчик все еще существует
    db_customer = await CustomerDAO.get(id=customer_id)
    assert db_customer is not None
    assert db_customer.name == customer.name

    # Проверка повторного удаления
    api_response = client.delete(f'/api/customer/{customer_id}/distribution/{dist_customer.id}', headers=headers)
    assert api_response.status_code == 404, 'Неправильный код ошибки'
    assert 'не существует' in api_response.json()['detail'] or 'not found' in api_response.json()['detail'].lower()


async def test_cascade_operations(client, headers):
    """Тест на связанные операции между Customer и DistributionCustomer"""
    customer = await CustomerDataFactory.create_customer(name='ООО Каскад')

    # Создаем несколько распределений
    dist_1 = await DistributionCustomerDataFactory.create_distribution_customer(
        customer_id=customer.id,
        name='Распределение 1'
    )
    dist_2 = await DistributionCustomerDataFactory.create_distribution_customer(
        customer_id=customer.id,
        name='Распределение 2'
    )

    # Проверяем, что распределения существуют
    api_response = client.get(f'/api/customer/{customer.id}/distribution', headers=headers)
    assert api_response.status_code == 200
    assert len(api_response.json()['values']) == 2
