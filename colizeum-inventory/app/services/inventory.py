"""Инвентаризация: снимок остатков, пошаговый ввод, сверка."""
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Club, InventoryItem, InventorySession, Product, StockMovement, User, utcnow
from app.errors import AlreadyDone, DomainError
from app.services import audit, catalog, stock
from app.services.names import name_key
from app.services.numbers import fmt_qty


async def active(session: AsyncSession, club_id: int) -> InventorySession | None:
    return await session.scalar(select(InventorySession).where(
        InventorySession.club_id == club_id, InventorySession.status == "in_progress"))


async def get(session: AsyncSession, club_id: int, session_id: int, *, lock: bool = False) -> InventorySession:
    query = select(InventorySession).where(InventorySession.club_id == club_id, InventorySession.id == session_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await session.scalar(query)
    if row is None:
        raise DomainError("Инвентаризация не найдена.")
    return row


async def _get_open(session: AsyncSession, club_id: int, session_id: int) -> InventorySession:
    row = await get(session, club_id, session_id, lock=True)
    if row.status == "completed":
        raise AlreadyDone(f"Инвентаризация №{row.number} уже завершена.")
    if row.status == "cancelled":
        raise AlreadyDone(f"Инвентаризация №{row.number} отменена.")
    return row


async def start(session: AsyncSession, club_id: int, user_id: int, category_id: int | None = None) -> InventorySession:
    """category_id: None — полный пересчёт, 0 — товары без категории."""
    # Блокировка клуба сериализует старт и нумерацию.
    await session.execute(select(Club.id).where(Club.id == club_id).with_for_update())
    current = await active(session, club_id)
    if current:
        raise DomainError(f"Уже идёт инвентаризация №{current.number}. Завершите или отмените её.")
    products = await catalog.all_products(session, club_id)
    scope = None
    if category_id is not None:
        scope = (await catalog.get_category(session, club_id, category_id)).name if category_id else catalog.NO_CATEGORY
        products = [p for p in products if (p.category_id or 0) == category_id]
    if not products:
        raise DomainError("Нет активных товаров для пересчёта. Сначала заполните каталог.")
    # Снимок берётся под блокировкой, чтобы параллельная операция не попала в него наполовину.
    await stock.lock_products(session, club_id, [p.id for p in products])
    number = (await session.scalar(select(func.max(InventorySession.number)).where(
        InventorySession.club_id == club_id)) or 0) + 1
    row = InventorySession(club_id=club_id, number=number, scope_name=scope, started_by=user_id)
    session.add(row)
    try:
        await session.flush()
    except IntegrityError as error:  # страховка на уровне БД
        raise DomainError("Инвентаризация уже начата.") from error
    session.add_all(
        InventoryItem(
            club_id=club_id, session_id=row.id, product_id=p.id, position=position, product_name=p.name,
            category_name=p.category.name if p.category else catalog.NO_CATEGORY, unit=p.unit,
            unit_cost=p.purchase_price, expected_qty=p.current_stock)
        for position, p in enumerate(products, 1))
    audit.log(session, club_id, user_id, "inventory.start", row.id, number=number,
              scope=scope or "полная", positions=len(products))
    await session.flush()
    return row


async def get_item(session: AsyncSession, club_id: int, item_id: int, *, lock: bool = False) -> InventoryItem:
    query = select(InventoryItem).where(InventoryItem.club_id == club_id, InventoryItem.id == item_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await session.scalar(query)
    if row is None:
        raise DomainError("Позиция не найдена.")
    return row


async def record(session: AsyncSession, club_id: int, user_id: int, item_id: int, quantity: Decimal) -> InventoryItem:
    """Записывает факт. Повторный вызов — пересчёт: база сравнения обновляется на текущий момент."""
    item = await get_item(session, club_id, item_id)
    await _get_open(session, club_id, item.session_id)
    product = (await stock.lock_products(session, club_id, [item.product_id]))[item.product_id]
    item = await get_item(session, club_id, item_id, lock=True)
    if item.status == "counted" and item.actual_qty == quantity and item.base_qty == product.current_stock:
        return item
    if item.status == "counted":
        item.recounts += 1
        audit.log(session, club_id, user_id, "inventory.recount", item.session_id, name=item.product_name,
                  old=item.actual_qty, new=quantity)
    item.status, item.actual_qty, item.base_qty = "counted", quantity, product.current_stock
    item.counted_by, item.counted_at = user_id, utcnow()
    await session.flush()
    return item


async def skip(session: AsyncSession, club_id: int, item_id: int) -> InventoryItem:
    item = await get_item(session, club_id, item_id)
    await _get_open(session, club_id, item.session_id)
    item = await get_item(session, club_id, item_id, lock=True)
    if item.status == "pending":  # уже введённое значение пропуск не стирает
        item.status = "skipped"
    return item


async def skip_category(session: AsyncSession, club_id: int, session_id: int, category: str) -> int:
    await _get_open(session, club_id, session_id)
    result = await session.execute(
        update(InventoryItem).where(InventoryItem.club_id == club_id, InventoryItem.session_id == session_id,
                                    InventoryItem.category_name == category, InventoryItem.status == "pending")
        .values(status="skipped"))
    return result.rowcount


@dataclass
class Progress:
    total: int
    counted: int
    skipped: int
    categories: list[tuple[str, int, int]]  # название, обработано, всего

    @property
    def done(self) -> int:
        return self.counted + self.skipped

    @property
    def pending(self) -> int:
        return self.total - self.done


async def progress(session: AsyncSession, session_id: int) -> Progress:
    rows = (await session.execute(
        select(InventoryItem.category_name, func.count(),
               func.count(case((InventoryItem.status == "counted", 1))),
               func.count(case((InventoryItem.status == "skipped", 1))))
        .where(InventoryItem.session_id == session_id).group_by(InventoryItem.category_name)
        .order_by(func.min(InventoryItem.position)))).all()
    return Progress(
        total=sum(r[1] for r in rows), counted=sum(r[2] for r in rows), skipped=sum(r[3] for r in rows),
        categories=[(r[0], r[2] + r[3], r[1]) for r in rows])


async def next_item(session: AsyncSession, session_id: int, after: int = 0, *, status: str = "pending",
                    category: str | None = None) -> InventoryItem | None:
    """Следующая позиция с данным статусом; по достижении конца — с начала списка."""
    query = select(InventoryItem).where(InventoryItem.session_id == session_id, InventoryItem.status == status)
    if category is not None:
        query = query.where(InventoryItem.category_name == category)
    wrapped = case((InventoryItem.position > after, 0), else_=1)
    return await session.scalar(query.order_by(wrapped, InventoryItem.position).limit(1))


async def neighbour(session: AsyncSession, item: InventoryItem, step: int) -> InventoryItem | None:
    """Соседняя позиция независимо от статуса (листание)."""
    query = select(InventoryItem).where(InventoryItem.session_id == item.session_id)
    if step > 0:
        query = query.where(InventoryItem.position > item.position).order_by(InventoryItem.position)
    else:
        query = query.where(InventoryItem.position < item.position).order_by(InventoryItem.position.desc())
    return await session.scalar(query.limit(1))


async def first_in_category(session: AsyncSession, session_id: int, category: str) -> InventoryItem | None:
    return await next_item(session, session_id, category=category) or await session.scalar(
        select(InventoryItem).where(InventoryItem.session_id == session_id, InventoryItem.category_name == category)
        .order_by(InventoryItem.position).limit(1))


async def find_items(session: AsyncSession, session_id: int, text: str, limit: int = 8) -> list[InventoryItem]:
    """Поиск позиции внутри инвентаризации по названию или штрихкоду."""
    by_code = await session.scalars(
        select(InventoryItem).join(Product, Product.id == InventoryItem.product_id)
        .where(InventoryItem.session_id == session_id, Product.barcode == text.strip()))
    found = list(by_code)
    if found:
        return found
    words = name_key(text).split()
    if not words:
        return []
    query = (select(InventoryItem).join(Product, Product.id == InventoryItem.product_id)
             .where(InventoryItem.session_id == session_id,
                    *(Product.name_key.contains(word, autoescape=True) for word in words))
             .order_by(InventoryItem.position).limit(limit))
    return list(await session.scalars(query))


async def items_page(session: AsyncSession, session_id: int, status: str, page: int,
                     size: int = 8) -> tuple[list[InventoryItem], int]:
    where = (InventoryItem.session_id == session_id, InventoryItem.status == status)
    total = await session.scalar(select(func.count()).select_from(InventoryItem).where(*where)) or 0
    order = InventoryItem.counted_at.desc() if status == "counted" else InventoryItem.position
    rows = await session.scalars(
        select(InventoryItem).where(*where).order_by(order, InventoryItem.id).offset(page * size).limit(size))
    return list(rows), total


async def set_comment(session: AsyncSession, club_id: int, user_id: int, session_id: int, text: str) -> None:
    row = await get(session, club_id, session_id, lock=True)
    audit.log(session, club_id, user_id, "inventory.comment", row.id, old=row.comment, new=text[:1000])
    row.comment = text.strip()[:1000] or None


async def cancel(session: AsyncSession, club_id: int, user_id: int, session_id: int) -> InventorySession:
    """Остатки не меняются; введённые значения и факт отмены остаются в истории."""
    row = await _get_open(session, club_id, session_id)
    counted = (await progress(session, session_id)).counted
    row.status, row.closed_by, row.closed_at = "cancelled", user_id, utcnow()
    audit.log(session, club_id, user_id, "inventory.cancel", row.id, number=row.number, counted=counted)
    return row


async def complete(session: AsyncSession, club_id: int, user_id: int, session_id: int) -> InventorySession:
    row = await _get_open(session, club_id, session_id)
    ids = list(await session.scalars(select(InventoryItem.product_id).where(
        InventoryItem.session_id == session_id, InventoryItem.status == "counted")))
    if not ids:
        raise DomainError("Не посчитано ни одной позиции — завершать нечего. Инвентаризацию можно отменить.")
    products = await stock.lock_products(session, club_id, ids)
    # Перечитываем после блокировки: базу мог сдвинуть параллельный ввод продаж.
    items = list(await session.scalars(
        select(InventoryItem).where(InventoryItem.session_id == session_id, InventoryItem.status == "counted")
        .order_by(InventoryItem.position).execution_options(populate_existing=True)))
    row.sales_recorded = await _sales_recorded(session, row, ids)
    for item in items:
        product = products[item.product_id]
        if item.difference:
            await stock.move(session, product, "inventory", item.difference, source="inventory", user_id=user_id,
                             unit_cost=item.unit_cost, session_id=row.id,
                             comment=f"Инвентаризация №{row.number}: факт {fmt_qty(item.actual_qty)}")
        product.last_actual_qty, product.last_actual_at = item.actual_qty, item.counted_at
    row.status, row.closed_by, row.closed_at = "completed", user_id, utcnow()
    audit.log(session, club_id, user_id, "inventory.complete", row.id, number=row.number, counted=len(items))
    await session.flush()
    return row


async def _sales_recorded(session: AsyncSession, row: InventorySession, product_ids: Sequence[int]) -> Decimal:
    previous = await session.scalar(select(func.max(InventorySession.closed_at)).where(
        InventorySession.club_id == row.club_id, InventorySession.status == "completed"))
    query = select(func.coalesce(func.sum(-StockMovement.quantity), 0)).where(
        StockMovement.club_id == row.club_id, StockMovement.type == "sale",
        StockMovement.product_id.in_(product_ids))
    if previous:
        query = query.where(StockMovement.created_at > previous)
    return await session.scalar(query)


# ---------- результат ----------

@dataclass
class Result:
    club_name: str
    currency: str
    timezone: str
    inventory: InventorySession
    started_by: str
    items: list[InventoryItem]
    counted: list[InventoryItem] = field(init=False)
    shortages: list[InventoryItem] = field(init=False)
    surpluses: list[InventoryItem] = field(init=False)

    def __post_init__(self):
        self.counted = [i for i in self.items if i.status == "counted"]
        self.shortages = sorted((i for i in self.counted if i.difference < 0),
                                key=lambda i: (i.difference_cost, i.difference))
        self.surpluses = sorted((i for i in self.counted if i.difference > 0),
                                key=lambda i: (-i.difference_cost, -i.difference))

    @property
    def matched(self) -> int:
        return len(self.counted) - len(self.shortages) - len(self.surpluses)

    @property
    def not_counted(self) -> int:
        return len(self.items) - len(self.counted)

    @property
    def shortage_qty(self) -> Decimal:
        return sum((-i.difference for i in self.shortages), Decimal(0))

    @property
    def surplus_qty(self) -> Decimal:
        return sum((i.difference for i in self.surpluses), Decimal(0))

    @property
    def shortage_cost(self) -> Decimal:
        return sum((-i.difference_cost for i in self.shortages), Decimal(0))

    @property
    def surplus_cost(self) -> Decimal:
        return sum((i.difference_cost for i in self.surpluses), Decimal(0))

    @property
    def percent(self) -> Decimal:
        """Доля проверенных позиций, где факт не совпал с расчётом."""
        if not self.counted:
            return Decimal(0)
        return Decimal(100 * (len(self.shortages) + len(self.surpluses))) / len(self.counted)

    @property
    def without_price(self) -> int:
        return sum(1 for i in self.shortages + self.surpluses if i.unit_cost is None)

    @property
    def moved_during(self) -> bool:
        return any(i.base_qty != i.expected_qty for i in self.counted)

    @property
    def warnings(self) -> list[str]:
        notes = []
        if self.inventory.status == "completed" and not self.inventory.sales_recorded:
            notes.append("Продажи за период в учёт не вносились: недостача включает проданный товар, "
                         "а не только потери.")
        if self.without_price:
            notes.append(f"У {self.without_price} позиций с расхождением нет закупочной цены — "
                         "сумма занижена.")
        if self.moved_during:
            notes.append("Во время проверки проводились операции: сравнение идёт с остатком на момент "
                         "пересчёта позиции (снимок на старте сохранён в Excel).")
        return notes


async def result(session: AsyncSession, club_id: int, session_id: int) -> Result:
    row = await get(session, club_id, session_id)
    club = await session.get(Club, club_id)
    starter = await session.get(User, row.started_by)
    items = list(await session.scalars(
        select(InventoryItem).where(InventoryItem.club_id == club_id, InventoryItem.session_id == session_id)
        .order_by(InventoryItem.position)))
    return Result(club.name, club.currency, club.timezone, row, starter.full_name or str(starter.telegram_id), items)
