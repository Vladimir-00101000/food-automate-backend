from datetime import datetime
from typing import Optional
from uuid import UUID
from src.authorization import auth
from src.base_schemas import Labour
from src.batches.dao import BatchDAO, BatchUnitDAO
from src.batches.schemas import BatchRequest, BatchUnitRequest
from src.minio.minio_client import MinIOClient
from src.dao.models import  User
from src.incoming_control.dao import PalletCheckTypeDAO, IncomingControlDAO, \
    PalletCheckDAO
from src.inspections.dao import InspectionDAO, DeviationDomainDAO, DeviationDAO
from src.inventory.dao import InventoryDAO
from src.inventory.schemas import InventoryRequest
from src.orders.dao import OrderDAO, DistributionDAO
from src.plans.dao import PlanDAO
from src.plans.schemas import PlanRequest
from src.products.dao import ProductDAO
from src.products.schemas import ProductRequest
from src.supplies.dao import SupplyDAO
from src.supplies.schemas import SupplyRequest
from src.techcards.dao import TechcardDAO, TechcardProductDAO
from src.techcards.schemas import TechcardRequest
from src.tasks.dao import TaskDAO
from src.users.dao import UsersDAO
from src.config import Config as cfg, workshops as cfg_workshops, pallet_check_types
from src.workshops.dao import WorkshopsDAO, WorkshopMappingDAO
from operator import itemgetter


minio = MinIOClient()


class AuthDataFactory:
    @staticmethod
    async def get_headers(
            client,
            email='admin@admin.ru',
            password='admin'
    ):
        auth_data = {
            "email": email,
            "password": password
        }
        response = client.post('/api/auth/login', json=auth_data)
        token = response.json()['access_token']
        headers = {
            'Authorization': f'Bearer {token}'
        }
        return headers


class UserDataFactory:
    @staticmethod
    async def create_admin(
            email='admin@admin.ru',
            password='admin',
            fio='admin_fio',
            phone='+71111111111'
    ):
        password = auth.get_password_hash(password)
        data = {
            "email": email,
            "password": password,
            "fio": fio,
            "phone": phone,
            "role": cfg.UserRoles.ADMIN.value
        }
        admin = await UsersDAO.create(**data)
        return admin

    @staticmethod
    async def get_headers(client, email, password):
        auth_data = {
            "email": email,
            "password": password
        }
        response = client.post('/api/auth/login', json=auth_data)
        token = response.json()['access_token']
        headers = {
            'Authorization': f'Bearer {token}'
        }
        return headers

    @staticmethod
    async def create_workshop_manager(
            email='workshopmanager@workshopmanager.ru',
            password='workshopmanager',
            fio='workshopmanager fio',
            workshop_ids=None,
            phone='+72222222222'
    ):
        if workshop_ids is None:
            workshop_ids = [1, 2, 3]
        password = auth.get_password_hash(password)
        data = {
            "email": email,
            "password": password,
            "fio": fio,
            "phone": phone,
            "role": cfg.UserRoles.WORKSHOPMANAGER.value
        }
        workshop_manager = await UsersDAO.create(**data)
        await WorkshopMappingDAO.create_many(
            values_list=[
                {'workshop_id': workshop_id, 'user_id': workshop_manager.id}
                for workshop_id in workshop_ids
            ]
        )
        return workshop_manager

    @staticmethod
    async def create_quality_control_manager(
            email='qualitycontrolmanager@qualitycontrolmanager.ru',
            password='qualitycontrolmanager',
            fio='qualitycontrolmanager fio',
            phone='+73333333333'
    ):
        password = auth.get_password_hash(password)
        data = {
            "email": email,
            "password": password,
            "fio": fio,
            "phone": phone,
            "role": cfg.UserRoles.QUALITYCONTROLMANAGER
        }
        quality_control_manager = await UsersDAO.create(**data)
        return quality_control_manager
    
    @staticmethod
    async def create_production_manager(
            email='productionmanager@productionmanager.ru',
            password='productionmanager',
            fio='productionmanager fio',
            phone='+74444444444'
    ):
        password = auth.get_password_hash(password)
        data = {
            "email": email,
            "password": password,
            "fio": fio,
            "phone": phone,
            "role": cfg.UserRoles.PRODUCTIONMANAGER
        }
        production_manager = await UsersDAO.create(**data)
        return production_manager


