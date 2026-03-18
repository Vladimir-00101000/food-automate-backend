import pytest
from tests.unit.utils import (
    TestModel,
    TestModelDAO,
    RelatedModelDAO,
    TestModelDataFactory,
    create_database,
    TestModelConstrainedDAO,
    RelatedModelConstrainedDAO,
)
from fastapi import HTTPException
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.dao.database import engine

NUM_ENTRIES = 10000


@pytest.mark.asyncio
async def test_get(create_database: None):
    """
    Проверяет метод get для получения записи по идентификатору.
    Сценарии:
      1. Успешное получение существующей записи с загруженными связанными данными.
      2. Запрос несуществующей записи.
      3. Граничные значения id (0, отрицательное, слишком большое).
      4. Дополнительная фильтрация (создание нескольких записей).
    """
    # 1. Успешное получение
    related = await RelatedModelDAO.create(returning=True,
                                           description="JoinedRelated")
    created = await TestModelDAO.create(returning=True, name="GetTest",
                                        value=10, related_id=related.id)
    retrieved = await TestModelDAO.get(id=created.id)
    assert retrieved.id == created.id
    assert retrieved.name == "GetTest"
    assert retrieved.value == 10
    assert retrieved.related is not None
    assert retrieved.related.description == "JoinedRelated"

    # 2. Несуществующий id
    with pytest.raises(HTTPException) as exc_info:
        await TestModelDAO.get(id=999999)
    assert exc_info.value.status_code == 404

    # 3. Граничные значения id
    for invalid_id in [0, -1, 10 ** 9]:
        with pytest.raises(HTTPException) as exc_info:
            await TestModelDAO.get(id=invalid_id)
        assert exc_info.value.status_code == 404

    # 4. Дополнительная фильтрация – создаём несколько записей
    await TestModelDataFactory.create_entry(name="FilterTest1", value=1)
    await TestModelDataFactory.create_entry(name="FilterTest2", value=2)
    await TestModelDataFactory.create_entry(name="FilterTest3", value=3)


@pytest.mark.asyncio
async def test_large_update_many(create_database: None):
    """
    Создаёт 1000 записей, затем обновляет каждую запись (например, увеличивает значение на 100)
    и проверяет, что порядок обновлённых объектов совпадает с порядком исходных записей.
    """
    # Создаем исходные записи
    start = time.perf_counter()
    entries = [{"name": f"User_{i:05d}", "value": i} for i in range(1000)]

    created_entries = await TestModelDAO.create_many(values_list=entries,
                                                     returning=True)

    # Подготавливаем список обновлений: увеличиваем значение на 100
    update_list = [{"id": entry.id, "value": entry.value + 100} for entry in
                   created_entries]
    updated_entries = await TestModelDAO.update_many(values_list=update_list,
                                                     returning=True)

    expected_ids = [entry.id for entry in created_entries]
    actual_ids = [entry.id for entry in updated_entries]
    assert actual_ids == expected_ids, "Порядок обновленных записей не сохранен"

    # Дополнительно проверяем значения
    for orig, upd in zip(created_entries, updated_entries):
        assert upd.value == orig.value + 100
    total_time = time.perf_counter() - start
    print(f"Обновление 1000 записей заняло {total_time:.2f} секунд")


@pytest.mark.asyncio
async def test_large_delete_many(create_database: None):
    """
    Создаёт 1000 записей, затем удаляет их с помощью delete_many и проверяет,
    что порядок удаленных объектов соответствует порядку, переданному в список id.
    """
    start = time.perf_counter()
    entries = [{"name": f"User_{i:05d}", "value": i} for i in range(1000)]
    created_entries = await TestModelDAO.create_many(values_list=entries,
                                                     returning=True)

    ids = [entry.id for entry in created_entries]
    deleted_entries = await TestModelDAO.delete_many(ids=ids, returning=True)

    deleted_ids = [entry.id for entry in deleted_entries]
    assert deleted_ids == ids, "Порядок удаленных записей не сохранен"

    # Дополнительно проверяем, что после удаления записи действительно не находятся в БД
    for _id in ids[:10]:  # проверим первые 10 записей
        with pytest.raises(Exception):
            await TestModelDAO.get(id=_id)
    total_time = time.perf_counter() - start
    print(f"Удаление 1000 записей заняло {total_time:.2f} секунд")


