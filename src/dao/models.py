from datetime import datetime, time, timedelta
from typing import List, Optional

from sqlalchemy import (
    ForeignKey,
    Index,
    UniqueConstraint,
    func,
    text
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.config import Config as cfg
from src.dao.database import Base, created_at, int_pk, modified_at


class Workshop(Base):
    _tablename: str = "Цех"

    id: Mapped[int_pk]
    name: Mapped[str] = mapped_column()
    parent_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE'), nullable=True
    )
    workshop_type: Mapped[str]
    is_splitting: Mapped[bool] = mapped_column(server_default="False")
    start_time: Mapped[time] = mapped_column(server_default=text("'07:15:00'"))
    is_queue: Mapped[bool] = mapped_column(server_default="False")
    workshopmappings = relationship(
        "WorkshopMapping", back_populates="workshop"
    )
    received_invoices = relationship(
        "Invoice",
        back_populates="workshop_recipient",
        foreign_keys="[Invoice.workshop_recipient_id]"
    )
    products = relationship(
        "Product", back_populates="workshop",
        foreign_keys="[Product.workshop_id]"
    )
    storage_products = relationship(
        "Product", back_populates="workshop_storage",
        foreign_keys="[Product.workshop_storage_id]"
    )
    importance_products = relationship(
        "Product", back_populates="importance_line",
        foreign_keys="[Product.importance_line_id]"
    )
    supplies = relationship("Supply", back_populates="workshop")
    sender_batches = relationship(
        "Batch", foreign_keys="[Batch.workshop_sender_id]",
        back_populates="workshop_sender"
    )
    recipient_batches = relationship(
        "Batch", foreign_keys="[Batch.workshop_recipient_id]",
        back_populates="workshop_recipient"
    )
    tasks = relationship(
        "Task", foreign_keys="[Task.workshop_recipient_id]",
        back_populates="workshop_recipient"
    )
    cooking_tasks = relationship(
        "Task", foreign_keys="[Task.workshop_cooking_id]",
        back_populates="workshop_cooking"
    )
    labour_hours = relationship(
        "LabourHour", foreign_keys="[LabourHour.workshop_id]",
        back_populates="workshop"
    )
    parent_workshop = relationship(
        "Workshop", back_populates="child_workshops",
        remote_side='Workshop.id', foreign_keys=[parent_id]
    )
    child_workshops = relationship(
        "Workshop", back_populates="parent_workshop",
        foreign_keys=[parent_id]
    )
    inventory_status = relationship(
        "InventoryStatus", back_populates="workshop"
    )
    inventory_history = relationship(
        "InventoryHistory", back_populates="workshop"
    )

    __table_args__ = (
        UniqueConstraint(
            'name', name=cfg.ErrorMessages.WORKSHOPERROR.name
        ),
    )


class WorkshopMapping(Base):
    _tablename: str = "Связь цеха и пользователя"

    id: Mapped[int_pk]
    user_id: Mapped[int] = mapped_column(ForeignKey(
        'users.id', ondelete='CASCADE')
    )
    workshop_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE')
    )

    workshop = relationship(
        "Workshop", back_populates="workshopmappings"
    )
    user = relationship("User", back_populates="workshopmappings")


class User(Base):
    _tablename: str = "Пользователь"

    id: Mapped[int_pk]
    role: Mapped[str]
    fio: Mapped[str] = mapped_column()
    email: Mapped[str]
    phone: Mapped[str]
    password: Mapped[str] = mapped_column(nullable=False)
    auth_info: Mapped[int] = mapped_column(nullable=True)

    workshopmappings = relationship(
        "WorkshopMapping", back_populates="user"
    )
    creator_orders = relationship(
        "Order", foreign_keys="[Order.creator_id]",
        back_populates="creator"
    )
    modifier_orders = relationship(
        "Order", foreign_keys="[Order.modifier_id]",
        back_populates="modifier"
    )
    creator_plans = relationship(
        "Plan", foreign_keys="[Plan.creator_id]",
        back_populates="creator"
    )
    launcher_plans = relationship(
        "Plan", foreign_keys="[Plan.launcher_id]",
        back_populates="launcher"
    )
    sender_batches = relationship(
        "Batch", foreign_keys="[Batch.sender_id]",
        back_populates="sender"
    )
    recipient_batches = relationship(
        "Batch", foreign_keys="[Batch.recipient_id]",
        back_populates="recipient"
    )
    journal_supplys = relationship(
        "JournalSupply", back_populates="workshop_manager"
    )
    incoming_controls = relationship(
        "IncomingControl", back_populates="user"
    )
    invoices = relationship(
        "Invoice", back_populates="workshop_manager",
    )
    __table_args__ = (
        UniqueConstraint(
            'email', name=cfg.ErrorMessages.USERERROR.name
        ),
        Index(
            cfg.ErrorMessages.USERFIOERROR.name,
            func.lower(fio),
            unique=True
        ),
    )

    @hybrid_property
    def workshops(self) -> List:
        self._workshops = [mapping.workshop
                           for mapping in self.workshopmappings]
        return self._workshops

    @workshops.setter
    def workshops(self, workshop_list): # noqa
        self._workshops = []

        for workshop in workshop_list:
            # obj = Workshop(user_id=self.id, workshop_id=workshop.id)
            self._workshops.append(workshop)

    @workshops.setter
    def workshops(self, workshopmappings: list[WorkshopMapping]) -> None:
        self.workshopmappings = workshopmappings


