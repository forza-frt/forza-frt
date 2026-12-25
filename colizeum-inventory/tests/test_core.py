"""Бизнес-логика на настоящей базе: каталог, склад, сверка, ограничения БД."""
import asyncio
from decimal import Decimal as D

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.db.models import AuditLog, Category, Club, InventoryItem, Product, StockMovement, StockWriteoff, User
from app.demo import demo_products
from app.errors import AlreadyDone, DomainError
from app.services import analytics, catalog, inventory, stock
from app.services.catalog import NewProduct
from app.services.numbers import fmt_money, fmt_qty, parse_price, parse_qty_price, parse_quantity
from app.services.stock import Line

CLUB = 1


async def make(db, name="Кола 0.5 л", qty=24, price="50", **kwargs) -> Product:
    product = await catalog.create_product(db, CLUB, 1, NewProduct(
        name, initial_stock=D(qty), purchase_price=D(price) if price else None, **kwargs))
    await db.commit()
    return product


async def fresh(db, product_id) -> Product:
    return await db.scalar(select(Product).where(Product.id == product_id).execution_options(populate_existing=True))


async def item_of(db, session_id, product) -> InventoryItem:
    return await db.scalar(select(InventoryItem).where(
        InventoryItem.session_id == session_id, InventoryItem.product_id == product.id))


# ---------- числа ----------

@pytest.mark.parametrize("raw,expected", [
    ("24", 24), (" 2*24+5 ", 53), ("2 х 24 + 5", 53), ("0", 0), ("12+8", 20)])
def test_quantity(raw, expected):
    assert parse_quantity(raw) == expected


@pytest.mark.parametrize("raw", ["", "abc", "-5", "−5", "1e5", "NaN", "24 45", "1.5", "999999", "٣", "2**3", "+5"])
def test_quantity_rejects(raw):
    with pytest.raises(DomainError):
        parse_quantity(raw)


def test_numbers_formatting():
    assert parse_quantity("1,5", "кг") == D("1.5")
    assert parse_price("1 234,50 ₽") == D("1234.50")
    assert parse_qty_price("24 45.50", "шт") == (24, D("45.50"))
    assert (fmt_qty(D("-3.000"), sign=True), fmt_qty(D("100")), fmt_qty(D("2"), sign=True)) == ("−3", "100", "+2")
    assert fmt_money(D("-1234.5")) == "−1 234,50 ₽"


# ---------- каталог ----------

async def test_product_lifecycle(db):
    product = await make(db, category="Напитки", barcode="4600000000001")
    assert product.current_stock == 24 and product.category.name == "Напитки"
    with pytest.raises(DomainError, match="уже есть"):
        await catalog.create_product(db, CLUB, 1, NewProduct("  КОЛА  0,5 л "))
    with pytest.raises(DomainError, match="штрихкод"):
        await catalog.create_product(db, CLUB, 1, NewProduct("Другое", barcode="4600000000001"))
    await catalog.update_product(db, CLUB, 1, product.id, "purchase_price", "55,5")
    await catalog.update_product(db, CLUB, 1, product.id, "name", "Coca-Cola 0.5 л")
    await catalog.set_archived(db, CLUB, 1, product.id, True)
    await db.commit()
    assert (await catalog.list_products(db, CLUB))[1] == 0
    assert (await catalog.list_products(db, CLUB, "archive"))[1] == 1
    log = (await db.scalars(select(AuditLog).where(AuditLog.action == "product.update").order_by(AuditLog.id))).all()
    assert D(log[0].details["old"]) == 50 and log[0].details["new"] == "55.50"


async def test_search_is_literal_and_case_insensitive(db):
    await make(db, "Сок Яблоко 100%", 1)
    await make(db, "Ёжик мармелад", 1)
    assert (await catalog.list_products(db, CLUB, "search", "ябл сок"))[1] == 1
    assert (await catalog.list_products(db, CLUB, "search", "%"))[1] == 1  # не шаблон LIKE
    assert (await catalog.list_products(db, CLUB, "search", "ЕЖИК"))[1] == 1


async def test_bulk_create_reports_bad_lines(db):
    result = await catalog.bulk_create(db, CLUB, 1, "Кола; Напитки; 55; 24\nx\nМарс;;abc\nТвикс\nкола")
    assert result.created == ["Кола", "Твикс"] and len(result.errors) == 3


# ---------- движения ----------

