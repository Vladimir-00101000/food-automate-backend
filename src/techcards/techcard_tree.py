from typing import List, Optional

from anytree import NodeMixin

from src.dao.models import TechcardProduct


class TechcardProductNode(NodeMixin):
    """Класс, представляющий узел в дереве продуктов техкарты.

    Хранит оригинальный объект TechcardProduct.
    """

    def __init__(
            self,
            techcard_product: TechcardProduct,
            parent: Optional['TechcardProductNode'] = None
    ) -> None:
        super().__init__()
        self.techcard_product = techcard_product
        self.parent = parent

    def find_by_product_id(
            self,
            search_id: int
    ) -> Optional['TechcardProductNode']:
        """DFS‑поиск первого узла с заданным id."""
        if self.techcard_product.product_id == search_id:
            return self
        for child in self.children:
            node = child.find_by_product_id(search_id)
            if node:
                return node
        return None


class TechcardTree:

    @staticmethod
    def build_tree(
            requested_techcard_product: Optional[TechcardProduct],
            techcard_products: List[TechcardProduct]
    ) -> TechcardProductNode:
        """Строит дерево

        Args:
            requested_techcard_product: продукт от которого возвращать дерево
            techcard_products: Продукты технологической карты

        Returns:
            Переданный продукт техкарты
        """
        nodes_dict = {}

        for tp in techcard_products:
            node = TechcardProductNode(techcard_product=tp)
            nodes_dict[tp.id] = node

        requested_node = None
        for tp in techcard_products:
            node = nodes_dict[tp.id]
            if ((requested_techcard_product is None and
                 tp.parent_id is None) or
                    (requested_techcard_product is not None and
                     requested_techcard_product.id == tp.id)):
                requested_node = node
            elif tp.parent_id or requested_techcard_product is None:
                node.parent = nodes_dict[tp.parent_id]

        return requested_node