class WorkshopDataFactory:
    @staticmethod
    async def create_workshops():
        workshops = []
        await WorkshopsDAO.create_many(values_list=cfg_workshops)
        await WorkshopsDAO.update(id=18, parent_id=19)
        return workshops

    @staticmethod
    async def create_workshop(
            name = 'test workshop',
            parent_id = None,
            workshop_type = cfg.WorkshopType.ACCEPTANCEWORKSHOP
    ):
        data = {
            'name': name,
            'parent_id': parent_id,
            'workshop_type': workshop_type
        }
        workshop = await WorkshopsDAO.create(**data)
        return workshop


class ProductDataFactory:
    @staticmethod
    async def create_product(
            name = "test",
            measure = "psc",
            workshop_id = 19,
            code = "МН-0001",
            is_billet = False,
            workshop_storage_id = 1,
            labour_hours = None,
            importance = 0
    ):
        if labour_hours is None:
            labour_hours = [{'workshop_id': workshop_id, 'labour': 100}]
        product_data = ProductRequest(
            name=name,
            measure=measure,
            workshop_id=workshop_id,
            code=code,
            is_billet=is_billet,
            workshop_storage_id=workshop_storage_id,
            labour_hours=[
                Labour(
                    workshop_id=labour_hour['workshop_id'],
                    labour=labour_hour['labour']
                )
                for labour_hour in labour_hours
            ],
            importance = importance
        )
        product = await ProductDAO.add_product(product_data=product_data)
        return product


class TechcardProductDataFactory:
    @staticmethod
    async def create_techcard_product(
            techcard_id=1,
            parent_id=None,
            count=10.0,
            product_id=1
    ):
        techcard_product = await TechcardProductDAO.add_techcard_product(
            techcard_id=techcard_id,
            techcard_values={
                'user_modifier_id': 1,
                'modified_date': datetime.now().replace(microsecond=0)
            },
            techcard_product_values={
                'parent_id': parent_id,
                'count': count,
                'product_id': product_id
            }
        )
        return techcard_product


