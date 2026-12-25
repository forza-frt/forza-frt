"""Excel: отчёт инвентаризации, каталог, движения за период."""
from collections.abc import Iterable, Sequence
from datetime import datetime
from decimal import Decimal
from io import BytesIO
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    MOVEMENT_TYPES,
    SOURCES,
    WRITEOFF_REASONS,
    Club,
    Product,
    StockMovement,
    StockReceipt,
    StockWriteoff,
    User,
)
from app.reports.text import STATUS
from app.services.inventory import Result
from app.services.numbers import fmt_dt

HEAD = PatternFill("solid", fgColor="1F2937")
RED, GREEN = PatternFill("solid", fgColor="FDE2E1"), PatternFill("solid", fgColor="DDF3E4")
ITEM_STATUS = {"counted": "посчитано", "skipped": "пропущено", "pending": "не посчитано"}


def _put(sheet, row: int, column: int, value):
    cell = sheet.cell(row, column)
    if isinstance(value, Decimal):
        value = float(value)
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"  # «=...» в названии товара не должно стать формулой
    return cell


def _table(sheet, start: int, headers: Sequence[str], rows: Iterable[Sequence], widths: Sequence[int]) -> int:
    for column, (title, width) in enumerate(zip(headers, widths, strict=True), 1):
        cell = _put(sheet, start, column, title)
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), HEAD
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.column_dimensions[get_column_letter(column)].width = width
    row_number = start
    for row_number, row in enumerate(rows, start + 1):  # noqa: B007
        for column, value in enumerate(row, 1):
            _put(sheet, row_number, column, value)
    sheet.auto_filter.ref = f"A{start}:{get_column_letter(len(headers))}{max(row_number, start)}"
    return row_number


def _save(book: Workbook) -> bytes:
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def _local(value: datetime, tz: str) -> datetime:
    return value.astimezone(ZoneInfo(tz)).replace(tzinfo=None, microsecond=0)


def inventory_report(r: Result) -> bytes:
    book = Workbook()
    summary = book.active
    summary.title = "Итоги"
    inv = r.inventory
    pairs = [
        ("Клуб", r.club_name), ("Инвентаризация", f"№{inv.number}"), ("Статус", STATUS[inv.status][2:]),
        ("Охват", inv.scope_name or "Полный пересчёт"), ("Начата", fmt_dt(inv.started_at, r.timezone)),
        ("Закрыта", fmt_dt(inv.closed_at, r.timezone)), ("Провёл", r.started_by),
        ("Всего позиций", len(r.items)), ("Проверено", len(r.counted)), ("Не посчитано", r.not_counted),
        ("Совпадений", r.matched), ("Позиций с недостачей", len(r.shortages)), ("Недостача, ед.", r.shortage_qty),
        (f"Недостача, {r.currency}", r.shortage_cost), ("Позиций с излишком", len(r.surpluses)),
        ("Излишки, ед.", r.surplus_qty), (f"Излишки, {r.currency}", r.surplus_cost),
        ("Позиций с расхождением, %", round(r.percent, 1)), ("Комментарий", inv.comment or ""),
        *(("Внимание", note) for note in r.warnings),
    ]
    for row, (label, value) in enumerate(pairs, 1):
        _put(summary, row, 1, label).font = Font(bold=True)
        _put(summary, row, 2, value).alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
    summary.column_dimensions["A"].width, summary.column_dimensions["B"].width = 30, 70

    sheet = book.create_sheet("Товары")
    headers = ["№", "Категория", "Товар", "Ед.", "Расчётный на старте", "Операции до пересчёта",
               "Расчётный при пересчёте", "Фактический", "Разница", f"Закупка, {r.currency}",
               f"Разница, {r.currency}", "Статус", "Посчитано"]
    rows = [
        (i.position, i.category_name, i.product_name, i.unit, i.expected_qty,
         i.base_qty - i.expected_qty if i.base_qty is not None else None, i.base_qty, i.actual_qty, i.difference,
         i.unit_cost, i.difference_cost if i.status == "counted" and i.unit_cost is not None else None,
         ITEM_STATUS[i.status], _local(i.counted_at, r.timezone) if i.counted_at else None)
        for i in r.items
    ]
    _table(sheet, 1, headers, rows, [6, 20, 38, 7, 13, 13, 13, 13, 11, 12, 13, 14, 19])
    for row, item in enumerate(r.items, 2):
        if item.difference:
            for column in range(1, len(headers) + 1):
                sheet.cell(row, column).fill = RED if item.difference < 0 else GREEN
    sheet.freeze_panes = "D2"
    return _save(book)


CATALOG_HEADERS = ["Название", "Категория", "Штрихкод", "Ед.", "Закупочная цена", "Цена продажи", "Мин. остаток",
                   "Остаток"]


