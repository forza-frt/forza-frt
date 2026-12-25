"""Движение товаров. Единственное место, где меняется Product.current_stock.

Блокировки: строки товаров всегда берутся FOR UPDATE в порядке id — это исключает взаимные блокировки
и потерянные обновления. Повторное проведение отсекается ключом операции op_key.
"""
import zlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    WRITEOFF_REASONS,
    InventoryItem,
    InventorySession,
    Product,
    StockMovement,
    StockReceipt,
    StockReceiptItem,
    StockWriteoff,
    utcnow,
)
from app.errors import AlreadyDone, DomainError
from app.services import audit
from app.services.numbers import money


@dataclass(frozen=True)
class Line:
    product_id: int
    quantity: Decimal
    price: Decimal | None = None


async def _guard(session: AsyncSession, club_id: int, op_key: str) -> None:
    """Сериализует операции с одинаковым ключом до конца транзакции."""
    await session.execute(select(func.pg_advisory_xact_lock(club_id, zlib.crc32(op_key.encode()) - 2**31)))


async def lock_products(session: AsyncSession, club_id: int, ids: Iterable[int]) -> dict[int, Product]:
    wanted = set(ids)
    rows = await session.scalars(
        select(Product).where(Product.club_id == club_id, Product.id.in_(wanted)).order_by(Product.id)
        .with_for_update(of=Product).execution_options(populate_existing=True))
    found = {row.id: row for row in rows}
    if len(found) != len(wanted):
        raise DomainError("Товар не найден.")
    return found


async def _rebase_active_count(session: AsyncSession, product: Product, delta: Decimal,
                               happened_before=None) -> None:
    """Учётные записи (продажи, корректировки) относятся к периоду ДО пересчёта.

    Если позиция уже посчитана в открытой инвентаризации, сдвигаем расчётную базу сравнения; иначе
    внесённые после пересчёта продажи вычлись бы дважды. Физические операции (приход, списание) базу
    не трогают: они случились после пересчёта и просто прибавятся к подтверждённому остатку.
    """
    item = await session.scalar(
        select(InventoryItem).join(InventorySession, InventorySession.id == InventoryItem.session_id)
        .where(InventoryItem.club_id == product.club_id, InventoryItem.product_id == product.id,
               InventorySession.status == "in_progress", InventoryItem.status == "counted")
        .execution_options(populate_existing=True))
    if item and (happened_before is None or happened_before <= item.counted_at):
        item.base_qty += delta


async def move(session: AsyncSession, product: Product, type_: str, quantity: Decimal, *, source: str = "manual",
               user_id: int | None = None, unit_cost: Decimal | None = None, comment: str | None = None,
               op_key: str | None = None, **refs: int | None) -> StockMovement:
    """Товар должен быть заблокирован вызывающим (или только что создан)."""
    product.current_stock += quantity
    row = StockMovement(
        club_id=product.club_id, product_id=product.id, type=type_, quantity=quantity,
        balance_after=product.current_stock, source=source, user_id=user_id, comment=comment, op_key=op_key,
        unit_cost=product.purchase_price if unit_cost is None else unit_cost, **refs)
    session.add(row)
    if type_ in ("sale", "adjustment"):
        await _rebase_active_count(session, product, quantity)
    await session.flush()
    return row


def _check_lines(lines: Sequence[Line]) -> None:
    if not lines:
        raise DomainError("Нет ни одной позиции.")
    if any(line.quantity <= 0 for line in lines):
        raise DomainError("Количество должно быть больше нуля.")


async def post_receipt(session: AsyncSession, club_id: int, user_id: int, lines: Sequence[Line], op_key: str,
                       *, supplier_id: int | None = None, comment: str | None = None,
                       source: str = "manual") -> StockReceipt:
    _check_lines(lines)
    await _guard(session, club_id, op_key)
    if await session.scalar(select(StockReceipt.id).where(
            StockReceipt.club_id == club_id, StockReceipt.op_key == op_key)):
        raise AlreadyDone()
    products = await lock_products(session, club_id, (line.product_id for line in lines))
    receipt = StockReceipt(club_id=club_id, op_key=op_key, supplier_id=supplier_id, comment=comment,
                           source=source, user_id=user_id, total_cost=Decimal(0), items=[])
    session.add(receipt)
    await session.flush()
    for line in lines:
        product = products[line.product_id]
        if line.price is not None:
            product.purchase_price = line.price
        price = product.purchase_price
        total = money(line.quantity * (price or 0))
        receipt.items.append(StockReceiptItem(
            club_id=club_id, receipt_id=receipt.id, product_id=product.id, product_name=product.name,
            unit=product.unit, quantity=line.quantity, purchase_price=price, total_cost=total))
        receipt.total_cost += total
        await move(session, product, "receipt", line.quantity, source=source, user_id=user_id,
                   comment=comment, receipt_id=receipt.id)
    audit.log(session, club_id, user_id, "receipt.create", receipt.id,
              positions=len(lines), total=receipt.total_cost)
    await session.flush()
    return receipt