class TechcardDataFactory:
    @staticmethod
    async def create_techcard(
            name="test",
            status=cfg.TechcardStatuses.WORK.value,
            additional_count=0,
            normal_weight=12,
            customer=cfg.Customers.VKUSVILL.value
    ):
        techcard_data = TechcardRequest(
            name=name,
            additional_count=additional_count,
            normal_weight=normal_weight,
            customer=customer
        )
        techcard = await TechcardDAO.create_techcard(
            techcard_data=techcard_data,
            status=status,
            user_creator_id=1,
            user_modifier_id=1,
        )
        return techcard

    @staticmethod
    async def build_first_techcard(status=None, additional_count=0):
        techcard = await TechcardDataFactory.create_techcard(
            name='Карамельная вата готовая',
            additional_count=additional_count,
            customer=cfg.Customers.VKUSVILL
        )
        product_1 = await ProductDataFactory.create_product(
            name='Карамельная вата готовая',
            measure='psc',
            workshop_id=19,  # Склад готовой продукции
            code='МН-10000001'
        )
        techcard_product_1 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=None,
            count=1,
            product_id=product_1.id
        )
        product_2 = await ProductDataFactory.create_product(
            name='Карамельная вата',
            measure='psc',
            workshop_id=18,  # Цех упаковки
            code='МН-10000002',
        )
        techcard_product_2 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_1.id,
            count=1,
            product_id=product_2.id
        )
        product_3 = await ProductDataFactory.create_product(
            name='Карамельная вата2',
            measure='psc',
            workshop_id=16,  # Цех кондитерский
            code='МН-10000003',
            labour_hours=[
                {'workshop_id': 20, 'labour': 100},
                {'workshop_id': 21, 'labour': 200}
            ]
        )
        techcard_product_3 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_2.id,
            count=10,
            product_id=product_3.id
        )

        product_4 = await ProductDataFactory.create_product(
            name='Сахарный песок п/ф',
            measure='kg',
            workshop_id=5,  # Участок растаривания и подготовки
            code='МН-10000004',
            is_billet=True,
            workshop_storage_id=5
        )
        techcard_product_4 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_3.id,
            count=1.5,
            product_id=product_4.id
        )
        product_5 = await ProductDataFactory.create_product(
            name='Сахарный песок',
            measure='kg',
            workshop_id=2,  # Склад сырья
            code='МН-10000005'
        )
        techcard_product_5 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_4.id,
            count=1.5,
            product_id=product_5.id
        )
        product_6 = await ProductDataFactory.create_product(
            name='Соль п/ф',
            measure='kg',
            workshop_id=5,  # Участок растаривания и подготовки
            code='МН-10000006'
        )
        techcard_product_6 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_3.id,
            count=0.5,
            product_id=product_6.id
        )
        product_7 = await ProductDataFactory.create_product(
            name='Соль',
            measure='kg',
            workshop_id=2,  # Склад сырья
            code='МН-10000007',
        )
        techcard_product_7 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_6.id,
            count=0.5,
            product_id=product_7.id
        )
        product_8 = await ProductDataFactory.create_product(
            name='Упаковка для карамельной ваты',
            measure='m',
            workshop_id=3,  # Склад упаковки
            code='МН-10000008'
        )
        techcard_product_8 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_2.id,
            count=20,
            product_id=product_8.id
        )
        if status:
            await TechcardDAO.update(id=techcard.id, status=status)
        techcard = await TechcardDAO.get(id=techcard.id)
        return techcard


    @staticmethod
    async def build_two_techcards(status=None, additional_count=0):
        techcard = await TechcardDataFactory.create_techcard(name='Карамельная вата готовая', additional_count=additional_count)

        techcard_1 = await TechcardDataFactory.create_techcard(
            name='Пирог',
            additional_count=additional_count
        )
        product_1 = await ProductDataFactory.create_product(
            name='Карамельная вата готовая',
            measure='psc',
            workshop_id=19,  # Склад готовой продукции
            code='МН-10000001'
        )
        product_01 = await ProductDataFactory.create_product(
            name='Пирог',
            measure='psc',
            workshop_id=19,
            code='МН-10001001'
        )
        techcard_product_1 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=None,
            count=1,
            product_id=product_1.id
        )
        techcard_product_01 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard_1.id,
            parent_id=None,
            count=1,
            product_id=product_01.id
        )
        product_2 = await ProductDataFactory.create_product(
            name='Карамельная вата',
            measure='psc',
            workshop_id=18,  # Цех упаковки
            code='МН-10000002',
        )
        product_02 = await ProductDataFactory.create_product(
            name='Пироги',
            measure='psc',
            workshop_id=18,  # Цех упаковки
            code='МН-10010002',
        )
        techcard_product_2 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_1.id,
            count=1,
            product_id=product_2.id
        )
        techcard_product_02 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard_1.id,
            parent_id=techcard_product_01.id,
            count=1,
            product_id=product_2.id
        )
        product_3 = await ProductDataFactory.create_product(
            name='Карамельная вата2',
            measure='psc',
            workshop_id=16,  # Цех кондитерский
            code='МН-10000003',
            labour_hours=[
                {'workshop_id': 20, 'labour': 100},
                {'workshop_id': 21, 'labour': 200}
            ]
        )
        product_03 = await ProductDataFactory.create_product(
            name='Упаковка',
            measure='psc',
            workshop_id=13,  # Цех кондитерский
            code='МН-10010003',
        )

        techcard_product_3 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_2.id,
            count=10,
            product_id=product_3.id
        )
        techcard_product_03 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard_1.id,
            parent_id=techcard_product_02.id,
            count=10,
            product_id=product_03.id
        )
        product_4 = await ProductDataFactory.create_product(
            name='Сахарный песок п/ф',
            measure='kg',
            workshop_id=5,  # Участок растаривания и подготовки
            code='МН-10000004',
            is_billet=True,
            workshop_storage_id=5
        )
        techcard_product_4 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_3.id,
            count=1.5,
            product_id=product_4.id
        )
        techcard_product_04 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard_1.id,
            parent_id=techcard_product_03.id,
            count=1.5,
            product_id=product_4.id
        )
        product_5 = await ProductDataFactory.create_product(
            name='Сахарный песок',
            measure='kg',
            workshop_id=2,  # Склад сырья
            code='МН-10000005'
        )
        techcard_product_5 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_4.id,
            count=1.5,
            product_id=product_5.id
        )
        product_6 = await ProductDataFactory.create_product(
            name='Соль п/ф',
            measure='kg',
            workshop_id=5,  # Участок растаривания и подготовки
            code='МН-10000006'
        )
        techcard_product_6 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_3.id,
            count=0.5,
            product_id=product_6.id
        )
        product_7 = await ProductDataFactory.create_product(
            name='Соль',
            measure='kg',
            workshop_id=2,  # Склад сырья
            code='МН-10000007',
        )
        techcard_product_7 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_6.id,
            count=0.5,
            product_id=product_7.id
        )
        product_8 = await ProductDataFactory.create_product(
            name='Упаковка для карамельной ваты',
            measure='m',
            workshop_id=3,  # Склад упаковки
            code='МН-10000008'
        )
        techcard_product_8 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_2.id,
            count=20,
            product_id=product_8.id
        )
        if status:
            await TechcardDAO.update(id=techcard.id, status=status)
            await TechcardDAO.update(id=techcard_1.id, status=status)
        techcard = await TechcardDAO.get(id=techcard.id)
        return techcard,techcard_1

    @staticmethod
    async def build_second_techcard(status=None, additional_count=0):
        techcard = await TechcardDataFactory.create_techcard(
            name='Карамельная вата с клубникой готовая',
            additional_count=additional_count,
            customer=cfg.Customers.PEREKRESTOK
        )
        product_9 = await ProductDataFactory.create_product(
            name='Карамельная вата с клубникой готовая',
            measure='psc',
            workshop_id=19,  # Склад готовой продукции
            code='МН-10000009'
        )
        techcard_product_9 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=None,
            count=1,
            product_id=product_9.id
        )
        product_10 = await ProductDataFactory.create_product(
            name='Карамельная вата с клубникой',
            measure='psc',
            workshop_id=18,  # Цех упаковки
            code='МН-100000010'
        )
        techcard_product_10 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_9.id,
            count=1,
            product_id=product_10.id
        )
        techcard_product_11 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_10.id,
            count=10,
            product_id=3
        )
        techcard_product_16 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_10.id,
            count=0.4,
            product_id=8
        )
        product_17 = await ProductDataFactory.create_product(
            name='Упаковка для карамельной ваты2',
            measure='m',
            workshop_id=3,  # Склад упаковки
            code='МН-100000017'
        )
        techcard_product_17 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=techcard_product_10.id,
            count=20,
            product_id=product_17.id
        )
        if status:
            await TechcardDAO.update(id=techcard.id, status=status)
        techcard = await TechcardDAO.get(id=techcard.id)
        return techcard

    @staticmethod
    async def build_third_techcard(status=None, additional_count=0):
        # 1) Корень техкарты и первые два продукта
        techcard = await TechcardDataFactory.create_techcard(
            name='Карамельная вата готовая',
            additional_count=additional_count,
            customer=cfg.Customers.SAMOKAT
        )
        # └ product 1
        product_1 = await ProductDataFactory.create_product(
            name='Карамельная вата готовая',
            measure='psc',
            workshop_id=19,  # Склад готовой продукции
            code='МН-10000001'
        )
        tp1 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id, parent_id=None, count=1, product_id=product_1.id
        )
        # └─┬ product 2
        product_2 = await ProductDataFactory.create_product(
            name='Карамельная вата',
            measure='psc',
            workshop_id=18,  # Цех упаковки
            code='МН-10000002'
        )
        tp2 = await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id, parent_id=tp1.id, count=1, product_id=product_2.id
        )

        # 2) Две ветки «карамельной ваты2» (каждая со своими labour_hours)
        tp3_branches = []
        for suffix in ('A', 'B', 'C'):
            prod3 = await ProductDataFactory.create_product(
                name=f'Карамельная вата2 {suffix}',
                measure='psc',
                workshop_id=16,
                code=f'МН-10000003{suffix}',
                labour_hours=[
                    {'workshop_id': 20, 'labour': 100},
                    {'workshop_id': 21, 'labour': 200},
                ]
            )
            tp3 = await TechcardProductDataFactory.create_techcard_product(
                techcard_id=techcard.id,
                parent_id=tp2.id,
                count=10,
                product_id=prod3.id
            )
            tp3_branches.append((tp3, suffix))

        for suffix in ('D', 'E'):
            prod3 = await ProductDataFactory.create_product(
                name=f'Карамельная вата2 {suffix}',
                measure='psc',
                workshop_id=16,
                code=f'МН-10000003{suffix}',
                labour_hours=[
                    {'workshop_id': 20, 'labour': 100},
                    {'workshop_id': 21, 'labour': 200},
                ],
                importance=1
            )
            tp3 = await TechcardProductDataFactory.create_techcard_product(
                techcard_id=techcard.id,
                parent_id=tp2.id,
                count=10,
                product_id=prod3.id
            )
            tp3_branches.append((tp3, suffix))
        for suffix in ('F', 'G'):
            prod3 = await ProductDataFactory.create_product(
                name=f'Карамельная вата2 {suffix}',
                measure='psc',
                workshop_id=16,
                code=f'МН-10000003{suffix}',
                labour_hours=[
                    {'workshop_id': 20, 'labour': 100},
                    {'workshop_id': 21, 'labour': 200},
                ],
                importance=2
            )
            tp3 = await TechcardProductDataFactory.create_techcard_product(
                techcard_id=techcard.id,
                parent_id=tp2.id,
                count=10,
                product_id=prod3.id
            )
            tp3_branches.append((tp3, suffix))
        # 3) Клонируем всех детей для каждой из веток, тоже с уникальными кодами
        for tp3, suffix in tp3_branches:
            # полуфабрикат: сахарный песок п/ф
            prod4 = await ProductDataFactory.create_product(
                name=f'Сахарный песок п/ф {suffix}',
                measure='kg',
                workshop_id=5,
                code=f'МН-10000004{suffix}',
                is_billet=True,
                workshop_storage_id=5
            )
            tp4 = await TechcardProductDataFactory.create_techcard_product(
                techcard_id=techcard.id,
                parent_id=tp3.id,
                count=1.5,
                product_id=prod4.id
            )

            # склад сырья для песка
            prod5 = await ProductDataFactory.create_product(
                name=f'Сахарный песок {suffix}',
                measure='kg',
                workshop_id=2,
                code=f'МН-10000005{suffix}'
            )
            await TechcardProductDataFactory.create_techcard_product(
                techcard_id=techcard.id,
                parent_id=tp4.id,
                count=1.5,
                product_id=prod5.id
            )

            # полуфабрикат: соль п/ф
            prod6 = await ProductDataFactory.create_product(
                name=f'Соль п/ф {suffix}',
                measure='kg',
                workshop_id=5,
                code=f'МН-10000006{suffix}'
            )
            tp6 = await TechcardProductDataFactory.create_techcard_product(
                techcard_id=techcard.id,
                parent_id=tp3.id,
                count=0.5,
                product_id=prod6.id
            )

            # склад сырья для соли
            prod7 = await ProductDataFactory.create_product(
                name=f'Соль {suffix}',
                measure='kg',
                workshop_id=2,
                code=f'МН-10000007{suffix}'
            )
            await TechcardProductDataFactory.create_techcard_product(
                techcard_id=techcard.id,
                parent_id=tp6.id,
                count=0.5,
                product_id=prod7.id
            )

        # 4) Упаковка (не зависит от веток product_3)
        prod8 = await ProductDataFactory.create_product(
            name='Упаковка для карамельной ваты',
            measure='m',
            workshop_id=3,  # Склад упаковки
            code='МН-10000008'
        )
        await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard.id,
            parent_id=tp2.id,
            count=20,
            product_id=prod8.id
        )

        # 5) Меняем статус и возвращаем
        if status:
            await TechcardDAO.update(id=techcard.id, status=status)
        return await TechcardDAO.get(id=techcard.id)

