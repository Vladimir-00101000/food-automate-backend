from datetime import datetime

from src.config import Config as cfg
from src.products.dao import ProductDAO
from tests.utils import ProductDataFactory, WorkshopDataFactory, \
    TechcardDataFactory, TechcardProductDataFactory, PlanDataFactory
from src.tasks.dao import TaskDAO
from datetime import datetime, timedelta
from typing import Tuple

async def test_create_product(client, headers):
    await WorkshopDataFactory.create_workshops()

    # test create product
    data = {
      "name": "test",
      "measure": "psc",
      "workshop_id": 1,
      "code": "МН-0001",
      "psc": 1,
      "kg": 0.5
    }
    data['labour_hours'] = [{"workshop_id": 1, "labour": 100}]
    api_response = client.post('/api/products', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await ProductDAO.get(id=api_response.json()['id'])
    assert api_response.json()['name'] == db_response.name == data['name']
    assert api_response.json()['measure'] == db_response.measure == data['measure']
    assert api_response.json()['psc'] == db_response.psc == data['psc']
    assert api_response.json()['kg'] == db_response.kg == data['kg']
    assert api_response.json()['code'] == db_response.code == data['code']
    assert api_response.json()['workshop']['id'] == db_response.workshop_id == data['workshop_id']
    assert api_response.json()['price'] is None
    assert api_response.json()['techcard_products'] == []

    data = {
        "name": "TeSt",
        "measure": "psc",
        "workshop_id": 1,
        "code": "МН-0001",
        "labour_hours": [{"workshop_id": 1, "labour": 100}]
    }
    api_response = client.post('/api/products', headers=headers, json=data)
    assert api_response.status_code == 409, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['detail'] == 'Продукт с таким кодом уже существует'

    data = {
        "name": "TeSt1",
        "measure": "psc",
        "workshop_id": 16,
        "code": "МН-0002",
        "workshop_storage_id": 2,
        "labour_hours": [{"workshop_id": 20, "labour": 100}, {"workshop_id": 21, "labour": 200}],
    }
    api_response = client.post('/api/products', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['workshop_storage_id'] == None
    assert api_response.json()['is_billet'] == False
    assert api_response.json()['labour_hours'][0] == data['labour_hours'][0]
    assert api_response.json()['labour_hours'][1] == data['labour_hours'][1]

    data = {
        "name": "test3",
        "measure": "psc",
        "workshop_id": 1,
        "code": "МН-0003",
        "is_billet": True,
        "labour_hours": [{"workshop_id": 1, "labour": 100}]
    }
    api_response = client.post('/api/products', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await ProductDAO.get(id=api_response.json()['id'])
    assert api_response.json()['is_billet'] == db_response.is_billet == data['is_billet']
    assert api_response.json()['workshop_storage_id'] == db_response.workshop_storage_id == data['workshop_id']

    data = {
        "name": "test2",
        "measure": "psc",
        "workshop_id": 1,
        "code": "МН-0004",
        "is_billet": True,
        "workshop_storage_id": 2,
        "labour_hours": [{"workshop_id": 1, "labour": 100}]
    }
    api_response = client.post('/api/products', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await ProductDAO.get(id=api_response.json()['id'])
    assert api_response.json()['is_billet'] == db_response.is_billet == data['is_billet']
    assert api_response.json()['workshop_storage_id'] == db_response.workshop_storage_id == data['workshop_storage_id']


async def test_get_products(client, headers):
    await WorkshopDataFactory.create_workshops()
    product_1 = await ProductDataFactory.create_product()
    product_2 = await ProductDataFactory.create_product(name='second test', measure='kg', workshop_id=2, code='МН-0002')
    techcard = await TechcardDataFactory.create_techcard()
    techcard_product = await TechcardProductDataFactory.create_techcard_product(product_id=product_1.id,techcard_id=techcard.id)

    # test get products with techcard product
    api_response = client.get('/api/products?include_techcard_products=true', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await ProductDAO.paginate()
    assert len(api_response.json()['values']) == 2
    assert api_response.json()['values'][1]['id'] == db_response.values[0].id == product_1.id
    assert api_response.json()['values'][1]['name'] == db_response.values[0].name == product_1.name
    assert api_response.json()['values'][1]['measure'] == db_response.values[0].measure == product_1.measure
    assert api_response.json()['values'][1]['code'] == db_response.values[0].code == product_1.code
    assert api_response.json()['values'][1]['workshop']['id'] == db_response.values[0].workshop_id == product_1.workshop_id
    assert api_response.json()['values'][1]['price'] is None
    assert api_response.json()['values'][1]['techcard_products'][0]['id'] == techcard_product.id
    assert api_response.json()['values'][1]['techcard_products'][0]['parent_id'] == techcard_product.parent_id
    assert api_response.json()['values'][1]['techcard_products'][0]['count'] ==techcard_product.count
    assert api_response.json()['values'][1]['techcard_products'][0]['techcard']['id'] == techcard.id
    assert api_response.json()['values'][1]['techcard_products'][0]['techcard']['name'] == techcard.name
    assert api_response.json()['values'][1]['techcard_products'][0]['techcard']['user_creator_id'] == techcard.user_creator_id
    assert api_response.json()['values'][1]['techcard_products'][0]['techcard']['user_modifier_id'] == techcard.user_modifier_id
    assert api_response.json()['values'][1]['techcard_products'][0]['techcard']['status'] == techcard.status
    assert api_response.json()['values'][0]['id'] == db_response.values[1].id == product_2.id
    assert api_response.json()['values'][0]['name'] == db_response.values[1].name == product_2.name
    assert api_response.json()['values'][0]['measure'] == db_response.values[1].measure == product_2.measure
    assert api_response.json()['values'][0]['code'] == db_response.values[1].code == product_2.code
    assert api_response.json()['values'][0]['workshop']['id'] == db_response.values[1].workshop_id == product_2.workshop_id
    assert api_response.json()['values'][0]['price'] is None
    assert api_response.json()['values'][0]['techcard_products'] == []

    api_response = client.get('/api/products', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['values'][0]['techcard_products'] == []

    api_response = client.get('/api/products?query=second', headers=headers)
    # test get products with query
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1
    assert api_response.json()['values'][0]['id'] == product_2.id

    # test get products with product type (done)
    api_response = client.get('/api/products?product_type=done', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1
    assert api_response.json()['values'][0]['id'] == product_1.id
    # test get products with product type (material)
    api_response = client.get('/api/products?product_type=material', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1
    assert api_response.json()['values'][0]['id'] == product_2.id
    # test get products with product type (semiproduct)
    api_response = client.get('/api/products?product_type=semiproduct', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 0

    # test get products with workshop_ids (19)
    api_response = client.get('/api/products?workshop_ids=19', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1
    assert api_response.json()['values'][0]['id'] == product_1.id

    # test get products with workshop_ids (19, 2)
    api_response = client.get('/api/products?workshop_ids=19,2', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 2
    assert api_response.json()['values'][1]['id'] == product_1.id
    assert api_response.json()['values'][0]['id'] == product_2.id

    # test get products with workshop_distributions_ids (19)
    api_response = client.get('/api/products?workshop_ids=19&destination_workshops_ids=2', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 0

    await TechcardDataFactory.build_first_techcard()
    api_response = client.get('/api/products?workshop_ids=16&destination_workshops_ids=18', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 1

    api_response = client.get('/api/products?workshop_ids=16&destination_workshops_ids=5', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert len(api_response.json()['values']) == 0


async def test_update_product(client, headers):
    await WorkshopDataFactory.create_workshops()
    product = await ProductDataFactory.create_product()
    product2 = await ProductDataFactory.create_product(
            name = "test1",
            measure = "psc",
            workshop_id = 16,
            code = "МН-0002",
            is_billet = True,
            workshop_storage_id = 17,
            labour_hours=[{"workshop_id": 20, "labour": 100},
                          {"workshop_id": 21, "labour": 200}]
    )
    data = {
      "name": "new name",
      "measure": "kg",
      "workshop_id": 1,
      "psc": 1,
      "kg": 0.5
    }
    api_response = client.put(f'/api/products/{product.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await ProductDAO.get(id=product.id)
    assert api_response.json()['name'] == db_response.name == data['name']
    assert api_response.json()['measure'] == db_response.measure == data['measure']
    assert api_response.json()['psc'] == db_response.psc == data['psc']
    assert api_response.json()['kg'] == db_response.kg == data['kg']
    assert api_response.json()['workshop']['id'] == db_response.workshop_id == data['workshop_id']

    data2 = {"workshop_storage_id": 3}
    api_response = client.put(f'/api/products/{product.id}', headers=headers, json=data2)
    db_response = await ProductDAO.get(id=product.id)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['workshop_storage_id'] == None == db_response.workshop_storage_id

    data2 = {"is_billet": True}
    api_response = client.put(f'/api/products/{product.id}', headers=headers, json=data2)
    db_response = await ProductDAO.get(id=product.id)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['is_billet'] == data2['is_billet']
    assert api_response.json()['workshop_storage_id'] == data['workshop_id'] == db_response.workshop_storage_id

    data2 = {"workshop_storage_id": 3, "labour_hours": [{"workshop_id": 20, "labour": 300}, {"workshop_id": 21, "labour": 400}]}
    api_response = client.put(f'/api/products/{product2.id}', headers=headers, json=data2)
    db_response = await ProductDAO.get(id=product2.id)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['workshop_storage_id'] == data2['workshop_storage_id'] == db_response.workshop_storage_id
    assert api_response.json()['labour_hours'][0]['labour'] == data2['labour_hours'][0]['labour'] == db_response.labour_hours[0].labour
    assert api_response.json()['labour_hours'][1]['labour'] == data2['labour_hours'][1]['labour'] == db_response.labour_hours[1].labour

    data2 = {"is_billet": False}
    api_response = client.put(f'/api/products/{product2.id}', headers=headers, json=data2)
    db_response = await ProductDAO.get(id=product2.id)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['workshop_storage_id'] == None == db_response.workshop_storage_id


async def test_get_product(client, headers):
    await WorkshopDataFactory.create_workshops()
    product = await ProductDataFactory.create_product()
    techcard = await TechcardDataFactory.create_techcard()
    techcard_product = await TechcardProductDataFactory.create_techcard_product(product_id=product.id)

    # test update product with techcard product
    api_response = client.get(f'/api/products/{product.id}?compound=true', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    db_response = await ProductDAO.get(id=product.id)
    assert api_response.json()['id'] == db_response.id == product.id
    assert api_response.json()['name'] == db_response.name == product.name
    assert api_response.json()['measure'] == db_response.measure == product.measure
    assert api_response.json()['code'] == db_response.code == product.code
    assert api_response.json()['workshop']['id'] == db_response.workshop_id == product.workshop_id
    assert api_response.json()['price'] is None
    assert api_response.json()['techcard_products'][0]['id'] == techcard_product.id == db_response.techcard_products[0].id
    assert api_response.json()['techcard_products'][0]['parent_id'] == techcard_product.parent_id
    assert api_response.json()['techcard_products'][0]['count'] == techcard_product.count
    assert api_response.json()['techcard_products'][0]['techcard']['id'] == techcard.id
    assert api_response.json()['techcard_products'][0]['techcard']['name'] == techcard.name
    assert api_response.json()['techcard_products'][0]['techcard']['user_creator_id'] == techcard.user_creator_id
    assert api_response.json()['techcard_products'][0]['techcard']['user_modifier_id'] == techcard.user_modifier_id
    assert api_response.json()['techcard_products'][0]['techcard']['status'] == techcard.status
    api_response = client.get(f'/api/products/{product.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'


async def test_delete_product(client, headers):
    await WorkshopDataFactory.create_workshops()
    product = await ProductDataFactory.create_product()

    # test delete product
    api_response = client.delete(f'/api/products/{product.id}', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['id'] == product.id
    assert api_response.json()['name'] == product.name
    assert api_response.json()['measure'] == product.measure
    assert api_response.json()['code'] == product.code
    assert api_response.json()['workshop']['id'] == product.workshop_id
    assert api_response.json()['price'] is None
    assert api_response.json()['techcard_products'] == []
    db_response = await ProductDAO.paginate(id=product.id)
    assert db_response.values == []


async def test_get_measures(client, headers):
    api_response = client.get('/api/products/measures', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json() == {
        'product_measures': [
            {"en_name": measure}
            for measure in cfg.ProductMeasure
        ]
    }