class Techcard(Base):
    _tablename: str = "Технологическая карта"

    id: Mapped[int_pk]
    name: Mapped[str] = mapped_column()
    status: Mapped[str]
    created_date: Mapped[datetime]
    modified_date: Mapped[datetime]
    user_creator_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    user_modifier_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    additional_count: Mapped[int] = mapped_column(default=0, nullable=True)
    customer: Mapped[str] = mapped_column(nullable=True)
    code: Mapped[str] = mapped_column(nullable=True)
    normal_weight: Mapped[float] = mapped_column(nullable=True)

    techcard_products = relationship(
        "TechcardProduct", back_populates="techcard"
    )
    orders = relationship("Order", back_populates="techcard")

    __table_args__ = (
        Index(
            cfg.ErrorMessages.TECHCARDERROR.name,
            func.lower(name),
            unique=True
        ),
    )


class TechcardProduct(Base):
    _tablename: str = "Продукт технологической карты"

    id: Mapped[int_pk]
    parent_id: Mapped[int] = mapped_column(
        ForeignKey('techcardproducts.id', ondelete='CASCADE'),
        nullable=True
    )
    techcard_id: Mapped[int] = mapped_column(
        ForeignKey('techcards.id', ondelete='CASCADE')
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey('products.id', ondelete='CASCADE')
    )
    count: Mapped[float]

    parent_techcard_product = relationship(
        "TechcardProduct", back_populates="child_techcard_products",
        remote_side='TechcardProduct.id', foreign_keys=[parent_id]
    )
    techcard = relationship(
        "Techcard", back_populates="techcard_products"
    )
    product = relationship(
        "Product", back_populates="techcard_products"
    )
    child_techcard_products = relationship(
        "TechcardProduct", back_populates="parent_techcard_product",
        foreign_keys=[parent_id]
    )

    __table_args__ = (
        Index(
            cfg.ErrorMessages.TECHCARDPRODUCTERROR.name,
            'techcard_id',
            unique=True,
            postgresql_where=parent_id.is_(None)
        ),
    )


class Product(Base):
    _tablename: str = "Продукт"

    id: Mapped[int_pk]
    name: Mapped[str] = mapped_column()
    code: Mapped[str]
    measure: Mapped[str]
    workshop_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE')
    )
    price: Mapped[float] = mapped_column(nullable=True)
    is_billet: Mapped[bool] = mapped_column(server_default=text("FALSE"))
    workshop_storage_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE'),
        nullable=True
    )
    importance: Mapped[int] = mapped_column(server_default="0")
    importance_line_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE'),
        nullable=True
    )
    kg: Mapped[float] = mapped_column(nullable=True)
    psc: Mapped[float] = mapped_column(nullable=True)
    ctn: Mapped[float] = mapped_column(nullable=True)
    pcg: Mapped[float] = mapped_column(nullable=True)
    l: Mapped[float] = mapped_column(nullable=True)
    m: Mapped[float] = mapped_column(nullable=True)

    techcard_products = relationship(
        "TechcardProduct", back_populates="product"
    )
    workshop = relationship(
        "Workshop", foreign_keys=[workshop_id],
        back_populates="products"
    )
    workshop_storage = relationship(
        "Workshop", foreign_keys=[workshop_storage_id],
        back_populates="storage_products"
    )
    importance_line = relationship(
        "Workshop", foreign_keys=[importance_line_id],
        back_populates="importance_products"
    )
    tasks = relationship("Task", back_populates="product")
    supplies = relationship("Supply", back_populates="product")
    supplieshistory = relationship("SupplyHistory",
                                   back_populates="product")
    batches = relationship("Batch", back_populates="product")
    orders = relationship("Order", back_populates="product")
    incoming_controls = relationship(
        "IncomingControl", back_populates="product"
    )
    labour_hours = relationship("LabourHour", back_populates="product")
    inventory_history = relationship(
        "InventoryHistory",
        back_populates="product"
    )

    __table_args__ = (
        UniqueConstraint(
            'code', name=cfg.ErrorMessages.PRODUCTERROR.name
        ),
        Index(
            cfg.ErrorMessages.PRODUCTNAMEERROR.name,
            func.lower(name),
            unique=True
        )
    )