class SupplyDataFactory:
    @staticmethod
    async def create_supply(
            product_id=1,
            workshop_id=1,
            count_stock=30,
            price=100
    ):
        supply_data = SupplyRequest(
            product_id=product_id,
            workshop_id=workshop_id,
            count_stock=count_stock,
            price=price
        )
        supply = await SupplyDAO.create_supply(
            supply_data=supply_data, current_user=User(id=1)
        )
        return await SupplyDAO.get_full_supply(
            supply_id=supply.id,
            supply=supply
        )


class PlanDataFactory:
    @staticmethod
    async def create_plan(
            creator_id=1,
            execution_date="2024-12-10",
            daily_plan_number=1
    ):
        return await PlanDAO.create_plan(
            creator_id=creator_id,
            plan_data=PlanRequest(
                execution_date=execution_date,
                daily_plan_number=daily_plan_number
            )
        )

    @staticmethod
    async def build_fisrt_plan(client, headers, execution_date="2024-12-10"):
        techcard = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE)
        plan = await PlanDataFactory.create_plan(execution_date=execution_date)
        order_1 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id, count=10)
        order_2 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id, count=20, customer=cfg.Providers.PEREKRESTOK.value)
        plan = await PlanDAO.get(id=plan.id)
        return plan

    @staticmethod
    async def build_second_plan(client, headers, execution_date="2024-12-11"):
        techcard = await TechcardDataFactory.build_second_techcard(status=cfg.TechcardStatuses.DONE)
        plan = await PlanDataFactory.create_plan(execution_date=execution_date, daily_plan_number=2)
        order_1 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id, count=10, customer=cfg.Providers.SAMOKAT.value)
        order_2 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard.id, count=20)
        data = {
            'status': cfg.ProductionStatuses.WORK
        }
        api_response = client.put(f"/api/plans/{plan.id}", headers=headers, json=data)
        plan = await PlanDAO.get(id=api_response.json()['id'])
        return plan