async def test_stock_formula(db):
    p = await make(db)
    await stock.post_receipt(db, CLUB, 1, [Line(p.id, D(10), D(60))], "r1")
    await stock.post_sales(db, CLUB, 1, [Line(p.id, D(7))], "s1")
    await stock.post_writeoffs(db, CLUB, 1, [Line(p.id, D(2))], "damaged", "w1")
    await stock.set_balances(db, CLUB, 1, [Line(p.id, D(30))], "a1", comment="нашли 5")
    await db.commit()
    p = await fresh(db, p.id)
    assert p.current_stock == 30 and p.purchase_price == 60  # 24+10−7−2+5
    moves = (await db.scalars(select(StockMovement).order_by(StockMovement.id))).all()
    assert [(m.type, m.quantity, m.balance_after) for m in moves] == [
        ("initial", 24, 24), ("receipt", 10, 34), ("sale", -7, 27), ("writeoff", -2, 25), ("adjustment", 5, 30)]
    assert (await db.scalar(select(StockWriteoff))).total_cost == 120
    assert await stock.find_mismatches(db, CLUB) == []


async def test_repeated_operation_is_rejected(db):
    p = await make(db)
    for post in (lambda: stock.post_receipt(db, CLUB, 1, [Line(p.id, D(1))], "k"),
                 lambda: stock.post_writeoffs(db, CLUB, 1, [Line(p.id, D(1))], "other", "k"),
                 lambda: stock.post_sales(db, CLUB, 1, [Line(p.id, D(1))], "k")):
        await post()
        with pytest.raises(AlreadyDone):
            await post()
    assert (await fresh(db, p.id)).current_stock == 23


async def test_concurrent_operations_do_not_lose_updates(db, sessions):
    p = await make(db, qty=0)

    async def receipt(key):
        async with sessions() as s:
            try:
                await stock.post_receipt(s, CLUB, 1, [Line(p.id, D(1))], key)
                await s.commit()
                return 1
            except AlreadyDone:
                return 0

    done = await asyncio.gather(*(receipt(f"k{i % 10}") for i in range(20)))  # каждый ключ — дважды
    assert sum(done) == 10 and (await fresh(db, p.id)).current_stock == 10


async def test_reversal_keeps_history(db):
    p = await make(db)
    receipt = await stock.post_receipt(db, CLUB, 1, [Line(p.id, D(10))], "r")
    row = (await stock.post_writeoffs(db, CLUB, 1, [Line(p.id, D(4))], "expired", "w"))[0]
    await stock.reverse_receipt(db, CLUB, 1, receipt.id)
    await stock.reverse_writeoff(db, CLUB, 1, row.id)
    await db.commit()
    assert (await fresh(db, p.id)).current_stock == 24 and row.reversed_at
    assert await db.scalar(select(func.count()).select_from(StockMovement)) == 5
    with pytest.raises(AlreadyDone):
        await stock.reverse_receipt(db, CLUB, 1, receipt.id)


@pytest.mark.parametrize("sql", [
    "UPDATE stock_movements SET quantity = 1", "DELETE FROM stock_movements", "DELETE FROM audit_logs",
    "DELETE FROM stock_writeoffs", "DELETE FROM inventory_sessions", "DELETE FROM inventory_items"])
async def test_database_forbids_erasing_history(db, sql):
    p = await make(db)
    await stock.post_writeoffs(db, CLUB, 1, [Line(p.id, D(1))], "other", "w")
    await inventory.start(db, CLUB, 1)
    await db.commit()
    with pytest.raises(DBAPIError, match="История неизменяема"):
        await db.execute(text(sql))
    await db.rollback()


async def test_clubs_are_isolated(db):
    mine = await make(db)
    db.add(Club(id=77, name="Второй клуб"))
    await db.flush()
    other = await catalog.create_product(db, 77, None, NewProduct("Кола 0.5 л", initial_stock=D(5)))
    await db.commit()
    mine_id, other_id = mine.id, other.id
    for call in (catalog.get_product(db, CLUB, other_id),
                 stock.post_receipt(db, CLUB, 1, [Line(other_id, D(1))], "x"),
                 stock.post_sales(db, 77, 1, [Line(mine_id, D(1))], "x")):
        with pytest.raises(DomainError):
            await call
        await db.rollback()
    with pytest.raises(IntegrityError):  # и на уровне внешних ключей
        db.add(StockMovement(club_id=CLUB, product_id=other_id, type="sale", quantity=1, balance_after=1))
        await db.flush()
    await db.rollback()


# ---------- инвентаризация ----------

async def test_inventory_shortage_surplus_match(db):
    a, b, c, d = [await make(db, n, 10, "50") for n in ("Товар А", "Товар Б", "Товар В", "Товар Г")]
    row = await inventory.start(db, CLUB, 1)
    for product, fact in ((a, 7), (b, 12), (c, 10)):
        await inventory.record(db, CLUB, 1, (await item_of(db, row.id, product)).id, D(fact))
    await inventory.complete(db, CLUB, 1, row.id)
    await db.commit()
    r = await inventory.result(db, CLUB, row.id)
    assert (r.matched, len(r.shortages), len(r.surpluses), r.not_counted) == (1, 1, 1, 1)
    assert (r.shortage_qty, r.shortage_cost, r.surplus_qty, r.surplus_cost) == (3, 150, 2, 100)
    assert round(r.percent, 1) == D("66.7")
    assert [(await fresh(db, p.id)).current_stock for p in (a, b, c, d)] == [7, 12, 10, 10]
    assert (await fresh(db, a.id)).last_actual_qty == 7 and (await fresh(db, d.id)).last_actual_qty is None
    assert any("Продажи" in w for w in r.warnings)
    with pytest.raises(AlreadyDone):
        await inventory.complete(db, CLUB, 1, row.id)


