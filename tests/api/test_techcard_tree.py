import json
from src.config import Config as cfg
from tests.utils import (
    TechcardDataFactory,
    TechcardProductDataFactory,
    ProductDataFactory,
    WorkshopDataFactory
)
from datetime import datetime
from src.techcards.dao import TechcardDAO, TechcardProductDAO
import pytest

async def test_get_techcard_tree(client, headers):
    """
    Тест для ручки GET /api/techcards/{techcard_id}/tree
    с использованием функции build_first_techcard.
    Проверяет корректность структуры дерева для техкарты "Карамельная вата готовая"
    и правильность установки поля mutable (при статусе WORK mutable=True).
    """
    await WorkshopDataFactory.create_workshops()

    # Строим техкарту со статусом WORK (mutable должно быть True)
    techcard = await TechcardDataFactory.build_first_techcard(
        status=cfg.TechcardStatuses.WORK.value
    )

    response = client.get(
        f"/api/techcards/{techcard.id}/tree",
        headers=headers
    )

    assert response.status_code == 200, "Ошибка запроса дерева техкарты"

    tree = response.json()
    # print(json.dumps(tree, indent=1, ensure_ascii=False))

    # Проверяем корневой узел
    root_product = tree["product"]
    assert root_product["name"] == "Карамельная вата готовая", "Неверное имя корневого продукта"
    assert root_product["code"] == "МН-10000001", "Неверный код корневого продукта"
    assert tree["count"] == 1, "Неверное значение count для корневого продукта"
    assert tree["children_count"] == 1, "Неверное количество прямых потомков у корневого продукта"
    # Проверяем значение mutable для корневого продукта
    assert tree["mutable"] is True, "Неверное значение mutable для корневого продукта"

    # Проверяем первого потомка
    assert isinstance(tree["children"], list) and len(tree["children"]) == 1, "Неверный формат или количество потомков"
    first_child = tree["children"][0]
    child_product = first_child["product"]
    assert child_product["name"] == "Карамельная вата", "Неверное имя первого потомка"
    assert child_product["code"] == "МН-10000002", "Неверный код первого потомка"
    # Проверяем значение mutable для первого потомка
    assert first_child["mutable"] is True, "Неверное значение mutable для первого потомка"


async def test_get_techcard_product_tree(client, headers):
    """
    Тест для ручки GET /api/techcards/{techcard_id}/products/{product_id}/tree
    с использованием функции build_first_techcard.
    Проверяет корректность поддерева, начиная с продукта "Карамельная вата",
    и правильность установки поля mutable (при статусе WORK mutable=True).
    """
    await WorkshopDataFactory.create_workshops()

    techcard = await TechcardDataFactory.build_first_techcard(
        status=cfg.TechcardStatuses.WORK.value
    )
    response = client.get(f"/api/techcards/{techcard.id}/tree", headers=headers)
    assert response.status_code == 200, "Ошибка запроса дерева техкарты"
    tree = response.json()

    # Выбираем поддерево для продукта "Карамельная вата"
    target_node = tree["children"][0]
    subtree_response = client.get(f"/api/techcards/products/{target_node['id']}/tree", headers=headers)
    assert subtree_response.status_code == 200, "Ошибка запроса поддерева продукта"
    subtree = subtree_response.json()

    product_data = subtree["product"]
    assert product_data["name"] == "Карамельная вата", "Неверное имя продукта в поддереве"
    assert subtree["children_count"] == 2, "Неверное количество потомков для продукта 'Карамельная вата'"
    # Проверяем значение mutable для поддерева
    assert subtree["mutable"] is True, "Неверное значение mutable для поддерева продукта"


