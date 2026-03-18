import os
from enum import Enum
from typing import Self

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    SECRET_KEY: str
    ALGORITHM: str
    DB_HOST: str
    DB_PORT: int
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: str
    EMAIL_PASSWORD: str
    EMAIL_SENDER: str
    SMTP_SERVER: str
    SMTP_PORT: int
    MINIO_ACCESS_KEY: str
    MINIO_SECRET_KEY: str
    MINIO_ENDPOINT: str
    WEB_MINIO_ENDPOINT: str
    LOGGING_FILE: bool
    LOGGING_FILE_NAME: str
    REQUEST_LOGGING_FILE_NAME: str
    PATH_PDF_TECHCARD: str

    @staticmethod
    def get_env_file() -> str:
        if env_file := os.getenv('ENV_FILE'):
            return os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "..", env_file
            )
        return os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", ".env"
        )

    model_config = SettingsConfigDict(env_file=get_env_file())


settings = Settings()


def get_db_url() -> str:
    return (
        f"postgresql+asyncpg://{settings.DB_USER}:{settings.DB_PASSWORD}@"
        f"{settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}"
    )


def get_logging_info() -> tuple:
    log_filename = settings.LOGGING_FILE_NAME
    return log_filename, settings.LOGGING_FILE


def get_auth_secrets() -> dict:
    return {"secret_key": settings.SECRET_KEY, "algorithm": settings.ALGORITHM}


def endp_logging_info() -> str:
    log_filename = settings.REQUEST_LOGGING_FILE_NAME
    return log_filename


def get_path_pdf_techcard() -> str:
    return settings.PATH_PDF_TECHCARD


workshops = [
    {'name': 'Склад', 'parent_id': None,
     'workshop_type': 'acceptanceworkshop'},
    {'name': 'Склад сырья', 'parent_id': 1,
     'workshop_type': 'acceptanceworkshop'},
    {'name': 'Склад упаковки', 'parent_id': 1,
     'workshop_type': 'acceptanceworkshop'},
    {'name': 'Кухня', 'parent_id': None,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Участок растаривания и подготовки',
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Мясной цех', 'parent_id': 4,
     'workshop_type': 'intermediateworkshop', 'is_queue': True},
    {'name': 'Горячий цех', 'parent_id': 4,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Рыбный', 'parent_id': 4,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Коренной', 'parent_id': 4,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Слайсер/соус', 'parent_id': 4,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Яйцебитня', 'parent_id': 4,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Цех теста', 'parent_id': None,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Цех мелкоштучки', 'parent_id': None,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Цех сборки', 'parent_id': None,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Участок блинный', 'parent_id': None,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Цех кондитерский', 'parent_id': None,
     'workshop_type': 'intermediateworkshop', 'is_splitting': True,
     'is_queue': True},
    {'name': 'Участок выпечки', 'parent_id': None,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Цех упаковки', 'parent_id': None,
     'workshop_type': 'intermediateworkshop'},
    {'name': 'Склад готовой продукции', 'parent_id': None,
     'workshop_type': 'deliveryworkshop'},
    {'name': 'Цех кондитерский линия 1', 'parent_id': 16,
     'workshop_type': 'intermediateworkshop', 'is_queue': True},
    {'name': 'Цех кондитерский линия 2', 'parent_id': 16,
     'workshop_type': 'intermediateworkshop', 'is_queue': True},
]


pallet_check_types = [
    {'name': 'Документация, информация'},
    {'name': 'Внешний вид, хим-физ пок-ли'},
    {'name': 'Органолепт. показатели, консистенция'},
    {'name': 'Лабораторные исследования'}
]