class OrderDataFactory:
    @classmethod
    async def create_order(
            cls,
            creator_id=1,
            plan_id=1,
            techcard_id=1,
            count=10,
            customer=cfg.Providers.VKUSVILL.value,
            status=cfg.ProductionStatuses.ARCHIVE,
            distributions=None,
    ):
        if distributions is None:
            distributions = [
                {
                    "name": "ВВ Вешки",
                    "created_date": datetime(2025, 2, 25),
                    "shipment_date": datetime(2025, 2, 26),
                    "count": 50
                },
                {
                    "name": "ВВ Домодедово",
                    "created_date": datetime(2025, 2, 24),
                    "shipment_date": datetime(2025, 2, 27),
                    "count": 30
                }
            ]
        return await OrderDAO.create(
            creator_id=creator_id,
            modifier_id=creator_id,
            plan_id=plan_id,
            techcard_id=techcard_id,
            count=count,
            customer=customer,
            status=status,
            distributions=distributions,
        )

    @classmethod
    async def create_billet_order(
            cls,
            creator_id=1,
            plan_id=1,
            product_id=4,
            count=33,
            customer=cfg.Providers.BILLET.value,
            status=cfg.ProductionStatuses.ARCHIVE
    ):
        return await OrderDAO.create(
            creator_id=creator_id,
            modifier_id=creator_id,
            plan_id=plan_id,
            product_id=product_id,
            count=count,
            customer=customer,
            status=status
        )