@pytest.mark.asyncio
async def test_update_many(create_database: None):
    """
    Проверяет массовое обновление записей через метод update_many.
    Сценарии:
      1. Успешное массовое обновление нескольких записей.
      2. Обработка пустого списка обновлений.
      3. Отсутствие ключа 'id' в одном из обновлений.
      4. Обновление с несуществующим id.
      5. Проверка количества обновлённых записей.
    """
    # 1. Массовое обновление
    entries = [
        {"name": "UpdateSuccess1", "value": 1},
        {"name": "UpdateSuccess2", "value": 2},
    ]
    created = await TestModelDAO.create_many(values_list=entries,
                                             returning=True)
    update_list = [{"id": entry.id, "value": entry.value + 10} for entry in
                   created]
    updated = await TestModelDAO.update_many(values_list=update_list,
                                             returning=True)
    assert isinstance(updated, list)
    assert len(updated) == len(update_list)
    for orig, upd in zip(created, updated):
        assert upd.value == orig.value + 10

    # 2.1 Пустой список обновлений(returning=False)
    result = await TestModelDAO.update_many(values_list=[], returning=False)
    assert result is None
    # 2.2 Пустой список обновлений(returning=True)
    result = await TestModelDAO.update_many(values_list=[], returning=True)
    assert result == []
    # 3. Отсутствие ключа "id"
    with pytest.raises(HTTPException):
        await TestModelDAO.update_many(values_list=[{"value": 100}],
                                       returning=False)

    # 4. Обновление с несуществующим id
    entry = await TestModelDAO.create(returning=True, name="PartialTest",
                                      value=5)
    update_list = [{"id": entry.id, "value": 15}, {"id": 9999, "value": 20}]
    with pytest.raises(HTTPException) as exc_info:
        await TestModelDAO.update_many(values_list=update_list, returning=True)
    assert exc_info.value.status_code == 404

    # 5. Проверка количества обновлённых записей
    entries = [{"name": f"CountTest{i}", "value": i} for i in range(5)]
    created = await TestModelDAO.create_many(values_list=entries,
                                             returning=True)
    update_list = [{"id": entry.id, "value": entry.value + 100} for entry in
                   created]
    updated = await TestModelDAO.update_many(values_list=update_list,
                                             returning=True)
    assert isinstance(updated, list)
    assert len(updated) == 5
    for upd in updated:
        assert upd.value >= 100