async def test_get_techcard_tree_done_status(client, headers):
    """
    Дополнительный тест для ручки GET /api/techcards/{techcard_id}/tree.
    Строим техкарту со статусом DONE и проверяем, что для всех узлов дерева поле mutable=False.
    """
    await WorkshopDataFactory.create_workshops()

    # Строим техкарту со статусом DONE (все узлы должны получить mutable=False)
    techcard = await TechcardDataFactory.build_first_techcard(
        status=cfg.TechcardStatuses.DONE
    )
    response = client.get(f"/api/techcards/{techcard.id}/tree", headers=headers)
    assert response.status_code == 200, "Ошибка запроса дерева техкарты"
    tree = response.json()
    # print(json.dumps(tree, indent=1, ensure_ascii=False))

    # Проверяем, что для корневого узла mutable = False
    assert tree["mutable"] is False, "Для техкарты со статусом DONE mutable должен быть False"

    # Рекурсивно проверяем все узлы дерева
    def check_mutable(node):
        assert node["mutable"] is False, "Для техкарты со статусом DONE mutable должен быть False"
        for child in node["children"]:
            check_mutable(child)

    check_mutable(tree)

async def test_two_techcards_update_status_and_mutable(client, headers):
    """
    1. Создаёт techcard2 (WORK) с деревом:
         6 (Продукт 6) → 7 (Продукт 7)
         7 (Продукт 7) → 8 (Продукт 8) и 4 (Продукт 4)
         4 (Продукт 4) → 9 (Продукт 9) и 5 (Продукт 5)
    2. Создаёт techcard1 (WORK) с деревом:
         1 (Продукт 1) → 2 (Продукт 2)
         2 (Продукт 2) → 3 (Продукт 3) и 4 (Продукт 4)
         4 (Продукт 4) → 9 (Продукт 9) и 5 (Продукт 5)
    3. Обновляет techcard2, устанавливая статус DONE.
    4. Проверяет, что дерево techcard2 имеет во всех узлах mutable = False.
    5. Проверяет, что дерево techcard1 имеет mutable = False для узлов, соответствующих общим продуктам (4, 9, 5), и mutable = True для остальных.
    6. Дополнительно проверяет, что повторное создание того же продукта 4 под тем же родителем приводит к ошибке 409.
    """
    # Создаём базовые данные
    await WorkshopDataFactory.create_workshops()

    # --- Общие продукты для обоих техкарт ---
    product4 = await ProductDataFactory.create_product(
        name="Продукт 4",
        measure="psc",
        workshop_id=19,
        code="МН-0001"
    )
    product9 = await ProductDataFactory.create_product(
        name="Продукт 9",
        measure="psc",
        workshop_id=19,
        code="МН-0002"
    )
    product5 = await ProductDataFactory.create_product(
        name="Продукт 5",
        measure="psc",
        workshop_id=19,
        code="МН-0003"
    )

    # --- Уникальные продукты для techcard2 ---
    product6 = await ProductDataFactory.create_product(
        name="Продукт 6",
        measure="psc",
        workshop_id=19,
        code="МН-0004"
    )
    product7 = await ProductDataFactory.create_product(
        name="Продукт 7",
        measure="psc",
        workshop_id=19,
        code="МН-0005"
    )
    product8 = await ProductDataFactory.create_product(
        name="Продукт 8",
        measure="psc",
        workshop_id=19,
        code="МН-0006"
    )

    # --- Уникальные продукты для techcard1 ---
    product1 = await ProductDataFactory.create_product(
        name="Продукт 1",
        measure="psc",
        workshop_id=19,
        code="МН-0007"
    )
    product2 = await ProductDataFactory.create_product(
        name="Продукт 2",
        measure="psc",
        workshop_id=19,
        code="МН-0008"
    )
    product3 = await ProductDataFactory.create_product(
        name="Продукт 3",
        measure="psc",
        workshop_id=19,
        code="МН-0009"
    )

    # --- Создаём techcard2 со статусом WORK ---
    techcard2 = await TechcardDataFactory.create_techcard(
        name="Techcard 2",
        status=cfg.TechcardStatuses.WORK.value
    )
    # Дерево techcard2:
    # 6 -> 7
    node6 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard2.id,
        parent_id=None,
        count=1,
        product_id=product6.id
    )
    node7 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard2.id,
        parent_id=node6.id,
        count=1,
        product_id=product7.id
    )
    # 7 -> 8 и 4
    node8 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard2.id,
        parent_id=node7.id,
        count=1,
        product_id=product8.id
    )
    node4_for_tc2 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard2.id,
        parent_id=node7.id,
        count=1,
        product_id=product4.id
    )
    # 4 -> 9 и 5
    node9_for_tc2 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard2.id,
        parent_id=node4_for_tc2.id,
        count=1,
        product_id=product9.id
    )
    node5_for_tc2 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard2.id,
        parent_id=node4_for_tc2.id,
        count=1,
        product_id=product5.id
    )

    # --- Создаём techcard1 со статусом WORK ---
    techcard1 = await TechcardDataFactory.create_techcard(
        name="Techcard 1",
        status=cfg.TechcardStatuses.WORK.value
    )
    # Дерево techcard1:
    # 1 -> 2
    node1 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard1.id,
        parent_id=None,
        count=1,
        product_id=product1.id
    )
    node2 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard1.id,
        parent_id=node1.id,
        count=1,
        product_id=product2.id
    )
    # 2 -> 3
    node3 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard1.id,
        parent_id=node2.id,
        count=1,
        product_id=product3.id
    )
    # 2 -> 4 -> (9, 5)  (копируем одну ветку вместо ручного добавления 9, 5)
    from datetime import datetime
    node4_for_tc1 = await TechcardProductDAO.add_techcard_product(
        techcard_id=techcard1.id,
        techcard_values={"modified_date": datetime.now()},
        techcard_product_values={
            "parent_id": node2.id,
            "product_id": product4.id,
            "count": 1,
        }
    )

    # --------------- ДОБАВЛЯЕМ ПРОВЕРКУ ОШИБКИ 409 ---------------
    # Повторно пытаемся создать тот же product4 под тем же родителем (node2)
    import pytest
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await TechcardProductDataFactory.create_techcard_product(
            techcard_id=techcard1.id,
            parent_id=node2.id,
            count=99,  # любое значение
            product_id=product4.id
        )
    # Убеждаемся, что это действительно 409
    assert exc_info.value.status_code == 409, "Ожидалась ошибка 409 при повторном добавлении"
    assert "уже существует" in exc_info.value.detail, "Сообщение об ошибке отличается"

    # --- Обновляем статус techcard2 на DONE ---
    await TechcardDAO.update(
        id=techcard2.id,
        status=cfg.TechcardStatuses.DONE.value
    )

    # --- Получаем дерево для techcard2 и проверяем, что все узлы имеют mutable = False ---
    response_tc2 = client.get(f"/api/techcards/{techcard2.id}/tree", headers=headers)
    tree_tc2 = response_tc2.json()

    def check_all_nodes_mutable_false(node):
        assert node["mutable"] is False, (
            f"Узел с product id {node['product']['id']} "
            f"имеет mutable = {node['mutable']}"
        )
        for child in node["children"]:
            check_all_nodes_mutable_false(child)

    check_all_nodes_mutable_false(tree_tc2)

    # --- Получаем дерево для techcard1 и проверяем mutable:
    # Узлы с продуктами 4, 9 и 5 должны иметь mutable = False, остальные – True.
    response_tc1 = client.get(f"/api/techcards/{techcard1.id}/tree", headers=headers)
    tree_tc1 = response_tc1.json()

    def check_techcard1_mutable(node):
        common_ids = {product4.id, product9.id, product5.id}
        if node["product"]["id"] in common_ids:
            assert node["mutable"] is False, (
                f"Узел с product id {node['product']['id']} "
                "должен иметь mutable = False"
            )
        else:
            assert node["mutable"] is True, (
                f"Узел с product id {node['product']['id']} "
                "должен иметь mutable = True"
            )
        for child in node["children"]:
            check_techcard1_mutable(child)

    check_techcard1_mutable(tree_tc1)