class DistributionOrderDataFactory:
    @classmethod
    async def create_distribution_order(
            cls,
            name=cfg.DistributionCenters.VKUSVILL.value[0],
            created_data=datetime(2025, 2, 27),
            shipment_date=datetime(2025, 2, 27),
            count=50,
            order_id=1,
            modifier_id=1
    ):
        order = await OrderDAO.get(id=order_id)
        distribution = await DistributionDAO.create(
            order=order,
            name=name,
            created_date=created_data,
            shipment_date=shipment_date,
            count=count,
            modifier_id=modifier_id
        )
        return distribution


class TaskDataFactory:
    @classmethod
    async def create_task(
            cls,
            workshop_recipient_id=5,
            plan_id=None,
            product_id=1,
            count_total=10,
            status=cfg.TaskStatuses.PLANNED.value,
            count_shipped=0,
            count_accepted=0
    ):
        product = await ProductDAO.get(id=product_id)
        return await TaskDAO.create(
            plan_id=plan_id,
            product_id=product_id,
            count_total=count_total,
            count_planned=count_total,
            workshop_recipient_id=workshop_recipient_id,
            count_shipped=count_shipped,
            count_accepted=count_accepted,
            status=status,
            workshop_cooking_id=product.workshop_id
        )

    @classmethod
    async def create_plan_tasks(cls):
        await WorkshopDataFactory.create_workshops()
        techcard_1 = await TechcardDataFactory.build_first_techcard(status=cfg.TechcardStatuses.DONE)
        plan = await PlanDataFactory.create_plan()
        order_1 = await OrderDataFactory.create_order(plan_id=plan.id, techcard_id=techcard_1.id, count=10)
        billet_product = (await ProductDAO.paginate(is_billet=True)).values[0]
        order_2 = await OrderDataFactory.create_billet_order(plan_id=plan.id, product_id=billet_product.id, count=33)
        plan = await PlanDAO.get(id=plan.id)
        await cls.create_task()
        return plan

    @classmethod
    def tasks_equal(cls, actual, expected):
        """Assert that two lists of tasks are equal after sorting"""
        sort_key = itemgetter('product_id', 'workshop_recipient_id', 'plan_id', 'count_total')
        actual_sorted = sorted(actual, key=sort_key)
        expected_sorted = sorted(expected, key=sort_key)

        assert actual_sorted == expected_sorted


