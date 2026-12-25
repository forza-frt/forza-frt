"""Схема БД. Все складские таблицы изолированы по club_id, в том числе составными внешними ключами."""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

QTY = Numeric(14, 3)
MONEY = Numeric(14, 2)


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {datetime: DateTime(timezone=True), dict[str, Any]: JSONB}


def _pk() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(), primary_key=True)


def _club() -> Mapped[int]:
    return mapped_column(ForeignKey("clubs.id", ondelete="RESTRICT"))


def _product_fk() -> ForeignKeyConstraint:
    """Составной ключ: операция не может сослаться на товар другого клуба."""
    return ForeignKeyConstraint(
        ["club_id", "product_id"], ["products.club_id", "products.id"], ondelete="RESTRICT"
    )


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Club(Base):
    __tablename__ = "clubs"
    id: Mapped[int] = _pk()
    name: Mapped[str] = mapped_column(String(120))
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Moscow")
    currency: Mapped[str] = mapped_column(String(8), default="₽")
    group_chat_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    group_chat_title: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class User(Base):
    """Белый список: доступ есть только у активных записей."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", ("admin", "staff")), name="role"),)
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    role: Mapped[str] = mapped_column(String(16), default="admin")
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    club: Mapped[Club] = relationship(lazy="joined")


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("club_id", "name_key"), UniqueConstraint("club_id", "id"))
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    name: Mapped[str] = mapped_column(String(80))
    name_key: Mapped[str] = mapped_column(String(80))
    sort_order: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(default=True)


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("club_id", "name_key"), UniqueConstraint("club_id", "id"))
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    name: Mapped[str] = mapped_column(String(120))
    name_key: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(default=True)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("club_id", "id"),
        UniqueConstraint("club_id", "name_key"),
        Index(
            "uq_products_club_id_barcode", "club_id", "barcode", unique=True,
            postgresql_where=text("barcode IS NOT NULL"),
        ),
        Index("ix_products_club_id_category_id", "club_id", "category_id"),
        ForeignKeyConstraint(["club_id", "category_id"], ["categories.club_id", "categories.id"]),
        CheckConstraint("purchase_price >= 0", name="purchase_price"),
        CheckConstraint("sale_price >= 0", name="sale_price"),
        CheckConstraint("min_stock >= 0", name="min_stock"),
    )
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    category_id: Mapped[int | None] = mapped_column(BigInteger)
    name: Mapped[str] = mapped_column(String(160))
    name_key: Mapped[str] = mapped_column(String(160))
    barcode: Mapped[str | None] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(16), default="шт")
    purchase_price: Mapped[Decimal | None] = mapped_column(MONEY)
    sale_price: Mapped[Decimal | None] = mapped_column(MONEY)
    min_stock: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    # Расчётный остаток: кэш суммы stock_movements, меняется только в services.stock под блокировкой.
    current_stock: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    # Последний остаток, подтверждённый физическим пересчётом.
    last_actual_qty: Mapped[Decimal | None] = mapped_column(QTY)
    last_actual_at: Mapped[datetime | None]
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    category: Mapped[Category | None] = relationship(
        lazy="joined", primaryjoin="Product.category_id == Category.id", foreign_keys=[category_id],
        viewonly=True,
    )


INVENTORY_STATUSES = ("in_progress", "completed", "cancelled")
ITEM_STATUSES = ("pending", "counted", "skipped")


class InventorySession(Base):
    __tablename__ = "inventory_sessions"
    __table_args__ = (
        UniqueConstraint("club_id", "number"),
        UniqueConstraint("club_id", "id"),
        # Не более одной незавершённой инвентаризации на клуб.
        Index(
            "uq_inventory_sessions_active", "club_id", unique=True,
            postgresql_where=text("status = 'in_progress'"),
        ),
        CheckConstraint(_in("status", INVENTORY_STATUSES), name="status"),
    )
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    number: Mapped[int]
    status: Mapped[str] = mapped_column(String(16), default="in_progress")
    # Снимок названия: None — полный пересчёт.
    scope_name: Mapped[str | None] = mapped_column(String(80))
    comment: Mapped[str | None] = mapped_column(Text)
    # Сколько единиц продаж было внесено в учёт с прошлой инвентаризации (0 — данных о продажах нет).
    sales_recorded: Mapped[Decimal] = mapped_column(QTY, default=Decimal(0))
    started_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    closed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    closed_at: Mapped[datetime | None]


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    __table_args__ = (
        UniqueConstraint("session_id", "product_id"),
        UniqueConstraint("session_id", "position"),
        Index("ix_inventory_items_product_id", "product_id"),
        ForeignKeyConstraint(["club_id", "session_id"], ["inventory_sessions.club_id", "inventory_sessions.id"]),
        _product_fk(),
        CheckConstraint(_in("status", ITEM_STATUSES), name="status"),
        CheckConstraint("actual_qty >= 0", name="actual_qty"),
        CheckConstraint(
            "(status = 'counted') = (actual_qty IS NOT NULL AND base_qty IS NOT NULL)", name="counted"
        ),
    )
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    session_id: Mapped[int] = mapped_column(BigInteger)
    product_id: Mapped[int] = mapped_column(BigInteger)
    position: Mapped[int]
    # Снимок на момент старта — дальнейшие правки каталога и операции его не меняют.
    product_name: Mapped[str] = mapped_column(String(160))
    category_name: Mapped[str] = mapped_column(String(80))
    unit: Mapped[str] = mapped_column(String(16))
    unit_cost: Mapped[Decimal | None] = mapped_column(MONEY)
    expected_qty: Mapped[Decimal] = mapped_column(QTY)
    # Расчётный остаток, с которым сравнивается факт: снимок + операции, проведённые до пересчёта позиции.
    base_qty: Mapped[Decimal | None] = mapped_column(QTY)
    actual_qty: Mapped[Decimal | None] = mapped_column(QTY)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    recounts: Mapped[int] = mapped_column(default=0)
    counted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    counted_at: Mapped[datetime | None]

    @property
    def difference(self) -> Decimal | None:
        return None if self.actual_qty is None else self.actual_qty - self.base_qty

    @property
    def difference_cost(self) -> Decimal:
        return (self.difference or Decimal(0)) * (self.unit_cost or Decimal(0))


class StockReceipt(Base):
    __tablename__ = "stock_receipts"
    __table_args__ = (
        UniqueConstraint("club_id", "op_key"),
        UniqueConstraint("club_id", "id"),
        Index("ix_stock_receipts_club_id_created_at", "club_id", "created_at"),
        ForeignKeyConstraint(["club_id", "supplier_id"], ["suppliers.club_id", "suppliers.id"]),
    )
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    op_key: Mapped[str] = mapped_column(String(80))
    supplier_id: Mapped[int | None] = mapped_column(BigInteger)
    total_cost: Mapped[Decimal] = mapped_column(MONEY, default=Decimal(0))
    comment: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), default="manual")
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    reversed_at: Mapped[datetime | None]
    reversed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    items: Mapped[list[StockReceiptItem]] = relationship(
        lazy="selectin", order_by="StockReceiptItem.id",
        primaryjoin="StockReceipt.id == foreign(StockReceiptItem.receipt_id)",
    )


class StockReceiptItem(Base):
    __tablename__ = "stock_receipt_items"
    __table_args__ = (
        ForeignKeyConstraint(["club_id", "receipt_id"], ["stock_receipts.club_id", "stock_receipts.id"]),
        _product_fk(),
        Index("ix_stock_receipt_items_receipt_id", "receipt_id"),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("purchase_price >= 0", name="purchase_price"),
    )
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    receipt_id: Mapped[int] = mapped_column(BigInteger)
    product_id: Mapped[int] = mapped_column(BigInteger)
    product_name: Mapped[str] = mapped_column(String(160))
    unit: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    purchase_price: Mapped[Decimal | None] = mapped_column(MONEY)
    total_cost: Mapped[Decimal] = mapped_column(MONEY)


WRITEOFF_REASONS = {
    "expired": "Истёк срок годности",
    "damaged": "Повреждение",
    "staff": "Личное потребление сотрудников",
    "error": "Ошибка учёта",
    "other": "Другое",
}


class StockWriteoff(Base):
    __tablename__ = "stock_writeoffs"
    __table_args__ = (
        UniqueConstraint("club_id", "op_key"),
        UniqueConstraint("club_id", "id"),
        Index("ix_stock_writeoffs_club_id_created_at", "club_id", "created_at"),
        _product_fk(),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint(_in("reason", tuple(WRITEOFF_REASONS)), name="reason"),
    )
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    op_key: Mapped[str] = mapped_column(String(80))
    product_id: Mapped[int] = mapped_column(BigInteger)
    product_name: Mapped[str] = mapped_column(String(160))
    unit: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[Decimal] = mapped_column(QTY)
    reason: Mapped[str] = mapped_column(String(16))
    unit_cost: Mapped[Decimal | None] = mapped_column(MONEY)
    total_cost: Mapped[Decimal] = mapped_column(MONEY)
    comment: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), default="manual")
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    reversed_at: Mapped[datetime | None]
    reversed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


MOVEMENT_TYPES = {
    "initial": "Начальный остаток",
    "receipt": "Поступление",
    "sale": "Продажа",
    "writeoff": "Списание",
    "adjustment": "Корректировка",
    "inventory": "Инвентаризация",
    "reversal": "Сторно",
}
SOURCES = {
    "manual": "ручной ввод",
    "import": "импорт Excel",
    "ocr": "распознанное фото",
    "text": "сообщение",
    "inventory": "инвентаризация",
}


class StockMovement(Base):
    """Журнал движения: только добавление (UPDATE/DELETE запрещены триггером БД)."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        UniqueConstraint("club_id", "op_key"),
        Index("ix_stock_movements_club_id_created_at", "club_id", "created_at"),
        Index("ix_stock_movements_product_id_id", "product_id", "id"),
        _product_fk(),
        ForeignKeyConstraint(["club_id", "receipt_id"], ["stock_receipts.club_id", "stock_receipts.id"]),
        ForeignKeyConstraint(["club_id", "writeoff_id"], ["stock_writeoffs.club_id", "stock_writeoffs.id"]),
        ForeignKeyConstraint(["club_id", "session_id"], ["inventory_sessions.club_id", "inventory_sessions.id"]),
        CheckConstraint(_in("type", tuple(MOVEMENT_TYPES)), name="type"),
        CheckConstraint("quantity <> 0", name="quantity"),
    )
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    op_key: Mapped[str | None] = mapped_column(String(80))
    product_id: Mapped[int] = mapped_column(BigInteger)
    type: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[Decimal] = mapped_column(QTY)  # со знаком
    balance_after: Mapped[Decimal] = mapped_column(QTY)
    unit_cost: Mapped[Decimal | None] = mapped_column(MONEY)
    source: Mapped[str] = mapped_column(String(16), default="manual")
    receipt_id: Mapped[int | None] = mapped_column(BigInteger)
    writeoff_id: Mapped[int | None] = mapped_column(BigInteger)
    session_id: Mapped[int | None] = mapped_column(BigInteger)
    comment: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Attachment(Base):
    """Присланный файл или сообщение и черновик распознанных строк (до подтверждения — не операция)."""

    __tablename__ = "attachments"
    __table_args__ = (
        CheckConstraint(_in("status", ("new", "draft", "confirmed", "rejected")), name="status"),
        Index("ix_attachments_club_id_created_at", "club_id", "created_at"),
    )
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    kind: Mapped[str] = mapped_column(String(16))  # photo | text
    file_id: Mapped[str | None] = mapped_column(Text)
    raw_text: Mapped[str | None] = mapped_column(Text)
    draft: Mapped[dict[str, Any] | None]
    status: Mapped[str] = mapped_column(String(16), default="new")
    operation: Mapped[str | None] = mapped_column(String(16))
    sender_name: Mapped[str | None] = mapped_column(String(255))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    processed_at: Mapped[datetime | None]


class AuditLog(Base):
    """История действий: только добавление."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_club_id_created_at", "club_id", "created_at"),)
    id: Mapped[int] = _pk()
    club_id: Mapped[int] = _club()
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(48))
    entity_id: Mapped[int | None] = mapped_column(BigInteger)
    details: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class FsmState(Base):
    """Состояние диалога: благодаря таблице перезапуск бота не теряет введённое."""

    __tablename__ = "fsm_states"
    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    state: Mapped[str | None] = mapped_column(String(120))
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
