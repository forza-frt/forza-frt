"""Фото, скриншоты и сообщения → черновик → ручная проверка → операция."""
from decimal import Decimal
from io import BytesIO

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Dr, Nav
from app.bot.handlers.picker import TARGETS, Target, open_picker
from app.bot.handlers.products import P
from app.bot.ui import INPUT, PAGE, clip, cur, grid, h, kb, pager, pages, reset, short, show
from app.db.models import WRITEOFF_REASONS, Attachment, User
from app.errors import DomainError
from app.services import catalog, drafts, inventory, ocr
from app.services.catalog import NewProduct
from app.services.numbers import fmt_money, fmt_qty, parse_price, parse_quantity
from app.services.parsing import detect_operation, parse_message

router = Router(name="drafts")
IS_IMAGE = F.photo | F.document.mime_type.in_({"image/jpeg", "image/png", "image/webp", "image/bmp", "image/tiff"})


class D(StatesGroup):
    qty = State()
    price = State()


def image_id(message: Message) -> str:
    media = message.photo[-1] if message.photo else message.document
    if (media.file_size or 0) > 20 * 1024 * 1024:
        raise DomainError("Файл больше 20 МБ — Telegram не отдаёт такие файлы ботам. Отправьте как обычное фото.")
    return media.file_id


def sender_name(message: Message) -> str:
    """Автор исходного сообщения — для пересланных виден только тем, кому Telegram это разрешает."""
    origin = message.forward_origin
    if origin is not None:
        person, chat = getattr(origin, "sender_user", None), getattr(origin, "chat", None)
        return (person.full_name if person else getattr(origin, "sender_user_name", None)
                or getattr(chat, "title", None) or "")
    return message.from_user.full_name if message.from_user else ""


def looks_like_operation(text: str) -> bool:
    return bool(detect_operation(text) and parse_message(text))


# ---------- приём в личном чате ----------

@router.message(IS_IMAGE)
async def on_image(message: Message, state: FSMContext, session: AsyncSession, user: User):
    row = await drafts.create(session, user.club_id, kind="photo", user_id=user.id, file_id=image_id(message),
                              sender=sender_name(message))
    await session.commit()
    await reset(state)
    await process(message, state, session, user, row)


@router.message(StateFilter(None, P.search), INPUT, F.text.func(looks_like_operation))
@router.message(F.forward_origin, INPUT, F.text.func(looks_like_operation))
async def on_text(message: Message, state: FSMContext, session: AsyncSession, user: User):
    row = await drafts.create(session, user.club_id, kind="text", user_id=user.id, text=message.text,
                              sender=sender_name(message))
    await session.commit()
    await reset(state)
    await process(message, state, session, user, row)


async def process(event, state: FSMContext, session: AsyncSession, user: User, row: Attachment) -> None:
    """Распознавание выполняется один раз; дальше черновик живёт в БД."""
    if row.status == "new":
        text = row.raw_text or ""
        if row.kind == "photo":
            chat = event.message.chat if isinstance(event, CallbackQuery) else event.chat
            await event.bot.send_chat_action(chat.id, "typing")
            buffer = BytesIO()
            await event.bot.download(row.file_id, buffer)
            text = await ocr.recognize(buffer.getvalue())
        await drafts.recognize_rows(session, row, text)
        await session.commit()
    await view(event, state, session, user, row)


# ---------- проверка ----------