class BatchDataFactory:
    @staticmethod
    async def create_batch(task_id, count_sent=100):
        batch_data = BatchRequest(task_id=task_id, count_sent=count_sent)
        batch = await BatchDAO.create_batch(
            sender_id=1,
            batch_data=batch_data
        )
        return batch


class BatchUnitDataFactory:
    @staticmethod
    async def create_batch_unit(
            batch_id: int,
            container_id: int,
            count: float
    ):
        req = BatchUnitRequest(
            container_id=container_id,
            count=count
        )
        return await BatchUnitDAO.create(
            batch_id=batch_id,
            container_id=req.container_id,
            count=req.count
        )


class IncomingControlDataFactory:
    @staticmethod
    async def create_incoming_control(
        user_creator_id=1,
        product_id=1,
        arrival_date=datetime(2025, 3, 15),
        pallet_number="12-34",
        vet_san_cert_number="123-456-7890",
        count=20,
        temperature=18
    ):
        data = {
            "user_creator_id": user_creator_id,
            "product_id": product_id,
            "arrival_date": arrival_date,
            "pallet_number": pallet_number,
            "vet_san_cert_number": vet_san_cert_number,
            "count": count,
            "temperature": temperature
        }
        incoming_control = await IncomingControlDAO.create(**data)
        return incoming_control


class PalletCheckDataFactory:
    @staticmethod
    async def create_pallet_check(
            pallet_checks=None,
            incoming_control_id=1
    ):
        if pallet_checks is None:
            pallet_checks = [
                {
                    "type_id": 1,
                    'incoming_control_id': incoming_control_id,
                    "status": True
                },
                {
                    "type_id": 2,
                    'incoming_control_id': incoming_control_id,
                    "status": True
                },
                {
                    "type_id": 3,
                    'incoming_control_id': incoming_control_id,
                    "status": True
                },
                {
                    "type_id": 4,
                    'incoming_control_id': incoming_control_id,
                    "status": False,
                    "mismatch_info": "обнаружена плесень"
                }
            ]
        pallet_checks = await PalletCheckDAO.create_many(
            values_list=pallet_checks
        )
        return pallet_checks


class PalletCheckTypeDataFactory:
    @staticmethod
    async def create_pallet_check_types(
        check_types: list[dict[str, str]] = pallet_check_types
    ):
        result = await PalletCheckTypeDAO.create_many(values_list=check_types)
        return result


class InventoryDataFactory:
    @staticmethod
    async def create_inventory(date: datetime = datetime(2025, 5, 8)):
        return await InventoryDAO.create_inventory(
            inventory_data=InventoryRequest(date=date)
        )

class InspectionDataFactory:
    @staticmethod
    async def create_inspection(
            sector: int = 1,
            workshop_manager_id: Optional[UUID] = None,
            user_creator_id: Optional[UUID] = None,
    ):
        if user_creator_id is None:
            user = await UserDataFactory.create_quality_control_manager()
        else:
            user=None
        if workshop_manager_id is None:
            workshops = await WorkshopDataFactory.create_workshops()
            workshop_ids = [workshop.id for workshop in workshops]
            workshop_manager = await UserDataFactory.create_workshop_manager(workshop_ids=workshop_ids)

        return await InspectionDAO.create(
            user_creator_id=user_creator_id if user_creator_id is not None else user.id,
            created_date=datetime.now(),
            sector=sector,
            workshop_manager_id=workshop_manager_id if workshop_manager_id is not None else workshop_manager.id
        ), user

    @staticmethod
    async def create_bucket(
            bucket_name: str = cfg.MinIOBucketNames.QuantityControl.value
    ):
        await minio._ensure_bucket_exists(bucket_name)


    @staticmethod
    async def create_inspections(
            sectors: list[int] = [1, 2, 3],
    ):
        user = await UserDataFactory.create_quality_control_manager()
        workshops = await WorkshopDataFactory.create_workshops()
        workshop_ids = [workshop.id for workshop in workshops]
        workshop_manager = await UserDataFactory.create_workshop_manager(workshop_ids=workshop_ids)
        inspections = []
        for sector in sectors:
            inspection = await InspectionDAO.create(
                user_creator_id=user.id,
                created_date=datetime.now(),
                sector=sector,
                workshop_manager_id=workshop_manager.id
            )
            inspections.append(inspection)
        return inspections, user