async def test_snapshot_survives_later_operations(db):
    """Операции после пересчёта не меняют результат, но сохраняются в итоговом остатке."""
    p = await make(db, qty=20)
    row = await inventory.start(db, CLUB, 1)
    item = await item_of(db, row.id, p)
    await inventory.record(db, CLUB, 1, item.id, D(18))
    await stock.post_receipt(db, CLUB, 1, [Line(p.id, D(10), D(99))], "r")
    await stock.post_writeoffs(db, CLUB, 1, [Line(p.id, D(1))], "damaged", "w")
    await catalog.update_product(db, CLUB, 1, p.id, "name", "Новое имя")
    await inventory.complete(db, CLUB, 1, row.id)
    r = await inventory.result(db, CLUB, row.id)
    assert (r.items[0].expected_qty, r.items[0].difference, r.shortage_cost) == (20, -2, 100)
    assert r.items[0].product_name == "Кола 0.5 л"
    assert (await fresh(db, p.id)).current_stock == 27  # 18 + 10 − 1


async def test_receipt_before_count_is_not_a_surplus(db):
    p = await make(db, qty=20)
    row = await inventory.start(db, CLUB, 1)
    await stock.post_receipt(db, CLUB, 1, [Line(p.id, D(10))], "r")
    item = await inventory.record(db, CLUB, 1, (await item_of(db, row.id, p)).id, D(29))
    assert (item.expected_qty, item.base_qty, item.difference) == (20, 30, -1)
    await inventory.complete(db, CLUB, 1, row.id)
    assert (await fresh(db, p.id)).current_stock == 29


@pytest.mark.parametrize("sale_first", [True, False])
async def test_sales_entered_during_inventory(db, sale_first):
    """Продажи за период дают одинаковый итог, внесены они до или после пересчёта позиции."""
    p = await make(db, qty=20)
    row = await inventory.start(db, CLUB, 1)
    item = await item_of(db, row.id, p)

    async def sale():
        await stock.post_sales(db, CLUB, 1, [Line(p.id, D(5))], "s")

    if sale_first:
        await sale()
    await inventory.record(db, CLUB, 1, item.id, D(13))
    if not sale_first:
        await sale()
    await inventory.complete(db, CLUB, 1, row.id)
    r = await inventory.result(db, CLUB, row.id)
    assert r.items[0].difference == -2 and r.inventory.sales_recorded == 5
    assert not any("Продажи" in w for w in r.warnings)
    assert (await fresh(db, p.id)).current_stock == 13
    assert await stock.find_mismatches(db, CLUB) == []


async def test_reversal_during_and_after_inventory(db):
    p = await make(db, qty=20)
    receipt = await stock.post_receipt(db, CLUB, 1, [Line(p.id, D(10))], "ошибочное")
    row = await inventory.start(db, CLUB, 1)
    await inventory.record(db, CLUB, 1, (await item_of(db, row.id, p)).id, D(20))
    late = await stock.post_receipt(db, CLUB, 1, [Line(p.id, D(3))], "позднее")
    await stock.reverse_receipt(db, CLUB, 1, receipt.id)  # входило в базу сравнения → база сдвигается
    await stock.reverse_receipt(db, CLUB, 1, late.id)  # проведено после пересчёта → базу не трогает
    await inventory.complete(db, CLUB, 1, row.id)
    assert (await inventory.result(db, CLUB, row.id)).matched == 1
    assert (await fresh(db, p.id)).current_stock == 20


async def test_reversal_refused_when_stock_was_confirmed(db):
    p = await make(db, qty=20)
    receipt = await stock.post_receipt(db, CLUB, 1, [Line(p.id, D(10))], "r")
    row = await inventory.start(db, CLUB, 1)
    await inventory.record(db, CLUB, 1, (await item_of(db, row.id, p)).id, D(20))
    await inventory.complete(db, CLUB, 1, row.id)
    with pytest.raises(DomainError, match="подтверждён инвентаризацией"):
        await stock.reverse_receipt(db, CLUB, 1, receipt.id)


