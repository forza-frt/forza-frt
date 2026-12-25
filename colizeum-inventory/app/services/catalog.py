"""Каталог: товары, категории, поставщики. Физического удаления нет — только архив."""
import re
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Category, Product, Supplier
from app.errors import DomainError
from app.services import audit, stock
from app.services.names import name_key
from app.services.numbers import UNITS, parse_price, parse_quantity

NO_CATEGORY = "Без категории"


def clean_name(value: str, limit: int, what: str = "Название") -> str:
    name = " ".join(value.split())
    if len(name) < 2:
        raise DomainError(f"{what}: минимум 2 символа.")
    if len(name) > limit:
        raise DomainError(f"{what}: максимум {limit} символов.")
    return name


def clean_barcode(value: str | None) -> str | None:
    code = re.sub(r"\s", "", value or "")
    if not code or code == "-":
        return None
    if not re.fullmatch(r"[0-9A-Za-z\-]{4,64}", code):
        raise DomainError("Штрихкод: 4–64 символа, только цифры и латинские буквы.")
    return code


def clean_unit(value: str) -> str:
    unit = value.strip().lower().rstrip(".")
    unit = {"штук": "шт", "штука": "шт", "уп": "упак", "упаковка": "упак", "бутылка": "бут", "": "шт"}.get(unit, unit)
    if unit not in UNITS:
        raise DomainError(f"Единица измерения «{value}» не поддерживается. Доступно: {', '.join(UNITS)}.")
    return unit


# ---------- категории и поставщики ----------

async def categories(session: AsyncSession, club_id: int, *, include_archived: bool = False) -> list[Category]:
    query = select(Category).where(Category.club_id == club_id).order_by(Category.sort_order, Category.name)
    if not include_archived:
        query = query.where(Category.is_active)
    return list(await session.scalars(query))


async def get_category(session: AsyncSession, club_id: int, category_id: int) -> Category:
    row = await session.scalar(select(Category).where(Category.club_id == club_id, Category.id == category_id))
    if row is None:
        raise DomainError("Категория не найдена.")
    return row


async def ensure_category(session: AsyncSession, club_id: int, user_id: int | None, name: str) -> Category:
    name = clean_name(name, 80, "Категория")
    row = await session.scalar(
        select(Category).where(Category.club_id == club_id, Category.name_key == name_key(name))
    )
    if row is None:
        last = await session.scalar(select(func.max(Category.sort_order)).where(Category.club_id == club_id))
        row = Category(club_id=club_id, name=name, name_key=name_key(name), sort_order=(last or 0) + 1)
        session.add(row)
        await session.flush()
        audit.log(session, club_id, user_id, "category.create", row.id, name=name)
    elif not row.is_active:
        row.is_active = True
    return row


async def rename_category(session: AsyncSession, club_id: int, user_id: int, category_id: int, name: str) -> Category:
    row = await get_category(session, club_id, category_id)
    name = clean_name(name, 80, "Категория")
    clash = await session.scalar(select(Category.id).where(
        Category.club_id == club_id, Category.name_key == name_key(name), Category.id != row.id))
    if clash:
        raise DomainError("Категория с таким названием уже есть.")
    audit.log(session, club_id, user_id, "category.update", row.id, old=row.name, new=name)
    row.name, row.name_key = name, name_key(name)
    return row


async def move_category_up(session: AsyncSession, club_id: int, category_id: int) -> None:
    """Порядок категорий = порядок обхода при пересчёте."""
    rows = await categories(session, club_id)
    index = next((i for i, c in enumerate(rows) if c.id == category_id), 0)
    if index > 0:
        rows[index - 1], rows[index] = rows[index], rows[index - 1]
    for order, row in enumerate(rows, 1):
        row.sort_order = order


