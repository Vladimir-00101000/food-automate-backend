from sqlalchemy import select

from src.config import Config as cfg
from src.dao.models import TechcardProduct
from src.journal.dao import JournalSupplyDAO
from src.products.dao import ProductDAO
from src.techcards.dao import TechcardDAO, TechcardProductDAO
from src.workshops.dao import WorkshopsDAO
from tests.utils import (SupplyDataFactory, WorkshopDataFactory,
                         TaskDataFactory, PlanDataFactory, BatchDataFactory,
                         TechcardDataFactory)


async def test_get_journal_supply(client, headers):
    # test get empty journal
    api_response = client.get('/api/journal', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['batch_deviations'] == []
    assert api_response.json()['supply_deviations'] == []

    await WorkshopDataFactory.create_workshops()
    workshop = (await WorkshopsDAO.paginate(name='Цех кондитерский')).values[0]
    workshop_recipient = (await WorkshopsDAO.paginate(name='Склад')).values[0]
    await TechcardDataFactory.build_first_techcard()
    query = select(TechcardProduct).where(TechcardProduct.parent_id.is_(None))
    techcard_product = (await TechcardProductDAO.paginate(base_query=query)).values[0]
    product = await ProductDAO.get(id=techcard_product.product_id)
    supply = await SupplyDataFactory.create_supply(product.id, workshop.id, 100)

    # create batch deviations
    plan = await PlanDataFactory.create_plan()
    task = await TaskDataFactory.create_task(workshop_recipient.id, plan.id, 2, 100)
    batch = await BatchDataFactory.create_batch(task_id=task.id, count_sent=50)
    data = {
      "count_received": 30,
      "count_rejected": 20,
      "comment": "Hello World!"
    }
    api_response = client.put(f'/api/batches/{batch.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    # create supply deviations
    data = {'count': 150}
    api_response = client.put(f'/api/supplies/{supply.id}', headers=headers, json=data)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'

    # test get filled journal
    workshop_sender = (await WorkshopsDAO.paginate(name="Цех упаковки")).values[0]
    api_response = client.get('/api/journal', headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    assert api_response.json()['batch_deviations'][0]['id'] == batch.id
    assert api_response.json()['batch_deviations'][0]['plan_code'] == plan.code
    assert api_response.json()['batch_deviations'][0]['product']['id'] == 2
    assert api_response.json()['batch_deviations'][0]['workshop_sender']['id'] == workshop_sender.id
    assert api_response.json()['batch_deviations'][0]['workshop_recipient']['id'] == workshop_recipient.id
    assert api_response.json()['batch_deviations'][0]['sender_id'] == 1
    assert api_response.json()['batch_deviations'][0]['recipient_id'] == 1
    assert api_response.json()['batch_deviations'][0]['count_sent'] == 50
    assert api_response.json()['batch_deviations'][0]['count_received'] == 30
    assert api_response.json()['batch_deviations'][0]['status'] == cfg.ProductionStatuses.DONE.value
    assert api_response.json()['batch_deviations'][0]['comment'] == 'Hello World!'
    db_response = (await JournalSupplyDAO.paginate(supply_id=supply.id)).values[0]
    assert api_response.json()['supply_deviations'][0]['supply']['id'] == supply.id == db_response.id
    assert api_response.json()['supply_deviations'][0]['supply']['count_stock'] == data['count'] == db_response.count_after
    assert api_response.json()['supply_deviations'][0]['workshop_manager']['id'] == 1 == db_response.workshop_manager_id
    assert api_response.json()['supply_deviations'][0]['count_before'] == 100 == db_response.count_before
    assert api_response.json()['supply_deviations'][0]['count_after'] == data['count'] == db_response.count_after
