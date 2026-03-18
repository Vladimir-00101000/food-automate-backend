import pytest
from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship, selectinload
from src.dao.database import Base, int_pk, engine
from src.dao.base import BaseDAO


# Первая тестовая модель
class TestModel(Base):
    __test__ = False
    __tablename__ = 'testmodels'
    __table_args__ = {'extend_existing': True}
    _tablename: str = "Тестовая сущность"
    id: Mapped[int_pk]
    name: Mapped[str] = mapped_column()
    value: Mapped[int] = mapped_column()
    # Внешний ключ для связи с RelatedModel
    related_id: Mapped[int] = mapped_column(ForeignKey('relatedmodels.id'),
                                            nullable=True)
    # Отношение к RelatedModel
    related = relationship("RelatedModel", back_populates="test_models",
                           uselist=False)


# Вторая тестовая модель, на которую ссылается TestModel
class RelatedModel(Base):
    __tablename__ = 'relatedmodels'
    __table_args__ = {'extend_existing': True}
    _tablename: str = "Связанная сущность"
    id: Mapped[int_pk]
    description: Mapped[str] = mapped_column()
    test_models = relationship("TestModel", back_populates="related")


# DAO для TestModel с использованием корректного loader‑опциона
class TestModelDAO(BaseDAO[TestModel]):
    model = TestModel
    options = [selectinload(TestModel.related)]


# DAO для RelatedModel
class RelatedModelDAO(BaseDAO[RelatedModel]):
    model = RelatedModel


# Фикстура для создания базы данных в тестовой среде
@pytest.fixture(scope="function")
async def create_database(clean_db):
    """Создает тестовую базу данных и таблицы."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


# Фабрика для создания тестовых записей
class TestModelDataFactory:
    @staticmethod
    async def create_entry(name: str = "test", value: int = 9,
                           related_id: int = None):
        return await TestModelDAO.create(name=name, value=value,
                                         related_id=related_id)

    @staticmethod
    async def create_multiple_entries(entries: list[dict]):
        return await TestModelDAO.create_many(values_list=entries)

    @staticmethod
    async def create_with_related(name: str = "test", value: int = 9,
                                  description: str = "default"):
        related = await RelatedModelDAO.create(description=description)
        return await TestModelDAO.create(name=name, value=value,
                                         related_id=related.id)


class TestModelConstrained(Base):
    __tablename__ = 'testmodels_constrained'
    __table_args__ = {'extend_existing': True}
    _tablename: str = "Тестовая сущность (с ограничениями)"
    id: Mapped[int_pk]
    name: Mapped[str] = mapped_column(String(50), unique=True)
    value: Mapped[int] = mapped_column()
    # Внешний ключ для связи с RelatedModelConstrained
    related_id: Mapped[int] = mapped_column(
        ForeignKey('relatedmodels_constrained.id'),
        nullable=True)
    # Отношение к RelatedModelConstrained
    related = relationship("RelatedModelConstrained",
                           back_populates="test_models")


# Модель для связанной сущности с ограничениями
class RelatedModelConstrained(Base):
    __tablename__ = 'relatedmodels_constrained'
    __table_args__ = {'extend_existing': True}
    _tablename: str = "Связанная сущность (с ограничениями)"
    id: Mapped[int_pk]
    description: Mapped[str] = mapped_column()
    test_models = relationship("TestModelConstrained",
                               back_populates="related")


# DAO для TestModelConstrained с корректным loader‑опционом
class TestModelConstrainedDAO(BaseDAO[TestModelConstrained]):
    model = TestModelConstrained
    options = [selectinload(TestModelConstrained.related)]


# DAO для RelatedModelConstrained
class RelatedModelConstrainedDAO(BaseDAO[RelatedModelConstrained]):
    model = RelatedModelConstrained