class LabourHour(Base):
    _tablenam: str = "Время выполнения"

    id: Mapped[int_pk]
    product_id: Mapped[int] = mapped_column(
        ForeignKey('products.id', ondelete='CASCADE')
    )
    workshop_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE')
    )
    labour: Mapped[float]

    product = relationship("Product", back_populates="labour_hours")
    workshop = relationship(
        "Workshop", foreign_keys=[workshop_id],
        back_populates="labour_hours"
    )


class Order(Base):
    _tablename: str = "Заказ"

    id: Mapped[int_pk]
    plan_id: Mapped[int] = mapped_column(
        ForeignKey('plans.id', ondelete='CASCADE')
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey('products.id', ondelete='CASCADE'), nullable=True
    )
    techcard_id: Mapped[int] = mapped_column(
        ForeignKey('techcards.id', ondelete='CASCADE'), nullable=True
    )
    count: Mapped[float]
    customer: Mapped[str]
    status: Mapped[str] = mapped_column(
        server_default=cfg.ProductionStatuses.ARCHIVE
    )
    created_date: Mapped[created_at]
    modified_date: Mapped[modified_at]
    shipment_date: Mapped[datetime] = mapped_column(nullable=True)
    creator_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    modifier_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='SET NULL'), nullable=True)

    plan = relationship("Plan", back_populates="orders")
    techcard = relationship("Techcard", back_populates="orders")
    product = relationship("Product", back_populates="orders")
    creator = relationship(
        "User", foreign_keys=[creator_id], back_populates="creator_orders"
    )
    modifier = relationship(
        "User", foreign_keys=[modifier_id], back_populates="modifier_orders"
    )
    distributions = relationship("Distribution", back_populates="order")


class Distribution(Base):
    _tablename: str = "Заказ на РЦ"

    id: Mapped[int_pk]
    order_id: Mapped[int] = mapped_column(
        ForeignKey('orders.id', ondelete='CASCADE')
    )
    name: Mapped[str]
    count: Mapped[int]
    shipment_date: Mapped[datetime]
    created_date: Mapped[created_at]

    order = relationship("Order", back_populates="distributions")


class Plan(Base):
    _tablename: str = "План производства"

    id: Mapped[int_pk]
    code: Mapped[str] = mapped_column(server_default=cfg.plan_code_tag)
    status: Mapped[str] = mapped_column(
        server_default=cfg.ProductionStatuses.ARCHIVE
    )
    created_date: Mapped[created_at]
    execution_date: Mapped[datetime]
    launch_date: Mapped[datetime] = mapped_column(nullable=True)
    end_time: Mapped[datetime] = mapped_column(nullable=True)
    creator_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    launcher_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='SET NULL'), nullable=True
    )
    minio_report_id: Mapped[str] = mapped_column(nullable=True)

    orders = relationship("Order", back_populates="plan")
    tasks = relationship("Task", back_populates="plan")
    creator = relationship(
        "User", foreign_keys=[creator_id], back_populates="creator_plans"
    )
    launcher = relationship(
        "User", foreign_keys=[launcher_id], back_populates="launcher_plans"
    )

    __table_args__ = (
        UniqueConstraint(
            'code', name=cfg.ErrorMessages.PLANERROR.name
        ),
    )