@pytest.mark.asyncio
async def test_delete_many(create_database: None):
    """
    Проверяет массовое удаление записей через метод delete_many.
    Сценарии:
      1. Успешное массовое удаление нескольких записей.
      2. Обработка пустого списка id.
      3. Массовое удаление, если один из id не существует.
    """
    # 1. Успешное массовое удаление
    entries = [
        {"name": "ModelA", "value": 3},
        {"name": "ModelB", "value": 4},
    ]
    created_entries = await TestModelDAO.create_many(values_list=entries,
                                                     returning=True)
    ids = [entry.id for entry in created_entries]
    deleted = await TestModelDAO.delete_many(ids=ids, returning=True)
    assert isinstance(deleted, list)
    assert len(deleted) == len(ids)

    # 2. Пустой список id
    result = await TestModelDAO.delete_many(ids=[], returning=False)
    # Если метод возвращает None, проверяем именно это
    assert result is None
    result_ret = await TestModelDAO.delete_many(ids=[], returning=True)
    assert result_ret == []

    # 3. Массовое удаление с несуществующим id
    entry = await TestModelDAO.create(returning=True, name="PartialDeleteTest",
                                      value=5)
    valid_id = entry.id
    invalid_id = 99999
    with pytest.raises(HTTPException) as exc_info:
        await TestModelDAO.delete_many(ids=[valid_id, invalid_id],
                                       returning=True)
    assert exc_info.value.status_code in (404, 409)
    assert "не существует" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_paginate(create_database: None):
    """
    Проверяет работу метода paginate.
    Сценарии:
      1. Корректное разбиение набора записей на страницы.
      2. Пагинация без разбиения (page_size = -1).
      3. Обработка номера страницы меньше 1.
      4. Запрошенная страница превышает допустимое значение.
      5. Поиск по текстовым полям.
      6. Применение дополнительных фильтров.
      7. Фильтрация по значению None.
    """
    # 1. Пагинация: создаём 12 записей
    for i in range(12):
        await TestModelDataFactory.create_entry(name=f"PaginateTest{i}",
                                                value=i)
    result_page2 = await TestModelDAO.paginate(page=2, page_size=5)
    assert result_page2.total == 12
    assert result_page2.page == 2
    assert result_page2.pages == 3
    assert len(result_page2.values) == 5

    result_page3 = await TestModelDAO.paginate(page=3, page_size=5)
    assert result_page3.total == 12
    assert result_page3.page == 3
    assert len(result_page3.values) == 2

    # 2. Пагинация без разбиения (page_size = -1)
    all_result = await TestModelDAO.paginate(page=1, page_size=-1)
    assert all_result.pages == 1
    assert all_result.total == len(all_result.values)

    # 3. Обработка номера страницы меньше 1
    result_page0 = await TestModelDAO.paginate(page=0, page_size=5)
    assert result_page0.page == 1

    # 4. Запрошенная страница превышает максимально допустимое значение
    for i in range(3):
        await TestModelDataFactory.create_entry(name=f"BoundaryTest{i}",
                                                value=i)
    boundary_result = await TestModelDAO.paginate(
        page=10,
        page_size=2,
        search_query="boundarytest",
        search_fields=["name"]
    )
    assert boundary_result.pages == 2
    assert boundary_result.page == 2
    assert len(boundary_result.values) in (1, 2)

    # 5. Поиск по текстовым полям
    await TestModelDataFactory.create_entry(name="SearchTestA", value=100)
    await TestModelDataFactory.create_entry(name="SearchTestB", value=200)
    await TestModelDataFactory.create_entry(name="OtherTest", value=300)
    search_result = await TestModelDAO.paginate(
        page=1,
        page_size=-1,
        search_query="searchtest",
        search_fields=["name"]
    )
    assert search_result.total == 2
    for item in search_result.values:
        assert "searchtest" in item.name.lower()

    # 6. Применение дополнительных фильтров
    await TestModelDataFactory.create_entry(name="FilterEntry1", value=999)
    await TestModelDataFactory.create_entry(name="FilterEntry2", value=999)
    await TestModelDataFactory.create_entry(name="FilterEntry3", value=888)
    filter_result = await TestModelDAO.paginate(page=1, page_size=-1,
                                                value=999)
    assert filter_result.total == 2
    for item in filter_result.values:
        assert item.value == 999

    # 7.include_nullable = False & related_id = None
    await TestModelDataFactory.create_with_related(
        name="PaginateTest",
        value=100
    )
    for i in range(12):
        check_id = await TestModelDataFactory.create_entry(
            name=f"PaginateTest{i}", value=i)
    result_page7 = await TestModelDAO.paginate(
        page=2,
        page_size=5,
        related_id=None,
        include_nullable=False
    )

    assert result_page7.total == 34
    assert result_page7.page == 2
    assert result_page7.pages == 7
    assert check_id.related_id is None
    # 8.include_nullable = True & related_id = None
    for i in range(12):
        check_id = await TestModelDataFactory.create_entry(
            name=f"PaginateTest{i}", value=i)
    result_page8 = await TestModelDAO.paginate(
        page=2,
        page_size=5,
        related_id=None,
    )
    assert result_page8.total == 45
    assert result_page8.page == 2
    assert result_page8.pages == 9
    assert check_id.related_id is None
    # 9. include_nullable = False & related_id = not None
    instance = await TestModelDataFactory.create_with_related(
        name=f"PaginateTest{i}",
        value=i
    )
    related_id = instance.related.id
    for i in range(12):
        check_id = await TestModelDataFactory.create_entry(
            related_id=related_id)
    result_page9 = await TestModelDAO.paginate(
        page=2,
        page_size=5,
        related_id=related_id,
        include_nullable=False
    )
    assert result_page9.total == 13
    assert result_page9.page == 2
    assert result_page9.pages == 3
    assert instance.related_id is not None
    assert check_id.related_id is not None