class DeviationDomainDataFactory:
    @staticmethod
    async def create_deviation_domain(
            name: str = "test_deviation_domain",
            description: str = "test_deviation_domain_description",
    ):
        return await DeviationDomainDAO.create(
            name=name,
            description=description
        )
    @staticmethod
    async def create_deviation_domains(
            names: list[str] = ["test_deviation_domain_1", "test_deviation_domain_2"],
            descriptions: list[str] = ["test_deviation_domain_description_1", "test_deviation_domain_description_2"]
    ):
        deviation_domains = []
        for name, description in zip(names, descriptions):
            deviation_domain_db = await DeviationDomainDAO.create(
                name=name,
                description=description
            )
            deviation_domains.append(deviation_domain_db)
        return deviation_domains

class DeviationDataFactory:
    @staticmethod
    async def create_deviation(
            inspection_id: UUID,
            deviation_domain_id: UUID,
            description: str = "test_deviation_description",
            type: str = cfg.DeviationTypes.DEVIATE.value,
    ):
        return await DeviationDAO.create(
            inspection_id=inspection_id,
            type=type,
            deviation_domain_id=deviation_domain_id,
            description=description
        )
    @staticmethod
    async def create_deviations(
            inspection_id: UUID,
            deviation_domain_id: UUID,
            descriptions: list[str] = ["test_deviation_description_1", "test_deviation_description_2"],
            types: list[str] = [cfg.DeviationTypes.DEVIATE.value, cfg.DeviationTypes.REMARK.value]
    ):
        deviations = []
        for description, type in zip(descriptions, types):
            deviation_db = await DeviationDAO.create(
                inspection_id=inspection_id,
                type=type,
                deviation_domain_id=deviation_domain_id,
                description=description
            )
            deviations.append(deviation_db)
        return deviations


class CustomerDataFactory:
    @staticmethod
    async def create_customer(
            name: str = "Тестовый заказчик"
    ):
        from src.customer.dao import CustomerDAO

        data = {
            'name': name
        }
        customer = await CustomerDAO.create(**data)
        return customer

    @staticmethod
    async def create_customers(
            names: list[str] = None
    ):
        from src.customer.dao import CustomerDAO

        if names is None:
            names = [
                "ООО Рога и копыта",
                "ИП Иванов И.И.",
                "ЗАО Производственная компания",
                "АО Торговый дом"
            ]

        customers = []
        for name in names:
            customer = await CustomerDAO.create(name=name)
            customers.append(customer)

        return customers


class DistributionCustomerDataFactory:
    @staticmethod
    async def create_distribution_customer(
            customer_id: UUID,
            name: str = "Тестовое распределение"
    ):
        from src.distribution_customer.dao import DistributionCustomerDAO

        data = {
            'customer_id': customer_id,
            'name': name
        }
        distribution_customer = await DistributionCustomerDAO.create(**data)
        return distribution_customer

    @staticmethod
    async def create_distribution_customers(
            customer_id: UUID,
            names: list[str] = None
    ):
        from src.distribution_customer.dao import DistributionCustomerDAO

        if names is None:
            names = [
                "ВВ Вешки",
                "ВВ Домодедово",
                "ВВ Химки",
                "ВВ Щелково",
                "ВВ Митино"
            ]

        distribution_customers = []
        for name in names:
            dist_customer = await DistributionCustomerDAO.create(
                customer_id=customer_id,
                name=name
            )
            distribution_customers.append(dist_customer)

        return distribution_customers

    @staticmethod
    async def create_distribution_customer_with_customer(
            customer_name: str = "Тестовый заказчик",
            distribution_name: str = "Тестовое распределение"
    ):
        """Создает заказчика и распределение для него"""
        from src.customer.dao import CustomerDAO
        from src.distribution_customer.dao import DistributionCustomerDAO

        # Создаем заказчика
        customer = await CustomerDAO.create(name=customer_name)

        # Создаем распределение для заказчика
        distribution_customer = await DistributionCustomerDAO.create(
            customer_id=customer.id,
            name=distribution_name
        )

        return customer, distribution_customer