class Task(Base):
    _tablename: str = "Задача"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey('products.id', ondelete='CASCADE')
    )
    workshop_recipient_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE'), nullable=True
    )
    plan_id: Mapped[int] = mapped_column(
        ForeignKey('plans.id', ondelete='CASCADE'), nullable=True
    )
    distribution: Mapped[str] = mapped_column(nullable=True)
    shipment_date: Mapped[datetime] = mapped_column(nullable=True)
    count_planned: Mapped[float] = mapped_column(server_default='0')
    count_total: Mapped[float]
    count_shipped: Mapped[float]
    count_accepted: Mapped[float]
    status: Mapped[str] = mapped_column()
    workshop_cooking_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE')
    )
    start_datetime: Mapped[datetime] = mapped_column(nullable=True)
    fact_start_datetime: Mapped[datetime] = mapped_column(nullable=True)
    fact_runtime: Mapped[timedelta] = mapped_column(server_default='0:00:00')
    end_datetime: Mapped[datetime] = mapped_column(nullable=True)
    importance: Mapped[int] = mapped_column(nullable=True)
    is_started: Mapped[bool] = mapped_column(server_default="False")
    comment: Mapped[str] = mapped_column(server_default="")
    batches = relationship("Batch", back_populates="task")
    product = relationship("Product", back_populates="tasks")
    plan = relationship("Plan", back_populates="tasks")
    workshop_recipient = relationship(
        "Workshop", foreign_keys=[workshop_recipient_id],
        back_populates="tasks"
    )
    workshop_cooking = relationship(
        "Workshop", foreign_keys=[workshop_cooking_id],
        back_populates="cooking_tasks"
    )

    def preparing_response(self) -> None:
        self.count_work = (self.count_total - self.count_shipped -
                           self.count_accepted)


class Supply(Base):
    _tablename: str = "Запас"

    id: Mapped[int_pk]
    product_id: Mapped[int] = mapped_column(
        ForeignKey('products.id', ondelete='CASCADE')
    )
    workshop_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE')
    )
    count_stock: Mapped[float]
    distribution: Mapped[str] = mapped_column(nullable=True)
    shipment_date: Mapped[datetime] = mapped_column(nullable=True)

    product = relationship("Product", back_populates="supplies")
    workshop = relationship("Workshop", back_populates="supplies")
    journal_supplys = relationship("JournalSupply", back_populates="supply")


class Batch(Base):
    _tablename: str = "Партия"

    id: Mapped[int_pk]
    product_id: Mapped[int] = mapped_column(
        ForeignKey('products.id', ondelete='CASCADE')
    )
    task_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False), ForeignKey('tasks.id', ondelete='CASCADE')
    )
    workshop_sender_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE')
    )
    workshop_recipient_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE'), nullable=True
    )
    sender_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE')
    )
    recipient_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE'), nullable=True
    )
    sent_date: Mapped[created_at]
    received_date: Mapped[modified_at]
    count_sent: Mapped[float]
    count_received: Mapped[float] = mapped_column(server_default="0")
    count_rejected: Mapped[float] = mapped_column(server_default="0")
    status: Mapped[str] = mapped_column(
        server_default=cfg.ProductionStatuses.WORK
    )
    comment: Mapped[str] = mapped_column(server_default="")
    distribution: Mapped[str] = mapped_column(nullable=True)

    task = relationship("Task", back_populates="batches")
    product = relationship("Product", back_populates="batches")
    workshop_sender = relationship(
        "Workshop", foreign_keys=[workshop_sender_id],
        back_populates="sender_batches"
    )
    workshop_recipient = relationship(
        "Workshop", foreign_keys=[workshop_recipient_id],
        back_populates="recipient_batches"
    )
    sender = relationship(
        "User", foreign_keys=[sender_id],
        back_populates="sender_batches"
    )
    recipient = relationship(
        "User", foreign_keys=[recipient_id],
        back_populates="recipient_batches"
    )
    units = relationship(
        "BatchUnit",
        foreign_keys="[BatchUnit.batch_id]",
        back_populates="batch"
    )


class BatchUnit(Base):
    _tablename: str = "Разделение партии"

    id: Mapped[int_pk]
    batch_id: Mapped[int] = mapped_column(
        ForeignKey('batchs.id', ondelete='CASCADE')
    )
    count: Mapped[float] = mapped_column(server_default="0")
    container_id: Mapped[int] = mapped_column()

    batch = relationship(
        "Batch",
        foreign_keys=[batch_id],
        back_populates="units"
    )