def catalog(products: Sequence[Product], tz: str) -> bytes:
    """Первые колонки совпадают с шаблоном импорта — файл можно поправить и загрузить обратно."""
    book = Workbook()
    sheet = book.active
    sheet.title = "Товары"
    rows = [
        (p.name, p.category.name if p.category else "", p.barcode or "", p.unit, p.purchase_price, p.sale_price,
         p.min_stock, p.current_stock, p.last_actual_qty,
         _local(p.last_actual_at, tz) if p.last_actual_at else None,
         p.current_stock * p.purchase_price if p.purchase_price is not None else None,
         "активен" if p.is_active else "архив")
        for p in products
    ]
    _table(sheet, 1, [*CATALOG_HEADERS, "Последний факт", "Дата пересчёта", "Стоимость остатка", "Статус"], rows,
           [38, 20, 18, 7, 12, 12, 11, 11, 12, 19, 13, 10])
    sheet.freeze_panes = "B2"
    _note(book)
    return _save(book)


def _note(book: Workbook) -> None:
    sheet = book.create_sheet("Пояснение")
    for row, text in enumerate((
        "«Остаток» — расчётный: начальный остаток + поступления − внесённые продажи − списания ± корректировки.",
        "Это не остаток официальной системы Colizeum: её данные автоматически не поступают.",
        "«Последний факт» — количество, подтверждённое физическим пересчётом.",
        "При импорте остаток из файла применяется только к новым товарам.",
    ), 1):
        _put(sheet, row, 1, text)
    sheet.column_dimensions["A"].width = 110


def template() -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Товары"
    _table(sheet, 1, CATALOG_HEADERS, [
        ("Coca-Cola 0.5 л", "Напитки", "5449000000996", "шт", 55, 120, 12, 24),
        ("Snickers 50 г", "Снеки", "", "шт", 38, 80, 10, 30),
    ], [38, 20, 18, 7, 16, 14, 13, 11])
    return _save(book)


async def period(session: AsyncSession, club: Club, start: datetime, end: datetime) -> bytes:
    """Движения, поступления и списания за период — по листу на каждый раздел."""
    tz = club.timezone
    users = {u.id: u.full_name or str(u.telegram_id)
             for u in await session.scalars(select(User).where(User.club_id == club.id))}
    book = Workbook()
    sheet = book.active
    sheet.title = "Движения"
    moves = await session.execute(
        select(StockMovement, Product.name, Product.unit).join(Product, Product.id == StockMovement.product_id)
        .where(StockMovement.club_id == club.id, StockMovement.created_at >= start, StockMovement.created_at < end)
        .order_by(StockMovement.id))
    _table(sheet, 1, ["Дата", "Товар", "Операция", "Количество", "Ед.", "Остаток после", "Источник", "Кто",
                      "Комментарий"],
           ((_local(m.created_at, tz), name, MOVEMENT_TYPES[m.type], m.quantity, unit, m.balance_after,
             SOURCES.get(m.source, m.source), users.get(m.user_id, ""), m.comment or "") for m, name, unit in moves),
           [19, 38, 18, 12, 7, 13, 18, 20, 44])
    sheet = book.create_sheet("Поступления")
    receipts = await session.scalars(select(StockReceipt).where(
        StockReceipt.club_id == club.id, StockReceipt.created_at >= start, StockReceipt.created_at < end)
        .order_by(StockReceipt.id))
    _table(sheet, 1, ["№", "Дата", "Товар", "Количество", "Ед.", "Закупка", "Сумма", "Кто", "Комментарий", "Статус"],
           ((r.id, _local(r.created_at, tz), i.product_name, i.quantity, i.unit, i.purchase_price, i.total_cost,
             users.get(r.user_id, ""), r.comment or "", "сторно" if r.reversed_at else "проведено")
            for r in receipts for i in r.items), [8, 19, 38, 12, 7, 12, 12, 20, 34, 12])
    sheet = book.create_sheet("Списания")
    writeoffs = await session.scalars(select(StockWriteoff).where(
        StockWriteoff.club_id == club.id, StockWriteoff.created_at >= start, StockWriteoff.created_at < end)
        .order_by(StockWriteoff.id))
    _table(sheet, 1, ["№", "Дата", "Товар", "Количество", "Ед.", "Причина", "Сумма", "Кто", "Комментарий", "Статус"],
           ((w.id, _local(w.created_at, tz), w.product_name, w.quantity, w.unit, WRITEOFF_REASONS[w.reason],
             w.total_cost, users.get(w.user_id, ""), w.comment or "", "сторно" if w.reversed_at else "проведено")
            for w in writeoffs), [8, 19, 38, 12, 7, 28, 12, 20, 34, 12])
    for sheet in book.worksheets:
        sheet.freeze_panes = "A2"
    return _save(book)
