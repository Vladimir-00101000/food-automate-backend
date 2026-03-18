import os

import pandas as pd

from src.config import workshops
from src.dao.models import Inspection, DeviationDomain
from src.inspections.dao import DeviationDAO
from src.inspections.schemas import DeviationRequest
from tests.utils import UserDataFactory, AuthDataFactory, InspectionDataFactory, WorkshopDataFactory, DeviationDomainDataFactory, DeviationDataFactory
import datetime
from src.workshops.dao import WorkshopsDAO
from src.config import cfg
from tests.utils import UserDataFactory, AuthDataFactory
from src.inspections.dao import InspectionDAO

async def test_create_inspection(client, headers):
    await InspectionDataFactory.create_bucket()
    workshops = await WorkshopDataFactory.create_workshops()
    workshop_ids = [workshop.id for workshop in workshops]
    user = await UserDataFactory.create_quality_control_manager()
    workshop_manager = await UserDataFactory.create_workshop_manager(workshop_ids=workshop_ids)
    inspection_data = {
        "sector":1,
        "workshop_manager_id": workshop_manager.id
    }
    headers_qcm = await AuthDataFactory.get_headers(
        email=user.email,
        password='qualitycontrolmanager',
        client=client
    )
    response = client.post(
        "api/inspections",
        headers=headers_qcm,
        json=inspection_data
    )
    assert response.status_code == 200


async def test_get_inspection(client, headers):
    await InspectionDataFactory.create_bucket()
    inspection, qcm = await InspectionDataFactory.create_inspection()
    headers_qcm = await AuthDataFactory.get_headers(
        email=qcm.email,
        password='qualitycontrolmanager',
        client=client
    )
    resp = client.get(f"api/inspections/{inspection.id}", headers=headers_qcm)
    data = resp.json()
    assert resp.status_code == 200
    assert data["id"] == inspection.id
    assert data["workshop_manager"]["id"] == inspection.workshop_manager_id
    assert data["sector"] == inspection.sector
    resp = client.get(f"api/inspections/{123}", headers=headers_qcm)
    assert resp.status_code == 422