async def post_writeoffs(session: AsyncSession, club_id: int, user_id: int, lines: Sequence[Line], reason: str,
                         op_key: str, *, comment: str | None = None, source: str = "manual") -> list[StockWriteoff]:
    _check_lines(lines)
    if reason not in WRITEOFF_REASONS:
        raise DomainError("Укажите причину списания.")
    await _guard(session, club_id, op_key)
    if await session.scalar(select(StockWriteoff.id).where(
            StockWriteoff.club_id == club_id, StockWriteoff.op_key == f"{op_key}:0")):
        raise AlreadyDone()
    products = await lock_products(session, club_id, (line.product_id for line in lines))
    result = []
    for index, line in enumerate(lines):
        product = products[line.product_id]
        row = StockWriteoff(
            club_id=club_id, op_key=f"{op_key}:{index}", product_id=product.id, product_name=product.name,
            unit=product.unit, quantity=line.quantity, reason=reason, unit_cost=product.purchase_price,
            total_cost=money(line.quantity * (product.purchase_price or 0)), comment=comment, source=source,
            user_id=user_id)
        session.add(row)
        await session.flush()
        await move(session, product, "writeoff", -line.quantity, source=source, user_id=user_id,
                   comment=comment, writeoff_id=row.id)
        audit.log(session, club_id, user_id, "writeoff.create", row.id, name=product.name,
                  quantity=line.quantity, reason=WRITEOFF_REASONS[reason], total=row.total_cost)
        result.append(row)
    return result


async def _seen(session: AsyncSession, club_id: int, op_key: str) -> None:
    await _guard(session, club_id, op_key)
    if await session.scalar(select(StockMovement.id).where(
            StockMovement.club_id == club_id, StockMovement.op_key == f"{op_key}:0")):
        raise AlreadyDone()


async def post_sales(session: AsyncSession, club_id: int, user_id: int, lines: Sequence[Line], op_key: str,
                     *, comment: str | None = None, source: str = "manual") -> list[StockMovement]:
    """Продажи, внесённые вручную или из отчёта. Автоматической связи с Colizeum нет."""
    _check_lines(lines)
    await _seen(session, club_id, op_key)
    products = await lock_products(session, club_id, (line.product_id for line in lines))
    result = [
        await move(session, products[line.product_id], "sale", -line.quantity, source=source, user_id=user_id,
                   comment=comment, op_key=f"{op_key}:{index}")
        for index, line in enumerate(lines)
    ]
    audit.log(session, club_id, user_id, "sale.create", None, positions=len(lines),
              quantity=sum(line.quantity for line in lines))
    return result


async def set_balances(session: AsyncSession, club_id: int, user_id: int, lines: Sequence[Line], op_key: str,
                       *, comment: str, source: str = "manual") -> list[StockMovement]:
    """Приводит расчётный остаток к значению line.quantity корректировкой."""
    if not lines:
        raise DomainError("Нет ни одной позиции.")
    if len({line.product_id for line in lines}) != len(lines):
        raise DomainError("Один и тот же товар указан дважды — уберите лишнюю строку.")
    await _seen(session, club_id, op_key)
    products = await lock_products(session, club_id, (line.product_id for line in lines))
    result: list[StockMovement] = []
    for line in lines:
        product = products[line.product_id]
        delta = line.quantity - product.current_stock
        if delta:
            result.append(await move(session, product, "adjustment", delta, source=source, user_id=user_id,
                                     comment=comment, op_key=f"{op_key}:{len(result)}"))
            audit.log(session, club_id, user_id, "stock.adjust", product.id, name=product.name,
                      delta=delta, new=line.quantity, comment=comment)
    return result


async def _refuse_if_confirmed(session: AsyncSession, club_id: int, product_ids: Iterable[int], since) -> None:
    """После инвентаризации остаток подтверждён пересчётом: сторно более ранней операции его бы испортило."""
    row = (await session.execute(
        select(InventorySession.number, InventoryItem.product_name)
        .join(InventoryItem, InventoryItem.session_id == InventorySession.id)
        .where(InventorySession.club_id == club_id, InventorySession.status == "completed",
               InventoryItem.product_id.in_(set(product_ids)), InventoryItem.status == "counted",
               InventoryItem.counted_at >= since).limit(1))).first()
    if row:
        raise DomainError(
            f"Сторно невозможно: остаток «{row.product_name}» уже подтверждён инвентаризацией №{row.number}. "
            "Используйте корректировку в карточке товара.")


