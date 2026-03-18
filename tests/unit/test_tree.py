from src.techcards.techcard_tree import TechcardTree
from src.techcards.dao import TechcardProductDAO
from tests.utils import (
    TechcardDataFactory,
    ProductDataFactory,
    TechcardProductDataFactory, WorkshopDataFactory
)
import pytest
from anytree import PreOrderIter
import uuid


@pytest.mark.asyncio
async def test_build_tree_empty_list():
    """
    Тест для случая, когда список продуктов пуст.
    Ожидается, что функция build_tree вернет None.
    """
    tree = TechcardTree.build_tree(requested_techcard_product=None, techcard_products=[])
    assert tree is None, "Ожидался None при передаче пустого списка продуктов"


@pytest.mark.asyncio
async def test_build_tree_normal(admin):
    """
    Тест построения нормального дерева:
    - Создаётся техкарта с основной структурой через фабрику build_first_techcard.
    - Получаются все продукты техкарты через DAO.
    - Находится главный продукт (тот, у которого parent_id == None) и дерево строится с ним.
    Проверяется, что дерево построено корректно и что у главного продукта есть дочерние узлы.
    """
    await WorkshopDataFactory.create_workshops()
    techcard = await TechcardDataFactory.build_first_techcard()
    res = await TechcardProductDAO.paginate(techcard_id=techcard.id)
    techcard_products = res.values

    # Находим главный продукт (корневой узел) по условию parent_id == None
    main_product = next((tp for tp in techcard_products if tp.parent_id is None), None)
    assert main_product is not None, "Главный продукт не найден в списке продуктов техкарты"

    tree = TechcardTree.build_tree(requested_techcard_product=main_product,
                                   techcard_products=techcard_products)
    print("Обход дерева (normal):")
    for node in PreOrderIter(tree):
        tp = node.techcard_product
        # Если узел виртуальный, tp может быть None
        print(f"ID: {tp.id if tp else 'Virtual'}, Parent ID: {tp.parent_id if tp else 'Virtual'}")

    assert tree is not None, "Построение дерева вернуло None для корректного дерева"
    # Проверяем, что у найденного корневого узла есть хотя бы один прямой потомок
    children = [tp for tp in techcard_products if tp.parent_id == main_product.id]
    assert len(children) > 0, "У главного продукта отсутствуют дочерние узлы"


@pytest.mark.asyncio
async def test_build_tree_wrong_type():
    """
    Тест для случая, когда передаются объекты неправильного типа.
    Ожидается, что при попытке доступа к несуществующим атрибутам произойдет AttributeError.
    """
    with pytest.raises(AttributeError):
        TechcardTree.build_tree(requested_techcard_product="неверный тип", techcard_products=["неверный тип"])


@pytest.mark.asyncio
async def test_tree_structure_branching(admin):
    """
    Тест дерева с ветвлением:
    Создаётся техкарта, в которой:
      - один корневой продукт имеет два прямых потомка,
      - у одного из потомков есть дополнительный ребенок.
    После построения дерева производится обход (PreOrderIter) и выводится структура.
    """
    techcard = await TechcardDataFactory.create_techcard(name="Branching Techcard " + str(uuid.uuid4()))
    await WorkshopDataFactory.create_workshops()
    # Корневой продукт
    product_root = await ProductDataFactory.create_product(
        name="Root Product", measure="psc", workshop_id=19, code="B-001-" + str(uuid.uuid4())
    )
    tp_root = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard.id, parent_id=None, count=1.0, product_id=product_root.id
    )

    # Два потомка корневого продукта
    product_child1 = await ProductDataFactory.create_product(
        name="Child 1", measure="psc", workshop_id=19, code="B-002-" + str(uuid.uuid4())
    )
    tp_child1 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard.id, parent_id=tp_root.id, count=2.0, product_id=product_child1.id
    )
    product_child2 = await ProductDataFactory.create_product(
        name="Child 2", measure="psc", workshop_id=19, code="B-003-" + str(uuid.uuid4())
    )
    tp_child2 = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard.id, parent_id=tp_root.id, count=3.0, product_id=product_child2.id
    )

    # Добавляем потомка к первому дочернему узлу
    product_grandchild = await ProductDataFactory.create_product(
        name="Grandchild", measure="psc", workshop_id=19, code="B-004-" + str(uuid.uuid4())
    )
    tp_grandchild = await TechcardProductDataFactory.create_techcard_product(
        techcard_id=techcard.id, parent_id=tp_child1.id, count=4.0, product_id=product_grandchild.id
    )

    res = await TechcardProductDAO.paginate(techcard_id=techcard.id)
    techcard_products = res.values

    # Строим дерево, используя tp_root как запрошенный корень
    tree = TechcardTree.build_tree(requested_techcard_product=tp_root,
                                   techcard_products=techcard_products)
    print("Обход дерева с ветвлением:")
    for node in PreOrderIter(tree):
        tp = node.techcard_product
        # Если узел виртуальный, выводим соответствующее сообщение
        depth = getattr(node, "depth", "N/A")
        print(f"ID: {tp.id if tp else 'Virtual'}, Parent ID: {tp.parent_id if tp else 'Virtual'}, Depth: {depth}")

    nodes = list(PreOrderIter(tree))
    # Ожидаем, что дерево будет содержать 4 узла (tp_root, tp_child1, tp_child2, tp_grandchild)
    assert len(nodes) == 4, "Ожидается 4 узла в дереве с ветвлением"
    assert nodes[0].techcard_product.id == tp_root.id, "Первый узел должен быть корнем"