async def test_cancel_changes_nothing(db):
    p = await make(db)
    row = await inventory.start(db, CLUB, 1)
    item = await item_of(db, row.id, p)
    await inventory.record(db, CLUB, 1, item.id, D(1))
    await inventory.cancel(db, CLUB, 1, row.id)
    await db.commit()
    assert (await fresh(db, p.id)).current_stock == 24
    assert (await inventory.result(db, CLUB, row.id)).items[0].actual_qty == 1
    with pytest.raises(AlreadyDone):
        await inventory.record(db, CLUB, 1, item.id, D(2))
    assert (await inventory.start(db, CLUB, 1)).number == 2


async def test_only_one_active_inventory(db, sessions):
    await make(db)

    async def begin():
        async with sessions() as s:
            try:
                await inventory.start(s, CLUB, 1)
                await s.commit()
                return 1
            except DomainError:
                return 0

    assert sum(await asyncio.gather(*(begin() for _ in range(5)))) == 1


async def test_partial_inventory_and_recount(db):
    a = await make(db, "Кола", category="Напитки")
    await make(db, "Марс", category="Снеки")
    category = await db.scalar(select(Category).where(Category.name == "Напитки"))
    row = await inventory.start(db, CLUB, 1, category.id)
    r = await inventory.result(db, CLUB, row.id)
    assert [i.product_name for i in r.items] == ["Кола"] and row.scope_name == "Напитки"
    item = await item_of(db, row.id, a)
    await inventory.record(db, CLUB, 1, item.id, D(1))
    assert (await inventory.record(db, CLUB, 1, item.id, D(24))).recounts == 1
    log = await db.scalar(select(AuditLog).where(AuditLog.action == "inventory.recount"))
    assert log.details["old"] == "1.000"


async def test_empty_inventory_cannot_start_or_finish(db):
    with pytest.raises(DomainError, match="Нет активных"):
        await inventory.start(db, CLUB, 1)
    await db.rollback()
    await make(db)
    row = await inventory.start(db, CLUB, 1)
    with pytest.raises(DomainError, match="ни одной позиции"):
        await inventory.complete(db, CLUB, 1, row.id)


# ---------- аналитика и демо-данные ----------

async def test_analytics(db):
    empty = await analytics.overview(db, CLUB)
    assert (empty.positions, empty.inventories, empty.shortage_total) == (0, 0, 0)
    a, b = await make(db, "Кола", 10, "50"), await make(db, "Марс", 10, "40")
    row = (await stock.post_writeoffs(db, CLUB, 1, [Line(a.id, D(2))], "expired", "w1"))[0]
    await stock.post_writeoffs(db, CLUB, 1, [Line(b.id, D(1))], "staff", "w2")
    await stock.reverse_writeoff(db, CLUB, 1, row.id)  # сторно не входит в статистику
    session = await inventory.start(db, CLUB, 1)
    await inventory.record(db, CLUB, 1, (await item_of(db, session.id, a)).id, D(8))
    await inventory.record(db, CLUB, 1, (await item_of(db, session.id, b)).id, D(10))
    await inventory.complete(db, CLUB, 1, session.id)
    await db.commit()
    o = await analytics.overview(db, CLUB)
    assert (o.stock_value, o.writeoffs_total, o.shortage_total, o.surplus_total, o.inventories) == (800, 40, 100, 40, 1)
    month = await analytics.month(db, CLUB, "Europe/Moscow")
    assert (month.shortage, month.writeoffs, month.inventories) == (100, 40, 1)
    assert (await analytics.month(db, CLUB, "Europe/Moscow", -1)).empty
    assert [tuple(r)[:4] for r in await analytics.top_losses(db, CLUB)] == [("Кола", "шт", 2, 100)]


def test_month_bounds_cross_year():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    now = datetime(2026, 1, 1, 0, 30, tzinfo=ZoneInfo("Asia/Yekaterinburg"))
    start, end, title = analytics.month_bounds("Asia/Yekaterinburg", -1, now)
    assert (start.year, start.month, end.year, end.month, title) == (2025, 12, 2026, 1, "декабрь 2025")


async def test_demo_catalog_and_guard(db, monkeypatch):
    from app import cli

    items = demo_products()
    assert len({p.name for p in items}) == len({p.barcode for p in items}) == 150
    monkeypatch.setattr(cli.get_settings(), "app_env", "production")
    with pytest.raises(SystemExit, match="production"):
        await cli.seed_demo(db, CLUB)
    monkeypatch.setattr(cli.get_settings(), "app_env", "test")
    assert "150" in await cli.seed_demo(db, CLUB)


async def test_bootstrap_is_idempotent(db, sessions):
    from app.bot.main import bootstrap
    from app.config import get_settings

    await bootstrap(sessions, get_settings())
    assert await db.scalar(select(func.count()).select_from(User)) == 1
    assert await db.scalar(select(func.count()).select_from(Club)) == 1