@pytest.mark.asyncio
async def test_create(create_database):
    """
    Проверяет создание записей в базе данных через TestModelConstrainedDAO.
    Сценарии:
      1. Успешное создание записи.
      2. Ошибка при отсутствии обязательного поля 'value'.
      3. Ошибка при отсутствии обязательного поля 'name'.
      4. Нарушение уникального ограничения для поля 'name'.
      5. Проверка ограничения длины для поля 'name'.
      6. Создание записи с корректно заданным внешним ключом.
      7. Ошибка при создании записи с некорректным внешним ключом.
    """
    # 1. Успешное создание
    test_data = {"name": "test", "value": 9}
    created = await TestModelConstrainedDAO.create(returning=True, **test_data)
    assert created.id is not None
    assert created.name == "test"
    assert created.value == 9

    # 2. Отсутствует обязательное поле "value"
    test_data_no_value = {"name": "test2"}
    with pytest.raises(HTTPException) as exc_info:
        await TestModelConstrainedDAO.create(returning=True,
                                             **test_data_no_value)
    assert exc_info.value.status_code == 500
    assert "произошла ошибка при обработке запроса" in exc_info.value.detail.lower()

    # 3. Отсутствует обязательное поле "name"
    test_data_no_name = {"value": 9}
    with pytest.raises(HTTPException) as exc_info:
        await TestModelConstrainedDAO.create(returning=True,
                                             **test_data_no_name)
    assert exc_info.value.status_code == 500
    assert "произошла ошибка при обработке запроса" in exc_info.value.detail.lower()

    # 4. Нарушение уникального ограничения для "name"
    first_record = await TestModelConstrainedDAO.create(returning=True,
                                                        name="unique_name",
                                                        value=1)
    assert first_record.id is not None
    with pytest.raises(HTTPException) as exc_info:
        await TestModelConstrainedDAO.create(returning=True,
                                             name="unique_name", value=2)
    # Если в cfg.ErrorMessages нет правила для уникальности, ожидаем 500, иначе 409
    assert exc_info.value.status_code in (409, 500)

    # 5. Проверка ограничения длины для поля "name"
    too_long_name = "A" * 100
    with pytest.raises(HTTPException) as exc_info:
        await TestModelConstrainedDAO.create(returning=True,
                                             name=too_long_name, value=1)
    assert exc_info.value.status_code == 500
    assert "произошла ошибка при обработке запроса" in exc_info.value.detail.lower()
    max_name = "B" * 50
    created = await TestModelConstrainedDAO.create(returning=True,
                                                   name=max_name, value=2)
    assert created.id is not None
    assert created.name == max_name

    # 6. Создание записи с корректно заданным внешним ключом
    related = await RelatedModelConstrainedDAO.create(returning=True,
                                                      description="NormalRelated")
    created = await TestModelConstrainedDAO.create(returning=True,
                                                   name="ValidFK", value=10,
                                                   related_id=related.id)
    assert created.related_id == related.id
    assert created.related.description == "NormalRelated"

    # 7. Попытка создания записи с некорректным внешним ключом
    with pytest.raises(HTTPException) as exc_info:
        await TestModelConstrainedDAO.create(returning=True, name="HasWrongFK",
                                             value=5, related_id=999999)
    assert exc_info.value.status_code == 404
    assert "не существует" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_large_create_many(create_database):
    """
    Проверяет, что метод create_many возвращает созданные объекты в том же порядке,
    что и в исходном списке, даже при 10 000 записях.
    """
    entries = [{"name": f"User_{i:05d}", "value": i} for i in
               range(NUM_ENTRIES)]
    created_entries = await TestModelDAO.create_many(values_list=entries,
                                                     returning=True)

    expected_order = [entry["name"] for entry in entries]
    actual_order = [entry.name for entry in created_entries]

    # Для наглядности можно сравнить первые 10 записей
    assert actual_order == expected_order, (
        f"Ожидаемый порядок (первые 10): {expected_order[:10]}, получен: {actual_order[:10]}"
    )


