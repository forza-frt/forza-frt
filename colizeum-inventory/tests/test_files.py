"""Excel, PDF, OCR, разбор текста, резервная копия."""
import asyncio
import os
from decimal import Decimal as D
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from sqlalchemy import func, select

from app.db.models import Attachment, Product, StockMovement, StockReceipt
from app.demo import demo_products
from app.errors import AlreadyDone, DomainError
from app.reports import excel, pdf, text
from app.services import backup, catalog, drafts, importer, inventory, ocr
from app.services.analytics import month_bounds
from app.services.catalog import NewProduct
from app.services.names import best_match
from app.services.parsing import detect_operation, find_date, parse_line, parse_lines, parse_message

CLUB = 1
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


@pytest.fixture
async def finished(db):
    """Инвентаризация на 150 позиций с недостачами, излишками и пропусками."""
    for item in demo_products():
        await catalog.create_product(db, CLUB, 1, item)
    evil = await catalog.create_product(db, CLUB, 1, NewProduct("=1+1 <b>&", initial_stock=D(3)))
    row = await inventory.start(db, CLUB, 1)
    for item in (await inventory.result(db, CLUB, row.id)).items:
        if item.position % 10 == 0:
            await inventory.skip(db, CLUB, item.id)
        else:
            fact = item.expected_qty + (-3 if item.position % 7 == 0 else 2 if item.position % 11 == 0 else 0)
            await inventory.record(db, CLUB, 1, item.id, fact if item.product_id != evil.id else D(1))
    await inventory.set_comment(db, CLUB, 1, row.id, "Холодильник №2 <не считали>")
    await inventory.complete(db, CLUB, 1, row.id)
    await db.commit()
    return await inventory.result(db, CLUB, row.id)


def sheet_rows(content: bytes, name: str):
    return list(load_workbook(BytesIO(content))[name].iter_rows(values_only=True))


async def test_reports(finished):
    r = finished
    message = text.inventory_report(r)
    assert "Инвентаризация №1" in message and "&lt;не считали&gt;" in message
    content = excel.inventory_report(r)
    rows = sheet_rows(content, "Товары")
    assert len(rows) == 152
    shortage = -sum(row[10] for row in rows[1:] if row[10] and row[10] < 0)
    assert D(str(round(shortage, 2))) == r.shortage_cost > 0
    cells = load_workbook(BytesIO(content))["Товары"]
    assert all(cell.data_type != "f" for row in cells.iter_rows() for cell in row)  # «=1+1» не формула
    assert ("Комментарий", "Холодильник №2 <не считали>") in sheet_rows(content, "Итоги")
    document = pdf.inventory_report(r)
    if os.environ.get("KEEP_FILES"):
        for name, data in (("report.pdf", document), ("report.xlsx", content)):
            await asyncio.to_thread(lambda n=name, d=data: open(f"{os.environ['KEEP_FILES']}/{n}", "wb").write(d))
    reader = PdfReader(BytesIO(document))
    full = "\n".join(page.extract_text() for page in reader.pages)
    assert len(reader.pages) > 2
    for expected in ("Инвентаризация №1", "Комментарий администратора", "=1+1 <b>&", "стоимость недостачи"):
        assert expected in full


async def test_export_import_round_trip(db, finished):
    content = excel.catalog(await catalog.all_products(db, CLUB), "Europe/Moscow")
    plan = await importer.plan(db, CLUB, content)
    assert (len(plan.create), len(plan.update), plan.unchanged, plan.errors) == (0, 0, 151, [])