async def archive_category(session: AsyncSession, club_id: int, user_id: int, category_id: int) -> None:
    row = await get_category(session, club_id, category_id)
    used = await session.scalar(select(func.count()).select_from(Product).where(
        Product.club_id == club_id, Product.category_id == category_id, Product.is_active))
    if used:
        raise DomainError(f"В категории ещё {used} товаров. Сначала перенесите их в другую категорию.")
    row.is_active = False
    audit.log(session, club_id, user_id, "category.update", row.id, name=row.name, archived=True)


async def suppliers(session: AsyncSession, club_id: int) -> list[Supplier]:
    return list(await session.scalars(
        select(Supplier).where(Supplier.club_id == club_id, Supplier.is_active).order_by(Supplier.name)))


async def ensure_supplier(session: AsyncSession, club_id: int, user_id: int, name: str) -> Supplier:
    name = clean_name(name, 120, "Поставщик")
    row = await session.scalar(
        select(Supplier).where(Supplier.club_id == club_id, Supplier.name_key == name_key(name)))
    if row is None:
        row = Supplier(club_id=club_id, name=name, name_key=name_key(name))
        session.add(row)
        await session.flush()
        audit.log(session, club_id, user_id, "supplier.create", row.id, name=name)
    return row


# ---------- товары ----------

async def get_product(session: AsyncSession, club_id: int, product_id: int) -> Product:
    row = await session.scalar(select(Product).where(Product.club_id == club_id, Product.id == product_id))
    if row is None:
        raise DomainError("Товар не найден.")
    return row


async def check_unique(session: AsyncSession, club_id: int, *, name: str | None = None,
                        barcode: str | None = None, exclude: int = 0) -> None:
    if name is not None:
        row = await session.scalar(select(Product).where(
            Product.club_id == club_id, Product.name_key == name_key(name), Product.id != exclude))
        if row:
            where = "" if row.is_active else " в архиве — его можно восстановить"
            raise DomainError(f"Товар «{row.name}» уже есть{where}.")
    if barcode is not None:
        row = await session.scalar(select(Product).where(
            Product.club_id == club_id, Product.barcode == barcode, Product.id != exclude))
        if row:
            raise DomainError(f"Этот штрихкод уже у товара «{row.name}».")


@dataclass
class NewProduct:
    name: str
    category: str | None = None
    barcode: str | None = None
    unit: str = "шт"
    purchase_price: Decimal | None = None
    sale_price: Decimal | None = None
    min_stock: Decimal = Decimal(0)
    initial_stock: Decimal = Decimal(0)


async def create_product(session: AsyncSession, club_id: int, user_id: int | None, data: NewProduct,
                         source: str = "manual") -> Product:
    name, barcode = clean_name(data.name, 160), clean_barcode(data.barcode)
    await check_unique(session, club_id, name=name, barcode=barcode)
    category = await ensure_category(session, club_id, user_id, data.category) if data.category else None
    product = Product(
        club_id=club_id, name=name, name_key=name_key(name), barcode=barcode, unit=clean_unit(data.unit),
        category_id=category.id if category else None, purchase_price=data.purchase_price,
        sale_price=data.sale_price, min_stock=data.min_stock, current_stock=Decimal(0),
    )
    session.add(product)
    await session.flush()
    audit.log(session, club_id, user_id, "product.create", product.id, name=name)
    if data.initial_stock:
        await stock.move(session, product, "initial", data.initial_stock, source=source, user_id=user_id)
    await session.refresh(product, ["category"])
    return product


FIELDS = {
    "name": "Название",
    "category_id": "Категория",
    "barcode": "Штрихкод",
    "unit": "Единица",
    "purchase_price": "Закупочная цена",
    "sale_price": "Цена продажи",
    "min_stock": "Мин. остаток",
}


