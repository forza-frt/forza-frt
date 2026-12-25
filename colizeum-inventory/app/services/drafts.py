"""Черновики операций из фото и сообщений. Учёт меняется только в confirm()."""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.db.models import Attachment, utcnow
from app.errors import AlreadyDone, DomainError
from app.services import audit, catalog, stock
from app.services.names import best_match
from app.services.numbers import MAX_PRICE, MAX_QTY
from app.services.parsing import ParsedRow, detect_operation, find_date, parse_lines, parse_message
from app.services.stock import Line

OPERATIONS = {
    "receipt": "📥 Поступление",
    "writeoff": "🗑 Списание",
    "sale": "🛒 Продажи",
    "balance": "⚖️ Расчётные остатки",
}
MAX_DRAFT_ROWS = 60


async def create(session: AsyncSession, club_id: int, *, kind: str, user_id: int | None = None,
                 file_id: str | None = None, text: str | None = None, sender: str | None = None) -> Attachment:
    row = Attachment(club_id=club_id, kind=kind, file_id=file_id, raw_text=text, user_id=user_id,
                     sender_name=(sender or "")[:255] or None)
    session.add(row)
    await session.flush()
    return row


async def get(session: AsyncSession, club_id: int, draft_id: int, *, lock: bool = False) -> Attachment:
    query = select(Attachment).where(Attachment.club_id == club_id, Attachment.id == draft_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await session.scalar(query)
    if row is None:
        raise DomainError("Черновик не найден.")
    return row


async def get_open(session: AsyncSession, club_id: int, draft_id: int) -> Attachment:
    row = await get(session, club_id, draft_id, lock=True)
    if row.status == "confirmed":
        raise AlreadyDone("Этот черновик уже проведён.")
    if row.status == "rejected":
        raise AlreadyDone("Этот черновик отклонён.")
    return row


async def recognize_rows(session: AsyncSession, row: Attachment, text: str) -> None:
    """Заполняет черновик строками и подбирает товары каталога."""
    parsed = parse_message(text) if row.kind == "text" else parse_lines(text.splitlines())
    products = [(p.id, p.name) for p in await catalog.all_products(session, row.club_id)]
    found_date = find_date(text)
    row.raw_text = text
    row.draft = {
        "hint": detect_operation(text),
        "date": found_date.isoformat() if found_date else None,
        "rows": [_draft_row(item, products) for item in parsed[:MAX_DRAFT_ROWS]],
        "truncated": len(parsed) > MAX_DRAFT_ROWS,
    }
    row.status = "draft"


def _draft_row(item: ParsedRow, products: list[tuple[int, str]]) -> dict:
    product_id, sure = best_match(item.name, products)
    qty = item.quantity if item.quantity is not None and item.quantity <= MAX_QTY else None
    price = item.price if item.price is not None and item.price <= MAX_PRICE else None
    return {
        "raw": item.raw[:200], "name": item.name[:160], "product_id": product_id, "sure": sure,
        "qty": str(qty) if qty is not None else None,
        "price": str(price.quantize(Decimal("0.01"))) if price is not None else None,
    }


async def edit_row(session: AsyncSession, club_id: int, draft_id: int, index: int, **changes) -> Attachment:
    """changes: product_id / qty / price; remove=True убирает строку."""
    row = await get_open(session, club_id, draft_id)
    rows = (row.draft or {}).get("rows", [])
    if not 0 <= index < len(rows):
        raise DomainError("Строка не найдена.")
    if changes.pop("remove", False):
        rows.pop(index)
    else:
        rows[index].update({k: str(v) if isinstance(v, Decimal) else v for k, v in changes.items()})
        if "product_id" in changes:
            rows[index]["sure"] = True
    flag_modified(row, "draft")
    return row


async def lines(session: AsyncSession, row: Attachment) -> tuple[list[Line], list[str]]:
    """Строки, готовые к проведению, и описания проблемных строк."""
    ready, problems = [], []
    for number, item in enumerate((row.draft or {}).get("rows", []), 1):
        if not item["product_id"]:
            problems.append(f"{number}. не выбран товар")
        elif item["qty"] is None:
            problems.append(f"{number}. нет количества")
        else:
            ready.append(Line(item["product_id"], Decimal(item["qty"]),
                              Decimal(item["price"]) if item["price"] else None))
    return ready, problems


async def confirm(session: AsyncSession, club_id: int, user_id: int, draft_id: int, operation: str,
                  reason: str | None = None) -> int:
    """Проводит подтверждённые строки одной операцией. Возвращает число позиций."""
    row = await get_open(session, club_id, draft_id)
    ready, problems = await lines(session, row)
    if problems:
        raise DomainError("Исправьте или уберите строки: " + "; ".join(problems[:5]))
    for line in ready:
        product = await catalog.get_product(session, club_id, line.product_id)
        whole = line.quantity == line.quantity.to_integral_value()
        if not whole and product.unit not in ("кг", "л"):
            raise DomainError(f"«{product.name}»: количество должно быть целым.")
    source = "text" if row.kind == "text" else "ocr"
    key, comment = f"draft:{row.id}", f"Черновик №{row.id}"
    if row.draft.get("date"):
        comment += f", дата в документе {row.draft['date']}"
    if operation == "receipt":
        await stock.post_receipt(session, club_id, user_id, ready, key, comment=comment, source=source)
    elif operation == "writeoff":
        await stock.post_writeoffs(session, club_id, user_id, ready, reason or "", key, comment=comment,
                                   source=source)
    elif operation == "sale":
        await stock.post_sales(session, club_id, user_id, ready, key, comment=comment, source=source)
    elif operation == "balance":
        await stock.set_balances(session, club_id, user_id, ready, key, comment=comment, source=source)
    else:
        raise DomainError("Неизвестная операция.")
    row.status, row.operation, row.processed_at, row.user_id = "confirmed", operation, utcnow(), user_id
    return len(ready)


async def reject(session: AsyncSession, club_id: int, user_id: int, draft_id: int) -> None:
    row = await get_open(session, club_id, draft_id)
    row.status, row.processed_at, row.user_id = "rejected", utcnow(), user_id
    audit.log(session, club_id, user_id, "draft.reject", row.id)
