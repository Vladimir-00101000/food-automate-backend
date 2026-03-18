description_for_create_techcard = """
### Описание

1. Принимает объект запроса (`TechcardRequest`) для создания новой техкарты.

2. Устанавливает дату создания и изменения (без микросекунд), статус `WORK`,
   а также сохраняет ID пользователя как создателя и модификатора.

3. Вызывает метод `TechcardDAO.create`, сохраняющий запись в БД.

4. Возвращает объект созданной техкарты (`TechcardResponse`).
"""

summary_for_create_techcard = "Создать техкарту"

description_for_update_techcard = """
### Описание

1. Принимает `techcard_id` и объект обновления (`TechcardUpdateRequest`).

2. Если статус меняется на `DONE`, то:
   - Проверяет наличие главного продукта без родителя,
   - Удостоверяется, что цех главного продукта имеет тип `DELIVERYWORKSHOP`,
   - Запускает проверку `check_feedstock_workshop`.

3. Обновляет дату изменения и ID модификатора, вызывает `TechcardDAO.update`.

4. Возвращает полную структуру техкарты (`TechcardTechcardProductResponse`).
"""

summary_for_update_techcard = "Обновить техкарту"

description_for_get_techcards = """
### Описание

1. Получает список техкарт с возможностью:
   - Пагинации (`page`, `page_size`),
   - Поиска (`query`),
   - Фильтрации по статусу (`status`),
   - Сортировки по алфавиту (`alphabet_sort`).

2. Использует `TechcardDAO.techcard_paginate`, который применяет все параметры.

3. Возвращает объект `TechcardsResponse`, включающий данные и метаинформацию.
"""

summary_for_get_techcards = "Получить список техкарт"

description_for_get_techcards_report = """
### Описание

1. Получает агрегированный отчёт по техкартам
    с помощью `TechcardDAO.get_techcards_report`.

2. В отчёте указаны:
   - Общее количество, ожидаемое и изготовленное,
   - Суммарная стоимость,
   - Процент выполнения,
   - Данные по строкам отчёта.

3. Возвращает объект `TechcardsReport`.
"""

summary_for_get_techcards_report = "Получить отчёт по техкартам"

description_for_get_techcard = """
### Описание

1. Получает техкарту по `techcard_id`.

2. Использует метод `TechcardDAO.get_full_techcard`, чтобы вернуть:
   - Основную информацию о техкарте,
   - Вложенную структуру главного и дочерних продуктов.

3. Возвращает объект `TechcardTechcardProductResponse`.
"""

summary_for_get_techcard = "Получить техкарту по ID"

description_for_delete_techcard = """
### Описание

1. Получает техкарту по `techcard_id`.

2. Удаляет её с помощью метода `TechcardDAO.delete`.

3. Возвращает удалённую техкарту (`TechcardResponse`)
    как подтверждение операции.
"""

summary_for_delete_techcard = "Удалить техкарту"

description_for_get_techcard_tree = """
### Описание

1. Вызывает `TechcardProductDAO.get_tree_dict`,
    чтобы построить дерево продуктов по `techcard_id`.

2. Каждое дерево состоит из узлов, включающих:
   - Информацию о продукте,
   - Количество,
   - Флаг изменяемости (`mutable`),
   - Стоимость,
   - Дочерние узлы.

3. Возвращает объект `TechcardProductTreeResponse`.
"""

summary_for_get_techcard_tree = "Получить дерево продуктов по техкарте"

description_for_create_techcard_product = """
### Описание

1. Принимает `techcard_id` и объект `TechcardProductRequest` с параметрами:
   - `product_id`, `count`, `parent_id` (опционально).

2. Проверяет статус техкарты (`check_techcard_status`).

3. Вызывает `TechcardProductDAO.add_techcard_product`:
   - Добавляет продукт в техкарту,
   - Обрабатывает вложенные элементы,
   - Пересчитывает коэффициенты при необходимости.

4. Возвращает объект `TechcardProductResponse` с полной структурой продукта.
"""

summary_for_create_techcard_product = "Создать продукт в техкарте"

description_for_update_techcard_product = """
### Описание

1. Принимает `techcard_id`, `product_id` и `TechcardProductUpdateRequest`.

2. Проверяет статус техкарты.

3. Вызывает `update_techcard_product`,
обновляя количество и связанные значения.

4. Возвращает обновлённый продукт
(`TechcardProductUpdateResponse`) с вложенной структурой.
"""

summary_for_update_techcard_product = "Обновить продукт техкарты"

description_for_get_techcard_product = """
### Описание

1. Проверяет наличие техкарты по `techcard_id`.

2. Получает продукт по `product_id`, затем строит полную структуру с:
   - Вложенными дочерними элементами,
   - Расчётными полями (`children_count`, `mutable` и др.).

3. Возвращает `TechcardProductsResponse`.
"""

summary_for_get_techcard_product = "Получить продукт техкарты по ID"

description_for_delete_techcard_product = """
### Описание

1. Проверяет статус техкарты по `techcard_id`.

2. Получает продукт по `product_id`.

3. Вызывает `delete_techcard_product`, который:
   - Удаляет указанный продукт,
   - Обрабатывает дочерние элементы,
   - При необходимости обновляет родительские продукты.

4. Возвращает объект `TechcardProductUpdateResponse`
    с данными удалённого продукта.
"""

summary_for_delete_techcard_product = "Удалить продукт из техкарты"

description_for_get_techcard_product_tree = """
### Описание

1. Вызывает метод `TechcardProductDAO.get_tree_dict`,
   который строит дерево продуктов, начиная от
    конкретного продукта `product_id`.

2. Дерево включает все дочерние элементы с расчётными параметрами:
   - `count`, `mutable`, стоимость и др.

3. Возвращает дерево (`TechcardProductTreeResponse`).
"""

summary_for_get_techcard_product_tree = \
    "Получить дерево для продукта техкарты"