async def test_import(db):
    await catalog.create_product(db, CLUB, 1, NewProduct("Кола", initial_stock=D(5), purchase_price=D(10)))
    book = Workbook()
    for row in (["Прайс клуба"], ["Наименование", "Категория", "Закупочная цена", "Остаток", "Штрихкод"],
                ["кола", "Напитки", 12.5, 99, 4600000000001], ["Марс", "Снеки", "38,20", 7, None],
                ["Твикс", None, "дорого", 1, None], ["МАРС", None, None, None, None], [None, None, None, None, None]):
        book.active.append(row)
    buffer = BytesIO()
    book.save(buffer)
    plan = await importer.plan(db, CLUB, buffer.getvalue())
    assert (len(plan.create), len(plan.update), len(plan.errors)) == (1, 1, 2)
    await importer.apply(db, CLUB, 1, plan)
    await db.commit()
    cola, mars = (await db.scalars(select(Product).order_by(Product.id))).all()
    assert (cola.current_stock, cola.purchase_price, cola.barcode) == (5, D("12.50"), "4600000000001")
    assert (mars.current_stock, mars.purchase_price) == (7, D("38.20"))
    for bad in (b"not excel", excel.template()[:100]):
        with pytest.raises(DomainError):
            await importer.plan(db, CLUB, bad)


async def test_period_report(db, finished, admin):
    start, end, _ = month_bounds("Europe/Moscow")
    content = await excel.period(db, admin.club, start, end)
    assert len(sheet_rows(content, "Движения")) == 1 + await db.scalar(select(func.count()).select_from(StockMovement))


@pytest.mark.parametrize("line,name,qty,price", [
    ("Coca-Cola 0.5 л 24 шт x 45,00 = 1080,00", "Coca-Cola 0.5 л", 24, 45),
    ("1. Snickers 50г 10 38.50 385.00", "Snickers 50г", 10, D("38.5")),
    ("Red Bull 0,25 л — 12", "Red Bull 0,25 л", 12, None),
    ("Чипсы Lay's 80 г | 5 шт | 70 руб", "Чипсы Lay's 80 г", 5, 70),
    ("Пицца Маргарита 120р", "Пицца Маргарита", None, 120),
    ("24 Coca-Cola 0.5 л", "Coca-Cola 0.5 л", 24, None),
    ("Sprite 0.5 24 45.00 1080.00", "Sprite 0.5", 24, 45),
    ("Сок Rich 1 л 45.00 x 2", "Сок Rich 1 л", 2, 45),
    ("7UP 0.33 л 6", "7UP 0.33 л", 6, None),
])
def test_parse_line(line, name, qty, price):
    row = parse_line(line)
    assert (row.name, row.quantity, row.price) == (name, qty, price)


def test_parse_receipt_and_message():
    rows = parse_lines(["ООО Ромашка ИНН 7701234567", "Товарный чек 12", "Coca-Cola 0.5 л", "2 x 45.00 = 90.00",
                        "ИТОГО 90.00"])
    assert [(r.name, r.quantity, r.price) for r in rows] == [("Coca-Cola 0.5 л", 2, 45)]
    message = "Привезли сегодня: кола 0,5 — 24, сникерс 10 шт и твикс 5"
    assert detect_operation(message) == "receipt"
    assert [(r.name, r.quantity) for r in parse_message(message)] == [("кола 0,5", 24), ("сникерс", 10), ("твикс", 5)]
    assert detect_operation("Списали 2 колы, просрочка") == "writeoff" and detect_operation("Всем привет") is None
    assert find_date("Чек от 31.12.2025 14:20").isoformat() == "2025-12-31" and find_date("99.99.2025") is None


def test_matching():
    items = [(1, "Coca-Cola 0.5 л"), (2, "Coca-Cola 0.33 л"), (3, "Snickers 50 г"), (4, "Сок Rich Яблоко 1 л")]
    assert best_match("Кока-кола 0,5л", items) == (1, True)
    assert best_match("Соса-Соlа 0.33 л", items)[0] == 2  # кириллические двойники латиницы
    assert best_match("сникерс", items)[0] == 3
    assert best_match("кока кола", items)[1] is False  # объём неизвестен — нужно решение человека
    assert best_match("Шаурма", items) == (None, False)


