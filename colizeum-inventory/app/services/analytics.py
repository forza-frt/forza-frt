"""Статистика считается только по реальным записям; при нехватке данных возвращаются нули/пустые списки."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import InventoryItem, InventorySession, Product, StockReceipt, StockWriteoff

MONTHS = ("", "январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь",
          "октябрь", "ноябрь", "декабрь")

_diff = InventoryItem.actual_qty - InventoryItem.base_qty
_cost = _diff * func.coalesce(InventoryItem.unit_cost, 0)
_shortage_cost = func.coalesce(func.sum(case((_diff < 0, -_cost), else_=0)), 0)
_surplus_cost = func.coalesce(func.sum(case((_diff > 0, _cost), else_=0)), 0)


def month_bounds(tz: str, offset: int = 0, now: datetime | None = None) -> tuple[datetime, datetime, str]:
    """Границы календарного месяца в часовом поясе клуба. offset=-1 — прошлый месяц."""
    zone = ZoneInfo(tz)
    today = (now or datetime.now(zone)).astimezone(zone)
    index = today.year * 12 + today.month - 1 + offset
    start = datetime(index // 12, index % 12 + 1, 1, tzinfo=zone)
    end = datetime((index + 1) // 12, (index + 1) % 12 + 1, 1, tzinfo=zone)
    return start, end, f"{MONTHS[start.month]} {start.year}"


@dataclass
class Overview:
    positions: int
    stock_value: Decimal
    negative: int
    without_price: int
    low_stock: int
    writeoffs_total: Decimal
    shortage_total: Decimal
    surplus_total: Decimal
    inventories: int


async def overview(session: AsyncSession, club_id: int) -> Overview:
    positive = case((Product.current_stock > 0, Product.current_stock), else_=0)
    row = (await session.execute(select(
        func.count(), func.coalesce(func.sum(positive * func.coalesce(Product.purchase_price, 0)), 0),
        func.count(case((Product.current_stock < 0, 1))),
        func.count(case((Product.purchase_price.is_(None), 1))),
        func.count(case(((Product.min_stock > 0) & (Product.current_stock <= Product.min_stock), 1))),
    ).where(Product.club_id == club_id, Product.is_active))).one()
    writeoffs = await session.scalar(select(func.coalesce(func.sum(StockWriteoff.total_cost), 0)).where(
        StockWriteoff.club_id == club_id, StockWriteoff.reversed_at.is_(None)))
    short, over, count = (await session.execute(
        select(_shortage_cost, _surplus_cost, func.count(func.distinct(InventorySession.id)))
        .select_from(InventorySession).join(InventoryItem, InventoryItem.session_id == InventorySession.id)
        .where(InventorySession.club_id == club_id, InventorySession.status == "completed"))).one()
    return Overview(row[0], row[1], row[2], row[3], row[4], writeoffs, short, over, count)


@dataclass
class MonthStats:
    title: str
    receipts: Decimal
    writeoffs: Decimal
    shortage: Decimal
    surplus: Decimal
    inventories: int

    @property
    def empty(self) -> bool:
        return not (self.receipts or self.writeoffs or self.inventories)


async def month(session: AsyncSession, club_id: int, tz: str, offset: int = 0) -> MonthStats:
    start, end, title = month_bounds(tz, offset)

    async def total(model):
        return await session.scalar(select(func.coalesce(func.sum(model.total_cost), 0)).where(
            model.club_id == club_id, model.reversed_at.is_(None), model.created_at >= start,
            model.created_at < end))

    short, over, count = (await session.execute(
        select(_shortage_cost, _surplus_cost, func.count(func.distinct(InventorySession.id)))
        .select_from(InventorySession).join(InventoryItem, InventoryItem.session_id == InventorySession.id)
        .where(InventorySession.club_id == club_id, InventorySession.status == "completed",
               InventorySession.closed_at >= start, InventorySession.closed_at < end))).one()
    return MonthStats(title, await total(StockReceipt), await total(StockWriteoff), short, over, count)


async def dynamics(session: AsyncSession, club_id: int, limit: int = 6):
    """Последние инвентаризации от старых к новым: (сессия, недостача ₽, излишки ₽, расхождений, посчитано)."""
    rows = (await session.execute(
        select(InventorySession, _shortage_cost, _surplus_cost, func.count(case((_diff != 0, 1))),
               func.count(InventoryItem.actual_qty))
        .join(InventoryItem, InventoryItem.session_id == InventorySession.id)
        .where(InventorySession.club_id == club_id, InventorySession.status == "completed")
        .group_by(InventorySession.id).order_by(InventorySession.number.desc()).limit(limit))).all()
    return rows[::-1]


async def top_losses(session: AsyncSession, club_id: int, limit: int = 10):
    """(товар, ед., недостающих единиц, стоимость, в скольких инвентаризациях)."""
    qty = func.sum(-_diff)
    return (await session.execute(
        select(Product.name, Product.unit, qty, func.sum(-_cost), func.count())
        .select_from(InventoryItem).join(InventorySession, InventorySession.id == InventoryItem.session_id)
        .join(Product, Product.id == InventoryItem.product_id)
        .where(InventoryItem.club_id == club_id, InventorySession.status == "completed", _diff < 0)
        .group_by(Product.id).order_by(func.sum(-_cost).desc(), qty.desc()).limit(limit))).all()


async def top_writeoffs(session: AsyncSession, club_id: int, limit: int = 10):
    """(товар, ед., раз, единиц, стоимость) — самые часто списываемые."""
    return (await session.execute(
        select(Product.name, Product.unit, func.count(), func.sum(StockWriteoff.quantity),
               func.sum(StockWriteoff.total_cost))
        .join(Product, Product.id == StockWriteoff.product_id)
        .where(StockWriteoff.club_id == club_id, StockWriteoff.reversed_at.is_(None))
        .group_by(Product.id).order_by(func.count().desc(), func.sum(StockWriteoff.total_cost).desc())
        .limit(limit))).all()


async def writeoffs_by_reason(session: AsyncSession, club_id: int):
    return (await session.execute(
        select(StockWriteoff.reason, func.count(), func.sum(StockWriteoff.total_cost))
        .where(StockWriteoff.club_id == club_id, StockWriteoff.reversed_at.is_(None))
        .group_by(StockWriteoff.reason).order_by(func.sum(StockWriteoff.total_cost).desc()))).all()