@pytest.mark.asyncio
async def test_delete(create_database):
    """
    Проверяет удаление записей через метод delete.
    Сценарии:
      1. Успешное удаление существующей записи.
      2. Попытка удаления несуществующей записи.
      3. Удаление родительской записи с дочерними записями.
    """
    # 1. Успешное удаление записи
    test_data = {"name": "DeleteTest", "value": 9}
    created = await TestModelDAO.create(returning=True, **test_data)
    await TestModelDAO.delete(id=created.id)
    with pytest.raises(HTTPException) as exc_info:
        await TestModelDAO.get(id=created.id)
    assert exc_info.value.status_code == 404

    # 2. Попытка удаления несуществующей записи
    with pytest.raises(HTTPException) as exc_info:
        await TestModelDAO.delete(id=99999)
    assert exc_info.value.status_code == 404

    # 3. Удаление родительской записи с дочерними записями
    parent = await RelatedModelDAO.create(returning=True,
                                          description="ParentForDelete")
    child = await TestModelDAO.create(returning=True, name="ChildDeleteTest",
                                      value=1, related_id=parent.id)
    try:
        await RelatedModelDAO.delete(id=parent.id)
    except HTTPException as exc:
        assert exc.status_code in (409, 500)
    else:
        with pytest.raises(HTTPException) as exc_info:
            await RelatedModelDAO.get(id=parent.id)
        assert exc_info.value.status_code == 404
        try:
            child_after = await TestModelDAO.get(id=child.id)
        except HTTPException as exc_child:
            assert exc_child.status_code == 404
        else:
            assert child_after.related_id is None