class PriceHistory(Base):
    _tablename: str = "История цен"

    id: Mapped[int_pk]
    user_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    modifier_date: Mapped[datetime]
    product_id: Mapped[int] = mapped_column(
        ForeignKey('products.id', ondelete='CASCADE')
    )
    price_value: Mapped[float]


class TaskLogger(Base):
    _tablename: str = "История задач"

    id: Mapped[int_pk]
    task_id: Mapped[UUID] = mapped_column(UUID(as_uuid=False))
    batch_id: Mapped[int] = mapped_column(nullable=True)
    user_id: Mapped[int]
    timestamp: Mapped[created_at]
    action: Mapped[str]
    comment: Mapped[str] = mapped_column(nullable=True)


class JournalSupply(Base):
    _tablename: str = "Журнал отклонений запасов"

    id: Mapped[int_pk]
    supply_id: Mapped[int] = mapped_column(
        ForeignKey('supplys.id', ondelete='CASCADE')
    )
    workshop_manager_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE')
    )
    created_date: Mapped[created_at]
    count_before: Mapped[float]
    count_after: Mapped[float]

    supply = relationship("Supply", back_populates="journal_supplys")
    workshop_manager = relationship("User", back_populates="journal_supplys")


class IncomingControl(Base):
    _tablename: str = "Входной контроль"

    id: Mapped[int_pk]
    user_creator_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE')
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey('products.id', ondelete='CASCADE')
    )
    arrival_date: Mapped[datetime]
    pallet_number: Mapped[str]
    vet_san_cert_number: Mapped[str]
    count: Mapped[float]
    temperature: Mapped[float]
    created_date: Mapped[created_at]

    user = relationship("User", back_populates="incoming_controls")
    product = relationship("Product", back_populates="incoming_controls")
    pallet_checks = relationship(
        "PalletCheck", back_populates="incoming_control",
    )

    __table_args__ = (
        UniqueConstraint(
            'product_id', 'arrival_date', 'pallet_number',
            name=cfg.ErrorMessages.INCOMINGCONTROLERROR.name
        ),
    )


class PalletCheck(Base):
    _tablename: str = "Проверка входящей партии"

    id: Mapped[int_pk]
    type_id: Mapped[int] = mapped_column(
        ForeignKey('palletchecktypes.id', ondelete='CASCADE'))
    incoming_control_id: Mapped[int] = mapped_column(
        ForeignKey('incomingcontrols.id', ondelete='CASCADE')
    )
    status: Mapped[bool]
    mismatch_info: Mapped[str] = mapped_column(nullable=True)

    check_type = relationship("PalletCheckType",
                              back_populates="pallet_checks")
    incoming_control = relationship("IncomingControl",
                                    back_populates="pallet_checks")


class PalletCheckType(Base):
    _tablename: str = "Тип проверки входящей партии"

    id: Mapped[int_pk]
    name: Mapped[str]

    pallet_checks = relationship("PalletCheck", back_populates="check_type")


class TastingList(Base):
    _tablename: str = "Дегустационный лист"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    techcard_id: Mapped[int] = mapped_column(
        ForeignKey('techcards.id', ondelete='CASCADE')
    )
    user_creator_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE')
    )
    created_date: Mapped[datetime]
    appearance: Mapped[int]
    flavour: Mapped[int]
    consinstution: Mapped[int]
    organoleptics: Mapped[int]
    mismatch_info: Mapped[str] = mapped_column(nullable=True)
    weight: Mapped[float] = mapped_column(nullable=True)

    techcard = relationship(
        "Techcard", foreign_keys=[techcard_id]
    )
    user = relationship(
        "User", foreign_keys=[user_creator_id]
    )


class SupplyHistory(Base):
    _tablename: str = "История запасов"

    id: Mapped[int_pk]
    plan_id: Mapped[int] = mapped_column(
        ForeignKey('plans.id', ondelete='CASCADE')
    )
    workshop_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE')
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey('products.id', ondelete='CASCADE')
    )
    count: Mapped[float]

    product = relationship("Product",
                           back_populates="supplieshistory")


class Constant(Base):
    _tablename: str = "Константы"

    id: Mapped[int_pk]
    name: Mapped[str] = mapped_column()
    parent_id: Mapped[int] = mapped_column(
        ForeignKey('constants.id', ondelete='CASCADE'), nullable=True
    )
    type: Mapped[str] = mapped_column(nullable=True)
    description: Mapped[str] = mapped_column(nullable=True)