async def reverse_receipt(session: AsyncSession, club_id: int, user_id: int, receipt_id: int) -> StockReceipt:
    receipt = await session.scalar(
        select(StockReceipt).where(StockReceipt.club_id == club_id, StockReceipt.id == receipt_id)
        .with_for_update().execution_options(populate_existing=True))
    if receipt is None:
        raise DomainError("Поступление не найдено.")
    if receipt.reversed_at:
        raise AlreadyDone("Это поступление уже сторнировано.")
    products = await lock_products(session, club_id, (item.product_id for item in receipt.items))
    await _refuse_if_confirmed(session, club_id, products, receipt.created_at)
    for item in receipt.items:
        product = products[item.product_id]
        await _rebase_active_count(session, product, -item.quantity, receipt.created_at)
        await move(session, product, "reversal", -item.quantity, user_id=user_id, unit_cost=item.purchase_price,
                   comment=f"Сторно поступления №{receipt.id}", receipt_id=receipt.id)
    receipt.reversed_at, receipt.reversed_by = utcnow(), user_id
    audit.log(session, club_id, user_id, "receipt.reverse", receipt.id, total=receipt.total_cost)
    return receipt


async def reverse_writeoff(session: AsyncSession, club_id: int, user_id: int, writeoff_id: int) -> StockWriteoff:
    row = await session.scalar(
        select(StockWriteoff).where(StockWriteoff.club_id == club_id, StockWriteoff.id == writeoff_id)
        .with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise DomainError("Списание не найдено.")
    if row.reversed_at:
        raise AlreadyDone("Это списание уже сторнировано.")
    product = (await lock_products(session, club_id, [row.product_id]))[row.product_id]
    await _refuse_if_confirmed(session, club_id, [row.product_id], row.created_at)
    await _rebase_active_count(session, product, row.quantity, row.created_at)
    await move(session, product, "reversal", row.quantity, user_id=user_id, unit_cost=row.unit_cost,
               comment=f"Сторно списания №{row.id}", writeoff_id=row.id)
    row.reversed_at, row.reversed_by = utcnow(), user_id
    audit.log(session, club_id, user_id, "writeoff.reverse", row.id, name=row.product_name, total=row.total_cost)
    return row


async def product_movements(session: AsyncSession, club_id: int, product_id: int | None = None, *,
                            page: int = 0, size: int = 10) -> tuple[list[tuple[StockMovement, str, str]], int]:
    where = [StockMovement.club_id == club_id]
    if product_id:
        where.append(StockMovement.product_id == product_id)
    total = await session.scalar(select(func.count()).select_from(StockMovement).where(*where)) or 0
    rows = await session.execute(
        select(StockMovement, Product.name, Product.unit).join(Product, Product.id == StockMovement.product_id)
        .where(*where).order_by(StockMovement.id.desc()).offset(page * size).limit(size))
    return [tuple(row) for row in rows], total


async def sales_since_confirmation(session: AsyncSession, product: Product) -> Decimal:
    """Сколько продаж внесено после последнего пересчёта (0 → расчётный остаток их не учитывает)."""
    confirmed = (
        select(func.max(InventorySession.closed_at))
        .join(InventoryItem, InventoryItem.session_id == InventorySession.id)
        .where(InventorySession.status == "completed", InventoryItem.product_id == product.id,
               InventoryItem.status == "counted").scalar_subquery())
    return await session.scalar(select(func.coalesce(func.sum(-StockMovement.quantity), 0)).where(
        StockMovement.club_id == product.club_id, StockMovement.product_id == product.id,
        StockMovement.type == "sale", StockMovement.created_at > func.coalesce(confirmed, product.created_at)))


async def find_mismatches(session: AsyncSession, club_id: int) -> list[tuple[str, Decimal, Decimal]]:
    """Самопроверка: кэш остатка должен совпадать с суммой журнала движений."""
    total = func.coalesce(func.sum(StockMovement.quantity), 0)
    rows = await session.execute(
        select(Product.name, Product.current_stock, total)
        .outerjoin(StockMovement, StockMovement.product_id == Product.id)
        .where(Product.club_id == club_id).group_by(Product.id).having(Product.current_stock != total))
    return [tuple(row) for row in rows]