class Config:
    _instance = None

    def __new__(cls) -> Self:
        if cls._instance is None:
            cls._instance = object.__new__(cls)
        return cls._instance

    product_code_tag = "МН-"
    plan_code_tag = "ПП-"

    class ErrorMessages(str, Enum):
        WORKSHOPERROR = "Цех с таким именем уже существует"
        USERERROR = "Пользователь с такой почтой уже существует"
        USERFIOERROR = "Пользователь с таким ФИО уже существует"
        TECHCARDERROR = "Техкарта с таким именем уже существует"
        TECHCARDPRODUCTERROR = "Главный продукт у техкарты уже существует"
        PRODUCTERROR = "Продукт с таким кодом уже существует"
        PRODUCTNAMEERROR = "Продукт с таким именем уже существует"
        PLANERROR = "План с таким кодом уже существует"
        WORKPLANERROR = "Смена уже запущена"
        TASKERROR = "Не все задачи с предыдущей смены выполнены"
        SUPPLYERROR = "Такой запас уже существует в данном цехе"
        ORDERERROR = "Заказ можно создать только по готовой техкарте"
        INCOMINGCONTROLERROR = "Такой входной контроль уже существует"
        INVENTORYERROR = "Инвентаризация с такой датой уже существует"

    class UserRoles(str, Enum):
        ADMIN = "admin"
        WORKSHOPMANAGER = "workshopmanager"
        QUALITYCONTROLMANAGER = "qualitycontrolmanager"
        PRODUCTIONMANAGER = "productionmanager"

    class TechcardStatuses(str, Enum):
        ARCHIVE = "archive"
        WORK = "work"
        DONE = "done"

    class ProductMeasure(str, Enum):
        KG = "kg"
        CTN = "ctn"
        PSC = "psc"
        PCG = "pcg"
        L = "l"
        M = "m"

    class ProductionStatuses(str, Enum):
        ARCHIVE = "archive"
        WORK = "work"
        DONE = "done"

    class TaskStatuses(str, Enum):
        ARCHIVE = "archive"
        WORK = "work"
        DONE = "done"
        PAUSED = "paused"
        CLOSED = "closed"
        PLANNED = "planned"

    class ProductStatuses(str, Enum):
        DONE = "done"
        MATERIAL = 'material'
        SEMIPRODUCT = 'semiproduct'

    class InventoryStatuses(str, Enum):
        PLANNED = "planned"
        CONDUCTED = "conducted"

    class WorkshopType(str, Enum):
        INTERMEDIATEWORKSHOP = "intermediateworkshop"
        ACCEPTANCEWORKSHOP = "acceptanceworkshop"
        DELIVERYWORKSHOP = "deliveryworkshop"

    workshop_product_mapping = {
        ProductStatuses.DONE: WorkshopType.DELIVERYWORKSHOP,
        ProductStatuses.MATERIAL: WorkshopType.ACCEPTANCEWORKSHOP,
        ProductStatuses.SEMIPRODUCT: WorkshopType.INTERMEDIATEWORKSHOP
    }

    class TaskAction(str, Enum):
        SEND = "send"
        ACCEPT = "accept"
        SUSPEND = "suspend"
        START = "start"
        END = "end"
        RESUME = "resume"
        REORDER = "reorder"

    class Providers(str, Enum):
        VKUSVILL = "vkusvill"
        PEREKRESTOK = "perekrestok"
        SAMOKAT = "samokat"
        FOODIDEOLOGY = "foodideology"
        BILLET = "billet"

    class Customers(str, Enum):
        VKUSVILL = "Вкусвилл"
        PEREKRESTOK = "Перекресток"
        SAMOKAT = "Самокат"

    class TechcardCodeTag(str, Enum):
        VKUSVILL = "ВВ-"
        PEREKRESTOK = "ПР-"
        SAMOKAT = "СМ-"

    class DistributionCenters(list[str], Enum):
        # Порядок не менять!
        VKUSVILL = ["ВВ Вешки", "ВВ Домодедово", "ВВ Питер", "ВВ Питер(Вешки)",
                    "ВВ Домодедово(Первые Ворота)", "ВВ Питер(Транзит)"]
        PEREKRESTOK = ["Северный", "Долгопрудный", "Калитниковская"]
        SAMOKAT = ["Москва", "Фрязино", "Пушкино"]
        FOODIDEOLOGY = []
        BILLET = []

    class MinIOBucketNames(str, Enum):
        DEVIATION_PHOTO = "deviation-photo"
        QuantityControl = "quantity-control"
        INVOICE_PHOTO = "invoice-photo"

    class DeviationTypes(str, Enum):
        DEVIATE = "deviation"
        REMARK = "remark"


cfg = Config()


deviation_domains = [
    {
        'name': 'Техническое состояние объекта',
        'description': 'Техническое состояние объекта( пол, стены, окна, подоконники, колоны, двери, ручки, силиконовые занавесы, рукава распределения воздуха' # noqa
    },
    {
        'name': 'Техническое состояние оборудования',
        'description': 'Техническое состояние основного технологического оборудования, впомогательного оборудования, инвентаря - столы, раковины, емкости, инструмент, дезинсекционные лампы' # noqa
    },
    {
        'name': 'Санитарное состояние оборудования',
        'description': 'Санитарное состояние основного и вспомогательного оборудования, инвентаря столы, раковины, емкости, инструмент, дезинсекционные лампы, оборотная тара' # noqa
    },
    {
        'name': 'Личная гигиена',
        'description': 'Внешний вид сотрудников (спецодежда, украшения, гигиена)' # noqa
    },
    {
        'name': 'Маркировка',
        'description': ''
    },
    {
        'name': 'Технология',
        'description': 'Соблюдение технологических процессов (соответствие цвета тележек, размещение стоек, продукции, температурные условия, сроки хранения)' # noqa
    },
]

measure_map = {
    "kg": "кг",
    "ctn": "ц",
    "psc": "шт",
    "pcg": "короб",
    "l": "л",
    "m": "м"
}

sectors = {
    1: "Сектор 1 – СГП",
    2: "Сектор 2 – ск. сырья",
    3: "Сектор 3 – упаков.",
    4: "Сектор 4 – корек, цех начин.",
    5: "Сектор 5 – спайс, соус",
    6: "Сектор 6 – гор. цех, охл",
    7: "Сектор 7 – мойка, кор. прав",
    8: "Сектор 8 – раздат., приём пищи",
    9: "Сектор 9 – офис",
    10: "Сектор 10 – МШП",
    11: "Сектор 11 – лифт",
    12: "Сектор 12 – тесто, печи",
    13: "Сектор 13 – мойка 2 эт",
    14: "Сектор 14 – сборка",
    15: "Сектор 15 – кондитер",
    16: "Сектор 14А – сборка",
}