class Inspection(Base):
    _tablename: str = "Инспекционная проверка"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    user_creator_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE')
    )
    workshop_manager_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE')
    )
    sector: Mapped[int] = mapped_column(nullable=False)
    created_date: Mapped[datetime] = mapped_column(nullable=False)
    user = relationship(
        "User", foreign_keys=[user_creator_id]
    )
    workshop_manager = relationship(
        "User", foreign_keys=[workshop_manager_id]
    )
    deviations = relationship(
        "Deviation",
        back_populates="inspection",
        cascade="all, delete-orphan"
    )


class Deviation(Base):
    _tablename: str = "Отклонение"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    deviation_domain_id: Mapped[UUID] = mapped_column(
        ForeignKey('deviationdomains.id', ondelete='CASCADE')
    )
    inspection_id: Mapped[UUID] = mapped_column(
        ForeignKey('inspections.id', ondelete='CASCADE')
    )
    type: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str] = mapped_column(nullable=False)
    deviation_domain = relationship(
        "DeviationDomain",
        back_populates="deviation_id",
        foreign_keys=[deviation_domain_id]
    )
    inspection = relationship(
        "Inspection",
        back_populates="deviations",
        foreign_keys=[inspection_id]
    )


class DeviationDomain(Base):
    _tablename: str = "Область отклонения"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    name: Mapped[Optional[str]]
    description: Mapped[Optional[str]] = mapped_column(nullable=True)
    deviation_id = relationship(
        "Deviation",
        back_populates="deviation_domain",
        cascade="all, delete-orphan"
    )


class Inventory(Base):
    _tablename: str = "Инвентаризация"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    date: Mapped[datetime]

    inventory_statuses = relationship(
        "InventoryStatus", back_populates="inventory"
    )
    inventory_history = relationship(
        "InventoryHistory", back_populates="inventory"
    )

    __table_args__ = (
        UniqueConstraint(
            'date', name=cfg.ErrorMessages.INVENTORYERROR.name
        ),
    )


class InventoryStatus(Base):
    _tablename: str = "Статус инвентаризации"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    inventory_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey('inventorys.id', ondelete='CASCADE')
    )
    workshop_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE')
    )
    status: Mapped[str]

    workshop = relationship(
        "Workshop", foreign_keys=[workshop_id],
        back_populates="inventory_status"
    )
    inventory = relationship(
        "Inventory", foreign_keys=[inventory_id],
        back_populates="inventory_statuses"
    )


class InventoryHistory(Base):
    _tablename: str = "История инвентаризации"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    inventory_id: Mapped[UUID] = mapped_column(
        ForeignKey('inventorys.id', ondelete='CASCADE')
    )
    workshop_id: Mapped[int] = mapped_column(
        ForeignKey('workshops.id', ondelete='CASCADE')
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey('products.id', ondelete='CASCADE')
    )
    count: Mapped[float]

    workshop = relationship(
        "Workshop", foreign_keys=[workshop_id],
        back_populates="inventory_history"
    )
    inventory = relationship(
        "Inventory", foreign_keys=[inventory_id],
        back_populates="inventory_history"
    )
    product = relationship(
        "Product", foreign_keys=[product_id],
        back_populates="inventory_history"
    )


class Customer(Base):
    _tablename: str = "Заказчик"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    name: Mapped[str]

    distributions_customer = relationship(
        "DistributionCustomer", back_populates="customer"
    )


class DistributionCustomer(Base):
    _tablename: str = "Распределение заказчика"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    customer_id: Mapped[UUID] = mapped_column(
        ForeignKey('customers.id', ondelete='CASCADE')
    )
    name: Mapped[str]

    customer = relationship(
        "Customer", back_populates="distributions_customer"
    )


class Invoice(Base):
    _tablename = "Накладная"

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    date: Mapped[datetime]
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )
    workshop_recipient_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("workshops.id", ondelete="SET NULL"),
        nullable=False
    )
    workshop_manager: Mapped[Optional[User]] = relationship(
        "User",
        back_populates="invoices",
        foreign_keys=[user_id],
        passive_deletes=True,
    )
    workshop_recipient: Mapped[Optional[Workshop]] = relationship(
        "Workshop",
        back_populates="received_invoices",
        foreign_keys=[workshop_recipient_id],
        passive_deletes=True,
    )