@pytest.mark.asyncio
async def test_update(create_database):
    """
    Проверяет обновление записей через метод update.
    Сценарии:
      1. Полное обновление с возвратом обновлённого объекта.
      2. Частичное обновление.
      3. Обновление несуществующей записи.
      4. Нарушение уникального ограничения.
      5. Некорректный внешний ключ.
      6. Проверка ограничения длины для поля "name".
    """
    # 1. Полное обновление (используем TestModelDAO без ограничений)
    created = await TestModelDataFactory.create_entry(name="InitialName",
                                                      value=5)
    updated = await TestModelDAO.update(id=created.id, name="UpdatedName",
                                        value=10)
    assert updated.name == "UpdatedName"
    assert updated.value == 10

    # 2. Частичное обновление (обновляем только имя, значение остаётся прежним)
    partial_updated = await TestModelDAO.update(id=created.id,
                                                name="PartiallyUpdated")
    assert partial_updated.name == "PartiallyUpdated"
    assert partial_updated.value == 10

    # 3. Обновление несуществующей записи
    with pytest.raises(HTTPException) as exc_info:
        await TestModelDAO.update(id=99999, returning=False,
                                  name="DoesNotExist")
    assert exc_info.value.status_code == 404

    # 4. Нарушение уникального ограничения.
    # Для проверки используем модель с ограничениями (TestModelConstrained).
    constrained_created = await TestModelConstrainedDAO.create(returning=True,
                                                               name="UniqueName",
                                                               value=5)
    another_constrained = await TestModelConstrainedDAO.create(returning=True,
                                                               name="AnotherUnique",
                                                               value=15)
    with pytest.raises(HTTPException) as exc_info:
        await TestModelConstrainedDAO.update(id=constrained_created.id,
                                             name="AnotherUnique")
    # Если настройка уникальности не прописана, может вернуться 500, иначе ожидаем 409.
    assert exc_info.value.status_code in (409, 500)
    if exc_info.value.status_code == 500:
        assert "произошла ошибка при обработке запроса" in exc_info.value.detail.lower()

    # 5. Некорректный внешний ключ.
    with pytest.raises(HTTPException) as exc_info:
        await TestModelDAO.update(id=created.id, related_id=99999)
    assert exc_info.value.status_code == 404
    assert "не существует" in exc_info.value.detail.lower()

    # 6. Проверка ограничения длины для поля "name".
    too_long_name = "A" * 100
    with pytest.raises(HTTPException) as exc_info:
        await TestModelConstrainedDAO.update(id=constrained_created.id,
                                             name=too_long_name)
    assert exc_info.value.status_code == 500
    assert "произошла ошибка при обработке запроса" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_create_many(create_database):
    """
    Проверяет массовое создание записей через метод create_many.
    Сценарии:
      1. Массовое создание без возврата объектов.
      2. Массовое создание с возвратом созданных объектов.
      3. Обработка пустого списка.
      4. Ошибки: нарушение уникальности, отсутствие обязательного поля, некорректный FK.
      5. Сохранение порядка записей.
    """
    # 1. Массовое создание без возврата объектов.
    # При returning=False метод должен вернуть None.
    # Данные для создания
    valid_entries = [
        {"name": "MassEntry1", "value": 10},
        {"name": "MassEntry2", "value": 20},
    ]

    # Вызываем метод без возврата объектов
    result = await TestModelDAO.create_many(values_list=valid_entries,
                                            returning=False)

    # Проверяем, что метод вернул None
    assert result is None, "Ожидалось, что метод create_many вернет None при returning=False."

    # Проверяем, что записи добавлены в базу данных
    async with AsyncSession(engine) as session:
        res = await session.execute(
            select(TestModel).filter(
                TestModel.name.in_(["MassEntry1", "MassEntry2"]))
        )
        models = res.scalars().all()
        assert len(models) == len(valid_entries)

    # 2. Массовое создание с возвратом объектов.
    valid_entries_ret = [
        {"name": "MassEntry3", "value": 30},
        {"name": "MassEntry4", "value": 40},
    ]
    created_entries = await TestModelDAO.create_many(
        values_list=valid_entries_ret, returning=True)
    assert isinstance(created_entries, list)
    assert len(created_entries) == len(valid_entries_ret)
    names = [entry.name for entry in created_entries]
    assert "MassEntry3" in names and "MassEntry4" in names

    # 3. Обработка пустого списка.
    # При returning=True ожидается пустой список.
    assert await TestModelDAO.create_many(values_list=[], returning=True) == []
    # При returning=False метод должен вернуть None.
    assert await TestModelDAO.create_many(values_list=[],
                                          returning=False) is None

    # 4. Обработка ошибок.
    # 4.1. Нарушение уникального ограничения.
    await TestModelConstrainedDAO.create(returning=True, name="UniqueMass",
                                         value=100)
    duplicate_entries = [
        {"name": "UniqueMass", "value": 101},
        {"name": "UniqueMass2", "value": 102},
    ]
    with pytest.raises(HTTPException) as exc_info:
        await TestModelConstrainedDAO.create_many(
            values_list=duplicate_entries)
    assert exc_info.value.status_code in (409, 500)

    # 4.2. Отсутствие обязательного поля.
    missing_field_entries = [
        {"name": "MissingValue1", "value": 200},
        {"name": "MissingValue2"},  # отсутствует поле "value"
    ]
    with pytest.raises(HTTPException) as exc_info:
        await TestModelDAO.create_many(values_list=missing_field_entries)
    assert exc_info.value.status_code == 500
    assert "произошла ошибка при обработке запроса" in exc_info.value.detail.lower()

    # 4.3. Некорректный внешний ключ.
    invalid_fk_entries = [
        {"name": "ValidFKEntry", "value": 300},
        {"name": "InvalidFKEntry", "value": 301, "related_id": 999999},
    ]
    with pytest.raises(HTTPException) as exc_info:
        await TestModelDAO.create_many(values_list=invalid_fk_entries)
    assert exc_info.value.status_code == 404
    assert "не существует" in exc_info.value.detail.lower()

    # 5. Сохранение порядка записей.
    values_list = [
        {"name": "OrderTest1", "value": 100},
        {"name": "OrderTest2", "value": 200},
        {"name": "OrderTest3", "value": 300},
    ]
    created_entries = await TestModelDAO.create_many(values_list=values_list,
                                                     returning=True)
    expected_order = [entry["name"] for entry in values_list]
    actual_order = [entry.name for entry in created_entries]
    assert actual_order == expected_order, (
        f"Ожидался порядок {expected_order}, получен {actual_order}"
    )