async def test_update_inspection(client, headers):
    await InspectionDataFactory.create_bucket()
    inspection, qcm = await InspectionDataFactory.create_inspection()
    headers_qcm = await AuthDataFactory.get_headers(
        email=qcm.email,
        password='qualitycontrolmanager',
        client=client
    )
    new_data = {
        "sector": 2,
        "workshop_manager_id": inspection.workshop_manager_id
    }
    resp = client.put(
        f"api/inspections/{inspection.id}",
        headers=headers_qcm,
        json=new_data
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["sector"] == new_data["sector"]
    resp = client.put(
        f"api/inspections/{123}",
        headers=headers_qcm,
        json=new_data
    )
    assert resp.status_code == 422



async def test_delete_inspection(client, headers):
    await InspectionDataFactory.create_bucket()
    inspection, qcm = await InspectionDataFactory.create_inspection()
    headers_qcm = await AuthDataFactory.get_headers(
        email=qcm.email,
        password='qualitycontrolmanager',
        client=client
    )
    resp = client.delete(
        f"api/inspections/{inspection.id}",
        headers=headers_qcm
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == inspection.id
    resp = client.delete(
        f"api/inspections/{123}",
        headers=headers_qcm
    )
    assert resp.status_code == 422



async def test_get_inspections(client, headers):
    await InspectionDataFactory.create_bucket()
    inspections, qcm = await InspectionDataFactory.create_inspections()
    headers_qcm = await AuthDataFactory.get_headers(
        email=qcm.email,
        password='qualitycontrolmanager',
        client=client
    )
    resp = client.get(
        "api/inspections",
        headers=headers_qcm
    )
    assert resp.status_code == 200
    data = resp.json()["values"]
    assert len(data) == len(inspections)


async def test_create_deviation_domain(client, headers):
    await InspectionDataFactory.create_bucket()
    name = "Test DeviationDomain"
    description = "Test Description"
    user = await UserDataFactory.create_quality_control_manager()
    headers_qcm = await AuthDataFactory.get_headers(
        email=user.email,
        password='qualitycontrolmanager',
        client=client
    )
    response = client.post(
        "api/deviation-domains",
        headers=headers_qcm,
        json={
            "name": name,
            "description": description
        }
    )
    assert response.status_code == 200

async def test_get_deviation_domain(client, headers):
    await InspectionDataFactory.create_bucket()
    deviation_domain = await DeviationDomainDataFactory.create_deviation_domain()
    user = await UserDataFactory.create_quality_control_manager()
    headers_qcm = await AuthDataFactory.get_headers(
        email=user.email,
        password='qualitycontrolmanager',
        client=client
    )
    response = client.get(
        f"api/deviation-domains/{deviation_domain.id}",
        headers=headers_qcm
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == deviation_domain.id
    assert data["name"] == deviation_domain.name
    assert data["description"] == deviation_domain.description
    response = client.get(
        f"api/deviation-domains/{123}",
        headers=headers_qcm
    )
    assert response.status_code == 422

async def test_update_deviation_domain(client, headers):
    await InspectionDataFactory.create_bucket()
    deviation_domain = await DeviationDomainDataFactory.create_deviation_domain()
    user = await UserDataFactory.create_quality_control_manager()
    headers_qcm = await AuthDataFactory.get_headers(
        email=user.email,
        password='qualitycontrolmanager',
        client=client
    )
    new_data = {
        "name": "Updated DeviationDomain",
        "description": "Updated Description"
    }
    response = client.put(
        f"api/deviation-domains/{deviation_domain.id}",
        headers=headers_qcm,
        json=new_data
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == new_data["name"]
    assert data["description"] == new_data["description"]
    response = client.put(
        f"api/deviation-domains/{123}",
        headers=headers_qcm,
        json=new_data
    )
    assert response.status_code == 422

async def test_delete_deviation_domain(client, headers):
    await InspectionDataFactory.create_bucket()
    deviation_domain = await DeviationDomainDataFactory.create_deviation_domain()
    user = await UserDataFactory.create_quality_control_manager()
    headers_qcm = await AuthDataFactory.get_headers(
        email=user.email,
        password='qualitycontrolmanager',
        client=client
    )
    response = client.delete(
        f"api/deviation-domains/{deviation_domain.id}",
        headers=headers_qcm
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == deviation_domain.id
    response = client.delete(
        f"api/deviation-domains/{123}",
        headers=headers_qcm
    )
    assert response.status_code == 422

async def test_get_deviation_domains(client, headers):
    await InspectionDataFactory.create_bucket()
    await DeviationDomainDataFactory.create_deviation_domains()
    user = await UserDataFactory.create_quality_control_manager()
    headers_qcm = await AuthDataFactory.get_headers(
        email=user.email,
        password='qualitycontrolmanager',
        client=client
    )
    response = client.get(
        "api/deviation-domains",
        headers=headers_qcm
    )
    assert response.status_code == 200
    data = response.json()["values"]
    assert len(data) == 2

async def test_get_deviation(client, headers):
    await InspectionDataFactory.create_bucket()
    inspection,qcm = await InspectionDataFactory.create_inspection()
    deviation_domain = await DeviationDomainDataFactory.create_deviation_domain()
    deviation = await DeviationDataFactory.create_deviation(
        inspection_id=inspection.id,
        deviation_domain_id=deviation_domain.id
    )
    headers_qcm = await AuthDataFactory.get_headers(
        email=qcm.email,
        password='qualitycontrolmanager',
        client=client
    )
    response = client.get(
        f"api/inspections/{inspection.id}/deviations/{deviation.id}",
        headers=headers_qcm
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == deviation.id
    assert data["inspection"]["id"] == inspection.id
    assert data["deviation_domain"]["id"] == deviation_domain.id
    assert data["description"] == deviation.description
    assert data["type"] == deviation.type
    response = client.get(
        f"api/inspections/{123}/deviations/{deviation.id}",
        headers=headers_qcm
    )
    assert response.status_code == 422
    response = client.get(
        f"api/inspections/{inspection.id}/deviations/{123}",
        headers=headers_qcm
    )
    assert response.status_code == 422

async def test_update_deviation(client, headers):
    await InspectionDataFactory.create_bucket()
    inspection, qcm = await InspectionDataFactory.create_inspection()
    deviation_domain = await DeviationDomainDataFactory.create_deviation_domain()
    deviation = await DeviationDataFactory.create_deviation(
        inspection_id=inspection.id,
        deviation_domain_id=deviation_domain.id
    )
    headers_qcm = await AuthDataFactory.get_headers(
        email=qcm.email,
        password='qualitycontrolmanager',
        client=client
    )
    new_deviation = {
        "type": cfg.DeviationTypes.DEVIATE.value,
        "deviation_domain_id": deviation_domain.id,
        "description": "Updated Description"
    }
    response = client.put(
        f"api/inspections/{inspection.id}/deviations/{deviation.id}",
        headers=headers_qcm,
        json=new_deviation
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == deviation.id
    assert data["inspection"]["id"] == inspection.id
    assert data["deviation_domain"]["id"] == deviation_domain.id
    assert data["description"] == new_deviation["description"]
    assert data["type"] == new_deviation["type"]
    response = client.put(
        f"api/inspections/{123}/deviations/{deviation.id}",
        headers=headers_qcm,
        json=new_deviation
    )
    assert response.status_code == 422
    response = client.put(
        f"api/inspections/{inspection.id}/deviations/{123}",
        headers=headers_qcm,
        json=new_deviation
    )
    assert response.status_code == 422

async def test_delete_deviation(client, headers):
    await InspectionDataFactory.create_bucket()
    inspection, qcm = await InspectionDataFactory.create_inspection()
    deviation_domain = await DeviationDomainDataFactory.create_deviation_domain()
    deviation = await DeviationDataFactory.create_deviation(
        inspection_id=inspection.id,
        deviation_domain_id=deviation_domain.id
    )
    headers_qcm = await AuthDataFactory.get_headers(
        email=qcm.email,
        password='qualitycontrolmanager',
        client=client
    )
    response = client.delete(
        f"api/inspections/{inspection.id}/deviations/{deviation.id}",
        headers=headers_qcm
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == deviation.id
    response = client.delete(
        f"api/inspections/{123}/deviations/{deviation.id}",
        headers=headers_qcm
    )
    assert response.status_code == 422
    response = client.delete(
        f"api/inspections/{inspection.id}/deviations/{123}",
        headers=headers_qcm
    )
    assert response.status_code == 422

async def test_get_deviations(client, headers):
    await InspectionDataFactory.create_bucket()
    inspection, qcm = await InspectionDataFactory.create_inspection()
    deviation_domain = await DeviationDomainDataFactory.create_deviation_domain()
    await DeviationDataFactory.create_deviations(
        inspection_id=inspection.id,
        deviation_domain_id=deviation_domain.id
    )
    headers_qcm = await AuthDataFactory.get_headers(
        email=qcm.email,
        password='qualitycontrolmanager',
        client=client
    )
    response = client.get(
        f"api/inspections/{inspection.id}/deviations",
        headers=headers_qcm
    )
    assert response.status_code == 200
    data = response.json()["values"]
    assert len(data) == 2

async def test_create_deviation(client,headers):
    await InspectionDataFactory.create_bucket()
    inspection, qcm = await InspectionDataFactory.create_inspection()
    deviation_domain = await DeviationDomainDataFactory.create_deviation_domain()
    deviation_data = {
        "type": cfg.DeviationTypes.DEVIATE.value,
        "deviation_domain_id": deviation_domain.id,
        "description": "Test Description",
        "photo_names": ['world.png', 'car.jpeg']
    }
    headers_qcm = await AuthDataFactory.get_headers(
        email=qcm.email,
        password='qualitycontrolmanager',
        client=client
    )
    before = client.get(
        f"api/inspections/{inspection.id}/deviations",
        headers=headers_qcm,
    )
    assert before.status_code == 200
    before_cnt = before.json()["total"]
    response = client.post(
        f"api/inspections/{inspection.id}/deviations",
        headers=headers_qcm,
        json=deviation_data
    )
    assert response.status_code == 200
    after = client.get(
        f"api/inspections/{inspection.id}/deviations",
        headers=headers_qcm,
    )
    assert after.status_code == 200
    after_cnt = after.json()["total"]
    data = response.json()
    assert data["type"] == deviation_data["type"]
    assert data["deviation_domain"]["id"] == deviation_domain.id
    assert data["description"] == deviation_data["description"]
    assert after_cnt-before_cnt == 1
    response = client.post(
        f"api/inspections/{123}/deviations",
        headers=headers_qcm,
        json=deviation_data
    )
    assert response.status_code == 422

async def test_get_inspection_stats(client, headers):
    inspections, qcm = await InspectionDataFactory.create_inspections()
    for i in range(10):
        await InspectionDataFactory.create_inspection(user_creator_id=qcm.id,workshop_manager_id=inspections[0].workshop_manager_id)
    deviation_domains = await DeviationDomainDataFactory.create_deviation_domains()
    flag = True
    for inspection in inspections:
        for domain in deviation_domains:
            await DeviationDataFactory.create_deviation(
                inspection_id=inspection.id,
                deviation_domain_id=domain.id,
                type=cfg.DeviationTypes.DEVIATE.value
            )
            if flag:
                deviation_test=await DeviationDataFactory.create_deviation(
                    inspection_id=inspection.id,
                    deviation_domain_id=domain.id,
                    type=cfg.DeviationTypes.REMARK.value
                )
                await DeviationDAO.update(id=deviation_test.id, type=cfg.DeviationTypes.DEVIATE.value)
                flag = False
            await DeviationDataFactory.create_deviation(
                inspection_id=inspection.id,
                deviation_domain_id=domain.id,
                type=cfg.DeviationTypes.REMARK.value
            )
    data = {
        "date_start": inspections[0].created_date.isoformat(),
        "date_end": inspections[0].created_date.isoformat(),
    }
    response = client.get(
        "/api/inspections/stats/excel",
        headers=headers,
        params=data
    )
    assert response.status_code==200
    data = response.content
    fn = "test.xlsx"
    with open(fn, "wb") as f:
        f.write(data)
    assert data is not None
    df = pd.read_excel(
        fn,
        sheet_name="Инспекционные проверки",
        header=[1, 2],
        index_col=0
    )

    assert df.shape[0] == 4, f"Ожидали 4 строки, получили {df.shape[0]}"

    coef_otkl = df.loc[1, ("Итого", "Коэф. откл.")]
    assert coef_otkl < 0.3, f"Коэф откл для сектора 1 = {coef_otkl}, ожидаем < 0.3"
    os.remove(fn)

async def test_get_deviation_domains_with_inspection_id(client, headers):
    inspection, user = await InspectionDataFactory.create_inspection()
    headers_qcm = await AuthDataFactory.get_headers(
        email=user.email,
        password='qualitycontrolmanager',
        client=client
    )

    domains = await DeviationDomainDataFactory.create_deviation_domains()
    domain1, domain2 = domains[0], domains[1]

    # 4. Добавляем 3 Deviation: 2 к domain1, 1 к domain2 (в рамках одной inspection)
    await DeviationDataFactory.create_deviation(
        inspection_id=inspection.id,
        deviation_domain_id=domain1.id
    )
    await DeviationDataFactory.create_deviation(
        inspection_id=inspection.id,
        deviation_domain_id=domain1.id
    )
    await DeviationDataFactory.create_deviation(
        inspection_id=inspection.id,
        deviation_domain_id=domain2.id
    )

    # 5. Запрашиваем ручку с inspection_id
    resp = client.get(
        f"api/deviation-domains?inspection_id={inspection.id}",
        headers=headers_qcm
    )
    assert resp.status_code == 200
    data = resp.json()["values"]

    # 6. Проверяем что count у domain1 == 2, у domain2 == 1
    counts = {d["id"]: d["count"] for d in data}
    assert counts[domain1.id] == 2
    assert counts[domain2.id] == 1

    # 7. Проверяем что у доменов без отклонений count == 0 (если добавишь третью область — домен)
    domain3 = await DeviationDomainDataFactory.create_deviation_domain()
    assert counts.get(domain3.id, 0) == 0

async def test_get_inspections_filter_by_date_and_manager(client):
    for w_id in [1, 2, 3]:
        await WorkshopsDAO.create(
            id=w_id,
            name=f"Цех {w_id}",
            workshop_type=cfg.WorkshopType.ACCEPTANCEWORKSHOP
        )

    # 2. Создаём двух разных менеджеров цеха (они автоматически мапятся к этим цехам)
    workshop_manager1 = await UserDataFactory.create_workshop_manager()
    workshop_manager2 = await UserDataFactory.create_workshop_manager(
        email="workshopmanager2@workshopmanager.ru",
        fio="workshopmanager2 fio"  # <-- Сделал уникальным!
    )

    # 3. Создаём пользователя-контролёра качества
    user = await UserDataFactory.create_quality_control_manager()
    sector = 1

    # 4. Заводим две проверки (inspection) — в разные дни и с разными менеджерами
    date1 = datetime.date.today()
    date2 = datetime.date(2025, 5, 17)

    inspection1 = await InspectionDAO.create(
        user_creator_id=user.id,
        created_date=datetime.datetime.combine(date1, datetime.time(12, 0)),
        sector=sector,
        workshop_manager_id=workshop_manager1.id
    )

    inspection2 = await InspectionDAO.create(
        user_creator_id=user.id,
        created_date=datetime.datetime.combine(date2, datetime.time(12, 0)),
        sector=sector,
        workshop_manager_id=workshop_manager2.id
    )

    # 5. Авторизация под контролёром качества
    headers_qcm = await AuthDataFactory.get_headers(
        email=user.email,
        password='qualitycontrolmanager',
        client=client
    )

    # 6. Тест: фильтр по менеджеру
    resp = client.get(
        f"/api/inspections?workshop_manager_id={workshop_manager1.id}",
        headers=headers_qcm
    )
    assert resp.status_code == 200
    data = resp.json()["values"]
    assert any(i["id"] == inspection1.id for i in data)
    assert all(i["workshop_manager"]["id"] == workshop_manager1.id for i in data)

    # 7. Тест: фильтр по дате
    resp = client.get(
        f"/api/inspections?selected_date={date1.strftime('%Y-%m-%d')}",
        headers=headers_qcm
    )
    assert resp.status_code == 200
    data = resp.json()["values"]
    assert all(i["created_date"].startswith(date1.strftime('%Y-%m-%d')) for i in data)

    # 8. Тест: фильтр по дате и менеджеру одновременно
    resp = client.get(
        f"/api/inspections?selected_date={date1.strftime('%Y-%m-%d')}&workshop_manager_id={workshop_manager1.id}",
        headers=headers_qcm
    )
    assert resp.status_code == 200
    data = resp.json()["values"]
    assert len(data) == 1
    assert data[0]["id"] == inspection1.id
    assert data[0]["workshop_manager"]["id"] == workshop_manager1.id
    assert data[0]["created_date"].startswith(date1.strftime('%Y-%m-%d'))

    # 9. Тест: фильтр по несуществующему сочетанию (дата + не тот менеджер)
    resp = client.get(
        f"/api/inspections?selected_date={date2.strftime('%Y-%m-%d')}&workshop_manager_id={workshop_manager1.id}",
        headers=headers_qcm
    )
    assert resp.status_code == 200
    data = resp.json()["values"]
    assert data == []

    # Test archive incoming control
    api_response = client.get(f"/api/inspections?archive=True", headers=headers_qcm)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    result = api_response.json()
    assert len(result['values']) == 1