def picture(lines, *, dark=False, size=34) -> bytes:
    font = ImageFont.truetype(FONT, size)
    image = Image.new("RGB", (1100, 90 + len(lines) * (size + 26)), "#15181d" if dark else "white")
    draw = ImageDraw.Draw(image)
    for row, cells in enumerate(lines):
        for x, cell in zip((40, 640, 860), cells, strict=False):
            draw.text((x, 40 + row * (size + 26)), cell, font=font, fill="#e8e8e8" if dark else "black")
    buffer = BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


REPORT = [("Отчёт от 05.12.2025", "", ""), ("Наименование", "Кол-во", "Цена"), ("Coca-Cola 0.5 л", "24", "55.00"),
          ("Snickers 50 г", "10", "38.00"), ("Сок Rich Яблоко 1 л", "7", "90.00"), ("ИТОГО", "41", "")]


@pytest.mark.parametrize("dark", [False, True])
async def test_ocr_to_confirmed_receipt(db, dark):
    for name in ("Coca-Cola 0.5 л", "Coca-Cola 0.33 л", "Snickers 50 г", "Сок Rich Яблоко 1 л"):
        await catalog.create_product(db, CLUB, 1, NewProduct(name))
    row = await drafts.create(db, CLUB, kind="photo", file_id="x")
    await drafts.recognize_rows(db, row, await ocr.recognize(picture(REPORT, dark=dark)))
    await db.commit()
    got = [(i["product_id"], i["qty"], i["price"]) for i in row.draft["rows"]]
    assert got == [(1, "24", "55.00"), (3, "10", "38.00"), (4, "7", "90.00")], row.raw_text
    assert row.draft["date"] == "2025-12-05"
    # До подтверждения учёт не изменился.
    assert await db.scalar(select(func.count()).select_from(StockMovement)) == 0
    assert await drafts.confirm(db, CLUB, 1, row.id, "receipt") == 3
    await db.commit()
    assert (await db.scalar(select(StockReceipt))).total_cost == 24 * 55 + 10 * 38 + 7 * 90
    with pytest.raises(AlreadyDone):
        await drafts.confirm(db, CLUB, 1, row.id, "receipt")


async def test_draft_with_problems_is_not_posted(db):
    await catalog.create_product(db, CLUB, 1, NewProduct("Кола"))
    row = await drafts.create(db, CLUB, kind="text")
    await drafts.recognize_rows(db, row, "Приход: кола 5, шаурма 3")
    with pytest.raises(DomainError, match="не выбран товар"):
        await drafts.confirm(db, CLUB, 1, row.id, "receipt")
    await drafts.edit_row(db, CLUB, row.id, 1, remove=True)
    await drafts.confirm(db, CLUB, 1, row.id, "receipt")
    assert (await db.scalar(select(Attachment))).status == "confirmed"


async def test_ocr_rejects_garbage():
    with pytest.raises(DomainError, match="изображение"):
        await ocr.recognize(b"garbage")


async def test_backup_restores(db, finished, engine):
    """Копия не просто создаётся, а восстанавливается в чистую базу с теми же данными."""
    content = await backup.dump(os.environ["DATABASE_URL"])
    assert content[:5] == b"PGDMP"
    url, env = engine.url, {**os.environ, "PGPASSWORD": engine.url.password}
    base = ["-h", url.host, "-p", str(url.port), "-U", url.username]

    async def tool(*args, data=None):
        process = await asyncio.create_subprocess_exec(
            *args, env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        out, _ = await process.communicate(data)
        assert process.returncode == 0
        return out.decode().strip()

    await tool("dropdb", *base, "--if-exists", "colizeum_restore_test")
    await tool("createdb", *base, "colizeum_restore_test")
    try:
        await tool("pg_restore", *base, "--no-owner", "-d", "colizeum_restore_test", data=content)
        query = "SELECT count(*), sum(quantity) FROM stock_movements"
        restored = await tool("psql", *base, "-d", "colizeum_restore_test", "-Atc", query)
        assert restored == await tool("psql", *base, "-d", url.database, "-Atc", query)
    finally:
        await tool("dropdb", *base, "colizeum_restore_test")
