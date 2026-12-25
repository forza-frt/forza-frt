"""Импорт каталога из Excel: разбор и предпросмотр отдельно от записи."""
import zipfile
from dataclasses import dataclass, field
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import DomainError
from app.services import audit, catalog
from app.services.catalog import NewProduct
from app.services.names import name_key
from app.services.numbers import parse_price, parse_quantity

MAX_ROWS = 5000
MAX_UNPACKED = 60 * 1024 * 1024

HEADERS = {
    "name": ("название", "наименование", "товар", "номенклатура"),
    "category": ("категория", "группа"),
    "barcode": ("штрихкод", "штрих-код", "ean", "баркод"),
    "unit": ("единица", "ед.", "ед", "ед. изм.", "единица измерения", "ед.изм."),
    "purchase_price": ("закупочная цена", "закупка", "цена закупки", "себестоимость"),
    "sale_price": ("цена продажи", "розничная цена", "цена"),
    "min_stock": ("минимальный остаток", "мин. остаток", "мин остаток"),
    "initial_stock": ("остаток", "расчётный остаток", "расчетный остаток", "количество", "кол-во", "начальный остаток"),
}
_ALIASES = {name_key(alias): key for key, aliases in HEADERS.items() for alias in aliases}


@dataclass
class ImportPlan:
    create: list[NewProduct] = field(default_factory=list)
    update: list[tuple[int, dict[str, str], str]] = field(default_factory=list)  # id, поля, название
    unchanged: int = 0
    errors: list[str] = field(default_factory=list)


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        value = int(value) if value.is_integer() else round(value, 3)
    return str(value).strip()


def read_rows(content: bytes) -> list[tuple[int, dict[str, str]]]:
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            if sum(info.file_size for info in archive.infolist()) > MAX_UNPACKED:
                raise DomainError("Файл слишком большой.")
        book = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except DomainError:
        raise
    except Exception as error:
        raise DomainError("Не удалось открыть файл. Нужен Excel в формате .xlsx.") from error
    columns: dict[int, str] = {}
    result = []
    for number, row in enumerate(book.worksheets[0].iter_rows(values_only=True), 1):
        values = [_cell(value) for value in row]
        if not columns:
            found = {i: _ALIASES[name_key(v)] for i, v in enumerate(values) if name_key(v) in _ALIASES}
            if "name" in found.values():
                columns = found
            elif number > 20:
                break
            continue
        data = {key: values[i] for i, key in columns.items() if i < len(values)}
        if any(data.values()):
            result.append((number, data))
        if len(result) > MAX_ROWS:
            raise DomainError(f"Больше {MAX_ROWS} строк — разделите файл.")
    if not columns:
        raise DomainError("Не найдена колонка «Название». Скачайте шаблон и заполните его.")
    return result


def _parse(data: dict[str, str]) -> NewProduct:
    unit = catalog.clean_unit(data.get("unit", ""))
    stock_text = data.get("initial_stock", "")
    return NewProduct(
        name=catalog.clean_name(data.get("name", ""), 160), category=data.get("category") or None,
        barcode=catalog.clean_barcode(data.get("barcode")), unit=unit,
        purchase_price=parse_price(data["purchase_price"]) if data.get("purchase_price") else None,
        sale_price=parse_price(data["sale_price"]) if data.get("sale_price") else None,
        min_stock=parse_quantity(data["min_stock"], unit) if data.get("min_stock") else Decimal(0),
        initial_stock=parse_quantity(stock_text, unit) if stock_text and not stock_text.startswith("-") else Decimal(0),
    )


async def plan(session: AsyncSession, club_id: int, content: bytes) -> ImportPlan:
    result = ImportPlan()
    existing = await catalog.all_products(session, club_id, include_archived=True)
    by_name = {p.name_key: p for p in existing}
    by_code = {p.barcode: p for p in existing if p.barcode}
    seen: set[str] = set()
    for number, data in read_rows(content):
        try:
            row = _parse(data)
            keys = {name_key(row.name)} | ({f"#{row.barcode}"} if row.barcode else set())
            if keys & seen:
                raise DomainError("повтор названия или штрихкода в файле")
            seen |= keys
            product = by_code.get(row.barcode) or by_name.get(name_key(row.name))
            if product is None:
                result.create.append(row)
                continue
            clash = by_name.get(name_key(row.name))
            if clash and clash.id != product.id:
                raise DomainError(f"штрихкод принадлежит другому товару — «{product.name}»")
            changes: dict[str, str] = {}
            if row.name != product.name:
                changes["name"] = row.name
            if row.barcode and row.barcode != product.barcode:
                changes["barcode"] = row.barcode
            if data.get("unit") and row.unit != product.unit:
                changes["unit"] = row.unit
            for key in ("purchase_price", "sale_price", "min_stock"):
                if data.get(key) and getattr(row, key) != getattr(product, key):
                    changes[key] = data[key]
            if row.category and (not product.category or name_key(row.category) != product.category.name_key):
                changes["category"] = row.category
            if changes:
                result.update.append((product.id, changes, product.name))
            else:
                result.unchanged += 1
        except DomainError as error:
            result.errors.append(f"Строка {number}: {error}")
    return result


async def apply(session: AsyncSession, club_id: int, user_id: int, data: ImportPlan) -> None:
    """Остаток из файла применяется только к новым товарам: у существующих он меняется лишь операциями."""
    for row in data.create:
        await catalog.create_product(session, club_id, user_id, row, source="import")
    for product_id, changes, _ in data.update:
        for key, value in changes.items():
            if key == "category":
                key, value = "category_id", str(
                    (await catalog.ensure_category(session, club_id, user_id, value)).id)
            await catalog.update_product(session, club_id, user_id, product_id, key, value)
    audit.log(session, club_id, user_id, "product.import", None, created=len(data.create),
              updated=len(data.update), errors=len(data.errors))