async def update_product(session: AsyncSession, club_id: int, user_id: int, product_id: int,
                         field_name: str, value: str) -> Product:
    """value — текст пользователя; «-» очищает необязательное поле."""
    product = await get_product(session, club_id, product_id)
    empty = value.strip() in ("-", "—", "")
    if field_name == "name":
        new = clean_name(value, 160)
        await check_unique(session, club_id, name=new, exclude=product.id)
        product.name_key = name_key(new)
    elif field_name == "category_id":
        new = None if empty or value == "0" else (await get_category(session, club_id, int(value))).id
    elif field_name == "barcode":
        new = clean_barcode(value)
        await check_unique(session, club_id, barcode=new, exclude=product.id)
    elif field_name == "unit":
        new = clean_unit(value)
    elif field_name in ("purchase_price", "sale_price"):
        new = None if empty else parse_price(value)
    elif field_name == "min_stock":
        new = Decimal(0) if empty else parse_quantity(value, product.unit)
    else:
        raise DomainError("Неизвестное поле.")
    old = getattr(product, field_name)
    if old != new:
        setattr(product, field_name, new)
        audit.log(session, club_id, user_id, "product.update", product.id, name=product.name,
                  field=FIELDS[field_name], old=old, new=new)
        await session.flush()
        await session.refresh(product, ["category"])
    return product


async def set_archived(session: AsyncSession, club_id: int, user_id: int, product_id: int, archived: bool) -> Product:
    product = await get_product(session, club_id, product_id)
    if product.is_active == archived:
        product.is_active = not archived
        audit.log(session, club_id, user_id, "product.archive" if archived else "product.restore",
                  product.id, name=product.name)
    return product


def _filters(club_id: int, kind: str, value: int | str | None):
    conditions = [Product.club_id == club_id, Product.is_active == (kind != "archive")]
    if kind == "category":
        conditions.append(Product.category_id == value if value else Product.category_id.is_(None))
    elif kind == "low":
        conditions += [Product.min_stock > 0, Product.current_stock <= Product.min_stock]
    elif kind == "noprice":
        conditions.append(Product.purchase_price.is_(None))
    elif kind == "search":
        text = str(value)
        words = [
            Product.name_key.contains(word, autoescape=True) for word in name_key(text).split()
        ]
        conditions.append(or_(Product.barcode == text.strip(), *([_all(words)] if words else [])))
    return conditions


def _all(conditions):
    return and_(*conditions)


async def list_products(session: AsyncSession, club_id: int, kind: str = "all", value: int | str | None = None,
                        *, page: int = 0, size: int = 8) -> tuple[list[Product], int]:
    where = _filters(club_id, kind, value)
    total = await session.scalar(select(func.count()).select_from(Product).where(*where)) or 0
    rows = await session.scalars(
        select(Product).where(*where).order_by(Product.name_key).offset(page * size).limit(size))
    return list(rows), total


async def all_products(session: AsyncSession, club_id: int, *, include_archived: bool = False) -> list[Product]:
    query = (
        select(Product).outerjoin(Category, Category.id == Product.category_id)
        .where(Product.club_id == club_id)
        .order_by(Category.sort_order.nulls_last(), Category.name, Product.name_key)
    )
    if not include_archived:
        query = query.where(Product.is_active)
    return list(await session.scalars(query))


# ---------- массовое добавление текстом ----------

@dataclass
class BulkResult:
    created: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


async def bulk_create(session: AsyncSession, club_id: int, user_id: int, text: str) -> BulkResult:
    """Строка: Название; Категория; Закупочная цена; Остаток. Обязательно только название."""
    result = BulkResult()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) > 300:
        raise DomainError("Не больше 300 строк за раз. Для больших списков используйте импорт Excel.")
    for number, line in enumerate(lines, 1):
        parts = [part.strip() for part in line.split(";")] + [""] * 3
        try:
            product = await create_product(session, club_id, user_id, NewProduct(
                name=parts[0], category=parts[1] or None,
                purchase_price=parse_price(parts[2]) if parts[2] else None,
                initial_stock=parse_quantity(parts[3]) if parts[3] else Decimal(0),
            ))
            result.created.append(product.name)
        except DomainError as error:
            result.errors.append(f"Строка {number}: {error}")
    return result