async def view(event, state: FSMContext, session: AsyncSession, user: User, row: Attachment, page: int = 0,
               note: str = "") -> None:
    await state.set_state(None)
    draft, rows = row.draft or {}, (row.draft or {}).get("rows", [])
    if not rows:
        text = ("🔎 Не удалось найти строки с товарами и числами.\n\nСоветы: снимайте ровно и при хорошем свете, "
                "обрежьте фото до таблицы, отправляйте скриншот файлом без сжатия.")
        if row.raw_text:
            text += f"\n\nРаспознанный текст:\n<i>{h(short(row.raw_text, 600))}</i>"
        await show(event, state, text, kb([("🗑 Удалить черновик", Dr(a="no", i=row.id))]))
        return
    page = max(0, min(page, (len(rows) - 1) // PAGE))
    lines = [note, ""] if note else []
    lines += [f"🔎 <b>Черновик №{row.id}</b> · строк: {len(rows)}{pages(page, len(rows))}",
              "Проверьте каждую строку: распознавание может ошибаться."]
    if draft.get("date"):
        year, month, day = draft["date"].split("-")
        lines.append(f"Дата в документе: {day}.{month}.{year}")
    if row.sender_name:
        lines.append(f"Отправитель: {h(row.sender_name)}")
    if draft.get("truncated"):
        lines.append(f"⚠️ Показаны первые {drafts.MAX_DRAFT_ROWS} строк — остальное отправьте отдельным фото.")
    lines.append("")
    chunk = rows[page * PAGE:(page + 1) * PAGE]
    for index, item in enumerate(chunk, page * PAGE + 1):
        price = f" × {fmt_money(Decimal(item['price']), cur(user))}" if item["price"] else ""
        qty = fmt_qty(Decimal(item["qty"])) if item["qty"] is not None else "❗ нет количества"
        if item["product_id"]:
            product = await catalog.get_product(session, user.club_id, item["product_id"])
            icon, name = ("✅" if item["sure"] else "❔"), h(product.name)
        else:
            icon, name = "❌", "товар не найден"
        lines.append(f"{index}. {icon} {name} — <b>{qty}</b>{price}\n   <i>{h(short(item['raw'], 70))}</i>")
    if any(not item["sure"] and item["product_id"] for item in rows):
        lines += ["", "❔ — совпадение неточное, сверьте с исходным текстом."]
    ready, problems = await drafts.lines(session, row)
    buttons = [(f"✏️ {n}", Dr(a="row", i=row.id, p=n - 1))
               for n in range(page * PAGE + 1, page * PAGE + len(chunk) + 1)]
    if problems:
        lines += ["", f"❗ Чтобы провести, исправьте или уберите строк: {len(problems)}."]
    hint = draft.get("hint")
    order = sorted(drafts.OPERATIONS, key=lambda key: key != hint)
    lines += ["", "Что это за операция?"] if not problems else []
    await show(event, state, clip(lines), kb(
        *grid(buttons, 4), pager(page, len(rows), lambda p: Dr(a="view", i=row.id, p=p)),
        *(grid([(drafts.OPERATIONS[key], Dr(a="op", i=row.id, v=key)) for key in order]) if not problems else []),
        [("🗑 Удалить черновик", Dr(a="no", i=row.id))]))


@router.callback_query(Dr.filter(F.a == "view"))
async def open_view(cb: CallbackQuery, callback_data: Dr, state: FSMContext, session: AsyncSession, user: User):
    row = await drafts.get_open(session, user.club_id, callback_data.i)
    if row.status == "new":
        await process(cb, state, session, user, row)
    else:
        await view(cb, state, session, user, row, callback_data.p)


async def _row(session: AsyncSession, user: User, draft_id: int, index: int) -> tuple[Attachment, dict]:
    row = await drafts.get_open(session, user.club_id, draft_id)
    rows = (row.draft or {}).get("rows", [])
    if not 0 <= index < len(rows):
        raise DomainError("Строка уже удалена.")
    return row, rows[index]


@router.callback_query(Dr.filter(F.a == "row"))
async def edit_row(cb: CallbackQuery, callback_data: Dr, state: FSMContext, session: AsyncSession, user: User):
    await state.set_state(None)
    row, item = await _row(session, user, callback_data.i, callback_data.p)
    name = (await catalog.get_product(session, user.club_id, item["product_id"])).name if item["product_id"] else None

    def to(action: str) -> Dr:
        return Dr(a=action, i=row.id, p=callback_data.p)

    await show(cb, state, f"✏️ <b>Строка {callback_data.p + 1}</b>\nРаспознано: <i>{h(item['raw'])}</i>\n\n"
                          f"Товар: <b>{h(name) if name else 'не выбран'}</b>\n"
                          f"Количество: <b>{fmt_qty(Decimal(item['qty'])) if item['qty'] is not None else '—'}</b>\n"
                          f"Цена: {fmt_money(Decimal(item['price']), cur(user)) if item['price'] else '—'}",
               kb([("📦 Выбрать товар", to("pick"))],
                  [(f"➕ Создать «{short(item['name'], 35)}»", to("create"))] if not name else None,
                  [("🔢 Количество", to("qty")), ("💰 Цена", to("price"))],
                  [("➖ Убрать строку", to("del"))],
                  [("⬅️ К черновику", Dr(a="view", i=row.id, p=callback_data.p // PAGE))]))


@router.callback_query(Dr.filter(F.a.in_({"del", "create"})))
async def row_action(cb: CallbackQuery, callback_data: Dr, state: FSMContext, session: AsyncSession, user: User):
    row, item = await _row(session, user, callback_data.i, callback_data.p)
    if callback_data.a == "del":
        await drafts.edit_row(session, user.club_id, row.id, callback_data.p, remove=True)
        note = "➖ Строка убрана"
    else:
        product = await catalog.create_product(session, user.club_id, user.id, NewProduct(name=item["name"]))
        await drafts.edit_row(session, user.club_id, row.id, callback_data.p, product_id=product.id)
        note = f"➕ Товар «{h(product.name)}» создан"
    await session.commit()
    await view(cb, state, session, user, row, callback_data.p // PAGE, note)


@router.callback_query(Dr.filter(F.a.in_({"pick", "qty", "price"})))
async def ask_value(cb: CallbackQuery, callback_data: Dr, state: FSMContext, session: AsyncSession, user: User):
    row, item = await _row(session, user, callback_data.i, callback_data.p)
    await state.update_data(draft=row.id, row=callback_data.p)
    if callback_data.a == "pick":
        await open_picker(cb, state, session, user, "draft")
        return
    await state.set_state(D.qty if callback_data.a == "qty" else D.price)
    await show(cb, state, f"<i>{h(item['raw'])}</i>\n\n"
                          + ("Введите количество:" if callback_data.a == "qty" else "Введите цену закупки за единицу:"),
               kb([("⬅️ Назад", Dr(a="row", i=row.id, p=callback_data.p))]))


@router.message(D.qty, INPUT)
@router.message(D.price, INPUT)
async def save_value(message: Message, state: FSMContext, session: AsyncSession, user: User):
    data = await state.get_data()
    if await state.get_state() == D.qty.state:
        change = {"qty": parse_quantity(message.text, "кг")}  # целочисленность проверяется по товару при проведении
    else:
        change = {"price": parse_price(message.text)}
    row = await drafts.edit_row(session, user.club_id, data["draft"], data["row"], **change)
    await session.commit()
    await view(message, state, session, user, row, data["row"] // PAGE)


async def _picked(event, state, session, user, product) -> None:
    data = await state.get_data()
    row = await drafts.edit_row(session, user.club_id, data["draft"], data["row"], product_id=product.id)
    await session.commit()
    await view(event, state, session, user, row, data["row"] // PAGE)


async def _pick_back(event, state, session, user) -> None:
    data = await state.get_data()
    row = await drafts.get_open(session, user.club_id, data["draft"])
    await view(event, state, session, user, row, data["row"] // PAGE)


TARGETS["draft"] = Target("📦 Выберите товар для строки", _picked, _pick_back)


# ---------- проведение ----------

EFFECT = {
    "receipt": "Остаток увеличится. Цены из черновика станут закупочными.",
    "sale": "Остаток уменьшится. Цена из черновика не используется.",
    "balance": "Расчётный остаток станет равен числам из документа. Это корректировка, а не подтверждение пересчётом.",
}


@router.callback_query(Dr.filter(F.a == "op"))
async def ask_confirm(cb: CallbackQuery, callback_data: Dr, state: FSMContext, session: AsyncSession, user: User):
    row, operation = await drafts.get_open(session, user.club_id, callback_data.i), callback_data.v
    ready, _ = await drafts.lines(session, row)
    total = sum(line.quantity for line in ready)
    head = f"<b>{drafts.OPERATIONS[operation]}</b>\nПозиций: {len(ready)}, единиц: {fmt_qty(total)}\n\n"
    back = [("⬅️ Назад к проверке", Dr(a="view", i=row.id))]
    if operation == "writeoff":
        await show(cb, state, head + "Выберите причину — после этого списание будет проведено:", kb(
            *([(title, Dr(a="wo", i=row.id, v=code))] for code, title in WRITEOFF_REASONS.items()), back))
    else:
        await show(cb, state, head + EFFECT[operation],
                   kb([("✅ Подтвердить и провести", Dr(a="yes", i=row.id, v=operation))], back))


@router.callback_query(Dr.filter(F.a.in_({"yes", "wo"})))
async def confirm(cb: CallbackQuery, callback_data: Dr, state: FSMContext, session: AsyncSession, user: User):
    operation, reason = ("writeoff", callback_data.v) if callback_data.a == "wo" else (callback_data.v, None)
    count = await drafts.confirm(session, user.club_id, user.id, callback_data.i, operation, reason)
    await session.commit()
    await reset(state)
    current = await inventory.active(session, user.club_id)
    await show(cb, state, f"✅ {drafts.OPERATIONS[operation]}: проведено позиций — {count}.",
               kb([("▶️ Вернуться к инвентаризации", Nav(to="inventory"))] if current else None,
                  [("🕘 Открыть историю", Nav(to="history"))]), keep=True)


@router.callback_query(Dr.filter(F.a == "no"))
async def reject(cb: CallbackQuery, callback_data: Dr, state: FSMContext, session: AsyncSession, user: User):
    await drafts.reject(session, user.club_id, user.id, callback_data.i)
    await session.commit()
    await reset(state)
    await show(cb, state, "🗑 Черновик удалён, учёт не изменился.")
