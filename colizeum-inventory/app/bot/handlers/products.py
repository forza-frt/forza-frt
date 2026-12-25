"""Каталог товаров."""
from decimal import Decimal
from io import BytesIO

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Nav, Op, Prod
from app.bot.handlers.picker import category_buttons
from app.bot.ui import (
    INPUT,
    M_PRODUCTS,
    SALES_WARNING,
    clip,
    cur,
    grid,
    h,
    kb,
    new_key,
    pager,
    pages,
    reset,
    show,
)
from app.db.models import MOVEMENT_TYPES, SOURCES, Product, User
from app.errors import DomainError
from app.reports import excel
from app.services import catalog, importer, stock
from app.services.catalog import FIELDS, NewProduct
from app.services.numbers import UNITS, fmt_dt, fmt_money, fmt_qty, parse_price, parse_quantity

router = Router(name="products")
MAX_XLSX = 5 * 1024 * 1024


class P(StatesGroup):
    search = State()
    name = State()
    category = State()
    price = State()
    stock = State()
    edit = State()
    bulk = State()
    file = State()
    adjust_qty = State()
    adjust_comment = State()


# ---------- меню раздела ----------

@router.message(F.text == M_PRODUCTS)
async def open_message(message: Message, state: FSMContext, session: AsyncSession, user: User):
    await home(message, state, session, user)


@router.callback_query(Nav.filter(F.to == "products"))
async def open_button(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    await home(cb, state, session, user)


async def home(event, state: FSMContext, session: AsyncSession, user: User) -> None:
    await reset(state)
    counts = {kind: (await catalog.list_products(session, user.club_id, kind, size=1))[1]
              for kind in ("all", "low", "noprice", "archive")}
    await state.set_state(P.search)
    await show(event, state,
               f"📦 <b>Товары</b> · активных: {counts['all']}\n\nВведите название или штрихкод для поиска.",
               kb([("📂 Категории", Prod(a="cats")), ("📃 Все", Prod(a="all"))] if counts["all"] else None,
                  [(f"🔻 Низкий остаток · {counts['low']}", Prod(a="low"))] if counts["low"] else None,
                  [(f"💸 Без цены · {counts['noprice']}", Prod(a="noprice"))] if counts["noprice"] else None,
                  [("➕ Добавить", Prod(a="new")), ("📝 Списком", Prod(a="bulk"))],
                  [("📤 Экспорт Excel", Prod(a="export")), ("📥 Импорт Excel", Prod(a="import"))],
                  [(f"🗄 Архив · {counts['archive']}", Prod(a="archive"))] if counts["archive"] else None))


@router.callback_query(Prod.filter(F.a == "cats"))
async def categories(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    rows = await category_buttons(session, user.club_id, lambda i: Prod(a="category", i=i))
    await show(cb, state, "📂 <b>Категории</b>", kb(*rows, [("⬅️ Назад", Nav(to="products"))]))


LISTS = {"all": "Все товары", "low": "Низкий остаток", "noprice": "Без закупочной цены", "archive": "Архив",
         "category": "", "search": ""}


@router.callback_query(Prod.filter(F.a.in_(LISTS)))
async def list_(cb: CallbackQuery, callback_data: Prod, state: FSMContext, session: AsyncSession, user: User):
    kind, value, title = callback_data.a, None, LISTS[callback_data.a]
    if kind == "category":
        value = callback_data.i
        title = (await catalog.get_category(session, user.club_id, value)).name if value else catalog.NO_CATEGORY
    elif kind == "search":
        value = (await state.get_data()).get("query", "")
        title = f"Поиск: {value}"
    await _list(cb, state, session, user, kind, value, title, callback_data.p)


async def _list(event, state, session, user, kind, value, title, page=0) -> None:
    items, total = await catalog.list_products(session, user.club_id, kind, value, page=page)
    category = value if kind == "category" else 0
    await show(event, state, f"<b>{h(title)}</b> · {total}{pages(page, total)}" + ("" if total else "\nПусто."), kb(
        *([(f"{p.name} · {fmt_qty(p.current_stock)}"
            + (f" (мин. {fmt_qty(p.min_stock)})" if kind == "low" else ""), Prod(a="card", i=p.id))] for p in items),
        pager(page, total, lambda n: Prod(a=kind, i=category, p=n)),
        [("⬅️ К товарам", Nav(to="products"))]))


async def search(event: Message, state: FSMContext, session: AsyncSession, user: User, text: str) -> None:
    query = text.strip()[:100]
    items, total = await catalog.list_products(session, user.club_id, "search", query)
    await reset(state, query=query)
    await state.set_state(P.search)
    if total == 1:
        await card(event, state, session, user, items[0])
    elif total:
        await _list(event, state, session, user, "search", query, f"Поиск: {query}")
    else:
        await show(event, state, f"🔍 «{h(query)}» — ничего не найдено.",
                   kb([("➕ Добавить товар", Prod(a="new")), ("📦 Товары", Nav(to="products"))]))


@router.message(P.search, INPUT)
async def on_search(message: Message, state: FSMContext, session: AsyncSession, user: User):
    await search(message, state, session, user, message.text)


# ---------- карточка ----------

async def card(event, state: FSMContext, session: AsyncSession, user: User, product: Product, note: str = "") -> None:
    tz, currency = user.club.timezone, cur(user)
    lines = [note, ""] if note else []
    lines += [f"📦 <b>{h(product.name)}</b>" + ("" if product.is_active else " · 🗄 в архиве"),
              f"{h(product.category.name) if product.category else catalog.NO_CATEGORY} · ID {product.id}"
              + (f" · {h(product.barcode)}" if product.barcode else ""), "",
              f"Расчётный остаток: <b>{fmt_qty(product.current_stock)} {product.unit}</b>"]
    if product.last_actual_at:
        lines.append(f"Подтверждён пересчётом: <b>{fmt_qty(product.last_actual_qty)}</b> "
                     f"({fmt_dt(product.last_actual_at, tz)})")
    else:
        lines.append("Подтверждён пересчётом: ещё не проверялся")
    moves, _ = await stock.product_movements(session, user.club_id, product.id, size=1)
    if moves:
        last = moves[0][0]
        lines.append(f"Источник расчёта: {MOVEMENT_TYPES[last.type].lower()}, {SOURCES.get(last.source, last.source)}, "
                     f"{fmt_dt(last.created_at, tz)}")
    if product.min_stock:
        low = product.current_stock <= product.min_stock
        lines.append(f"Мин. остаток: {fmt_qty(product.min_stock)}{' 🔻 пора заказать' if low else ''}")
    lines.append(f"Закупка: {fmt_money(product.purchase_price, currency)} · "
                 f"продажа: {fmt_money(product.sale_price, currency)}")
    if not await stock.sales_since_confirmation(session, product):
        lines += ["", SALES_WARNING]
    i = product.id
    if product.is_active:
        rows = [[("📥 Приход", Op(a="open", k="receipt", i=i)), ("🗑 Списать", Op(a="open", k="writeoff", i=i)),
                 ("🛒 Продажа", Op(a="open", k="sale", i=i))],
                [("⚖️ Корректировка", Prod(a="adjust", i=i)), ("📜 Движение", Prod(a="moves", i=i))],
                [("✏️ Изменить", Prod(a="edit", i=i)), ("🗄 В архив", Prod(a="arch?", i=i))]]
    else:
        rows = [[("♻️ Восстановить", Prod(a="restore", i=i)), ("📜 Движение", Prod(a="moves", i=i))]]
    await state.set_state(P.search)
    await show(event, state, "\n".join(lines), kb(*rows, [("⬅️ К товарам", Nav(to="products"))]))


@router.callback_query(Prod.filter(F.a == "card"))
async def open_card(cb: CallbackQuery, callback_data: Prod, state: FSMContext, session: AsyncSession, user: User):
    await card(cb, state, session, user, await catalog.get_product(session, user.club_id, callback_data.i))


@router.callback_query(Prod.filter(F.a == "moves"))
async def movements(cb: CallbackQuery, callback_data: Prod, state: FSMContext, session: AsyncSession, user: User):
    product = await catalog.get_product(session, user.club_id, callback_data.i)
    rows, total = await stock.product_movements(session, user.club_id, product.id, page=callback_data.p)
    lines = [f"📜 <b>{h(product.name)}</b>{pages(callback_data.p, total, 10)}", ""]
    for m, _, unit in rows:
        lines.append(f"{fmt_dt(m.created_at, user.club.timezone)} · {MOVEMENT_TYPES[m.type]} "
                     f"<b>{fmt_qty(m.quantity, sign=True)}</b> → {fmt_qty(m.balance_after)} {unit}"
                     + (f"\n   <i>{h(m.comment[:80])}</i>" if m.comment else ""))
    await show(cb, state, clip(lines) if rows else f"📜 <b>{h(product.name)}</b>\n\nДвижений ещё не было.",
               kb(pager(callback_data.p, total, lambda p: Prod(a="moves", i=product.id, p=p), 10),
                  [("⬅️ К товару", Prod(a="card", i=product.id))]))


@router.callback_query(Prod.filter(F.a.in_({"arch?", "arch!", "restore"})))
async def archive(cb: CallbackQuery, callback_data: Prod, state: FSMContext, session: AsyncSession, user: User):
    product = await catalog.get_product(session, user.club_id, callback_data.i)
    if callback_data.a == "arch?":
        left = f"\n⚠️ Расчётный остаток не нулевой: {fmt_qty(product.current_stock)} {product.unit}." \
            if product.current_stock else ""
        await show(cb, state, f"Убрать «{h(product.name)}» в архив? История сохранится, товар исчезнет из "
                              f"инвентаризаций и операций.{left}",
                   kb([("⬅️ Нет", Prod(a="card", i=product.id)), ("🗄 Да, в архив", Prod(a="arch!", i=product.id))]))
        return
    product = await catalog.set_archived(session, user.club_id, user.id, product.id, callback_data.a == "arch!")
    await session.commit()
    await card(cb, state, session, user, product)


# ---------- изменение ----------

@router.callback_query(Prod.filter(F.a == "edit"))
async def edit(cb: CallbackQuery, callback_data: Prod, state: FSMContext, session: AsyncSession, user: User):
    product = await catalog.get_product(session, user.club_id, callback_data.i)
    await show(cb, state, f"✏️ <b>{h(product.name)}</b>\nЧто изменить?", kb(
        *grid([(title, Prod(a="field", i=product.id, v=key)) for key, title in FIELDS.items()]),
        [("⬅️ К товару", Prod(a="card", i=product.id))]))


@router.callback_query(Prod.filter(F.a == "field"))
async def edit_field(cb: CallbackQuery, callback_data: Prod, state: FSMContext, session: AsyncSession, user: User):
    product, field = await catalog.get_product(session, user.club_id, callback_data.i), callback_data.v
    back = [("⬅️ Назад", Prod(a="edit", i=product.id))]
    await state.set_state(None)
    if field in ("unit", "category_id"):
        if field == "unit":
            options = [(unit, unit) for unit in UNITS]
        else:
            options = [(c.name, str(c.id)) for c in await catalog.categories(session, user.club_id)]
            options.append((catalog.NO_CATEGORY, "0"))
        await state.update_data(field=field)
        await show(cb, state, f"<b>{h(product.name)}</b>\n{FIELDS[field]}:", kb(
            *grid([(title, Prod(a="value", i=product.id, v=value)) for title, value in options]), back))
        return
    await state.set_state(P.edit)
    await state.update_data(field=field, product=product.id)
    current = getattr(product, field)
    shown = h(str(current)) if field in ("name", "barcode") and current else \
        fmt_qty(current) if field == "min_stock" else fmt_money(current, cur(user))
    hint = "" if field == "name" else "\nЧтобы очистить, отправьте «-»."
    await show(cb, state, f"<b>{h(product.name)}</b>\n{FIELDS[field]}: {shown}\n\nВведите новое значение.{hint}",
               kb(back))


async def _update(event, state, session, user, product_id: int, field: str, value: str) -> None:
    product = await catalog.update_product(session, user.club_id, user.id, product_id, field, value)
    await session.commit()
    await card(event, state, session, user, product, f"✅ {FIELDS[field]}: сохранено")


@router.callback_query(Prod.filter(F.a == "value"))
async def edit_choice(cb: CallbackQuery, callback_data: Prod, state: FSMContext, session: AsyncSession, user: User):
    field = "unit" if callback_data.v in UNITS else "category_id"
    await _update(cb, state, session, user, callback_data.i, field, callback_data.v)


@router.message(P.edit, INPUT)
async def edit_value(message: Message, state: FSMContext, session: AsyncSession, user: User):
    data = await state.get_data()
    await _update(message, state, session, user, data["product"], data["field"], message.text)


# ---------- добавление ----------

@router.callback_query(Prod.filter(F.a == "new"))
async def new(cb: CallbackQuery, state: FSMContext):
    await reset(state)
    await state.set_state(P.name)
    await show(cb, state, "➕ <b>Новый товар</b> · 1/4\n\nНазвание (с объёмом или весом, например «Coca-Cola 0.5 л»):",
               kb([("✖️ Отмена", Nav(to="products"))]))


@router.message(P.name, INPUT)
async def new_name(message: Message, state: FSMContext, session: AsyncSession, user: User):
    name = catalog.clean_name(message.text, 160)
    await catalog.check_unique(session, user.club_id, name=name)
    await state.set_state(P.category)
    await state.update_data(new={"name": name})
    known = await catalog.categories(session, user.club_id)
    await show(message, state, f"➕ <b>{h(name)}</b> · 2/4\n\nВыберите категорию или напишите новую:", kb(
        *grid([(c.name, Prod(a="newcat", i=c.id)) for c in known[:90]]),
        [(catalog.NO_CATEGORY, Prod(a="newcat")), ("✖️ Отмена", Nav(to="products"))]))


async def _ask_price(event, state: FSMContext, category: str | None) -> None:
    data = (await state.get_data()).get("new")
    if not data:
        raise DomainError("Добавление прервано. Начните заново в разделе «📦 Товары».")
    await state.update_data(new=data | {"category": category})
    await state.set_state(P.price)
    await show(event, state, f"➕ <b>{h(data['name'])}</b> · 3/4\n\nЗакупочная цена:",
               kb([("Пропустить", Prod(a="newprice")), ("✖️ Отмена", Nav(to="products"))]))


@router.message(P.category, INPUT)
async def new_category(message: Message, state: FSMContext):
    await _ask_price(message, state, catalog.clean_name(message.text, 80, "Категория"))


@router.callback_query(Prod.filter(F.a == "newcat"))
async def new_category_pick(cb: CallbackQuery, callback_data: Prod, state: FSMContext, session: AsyncSession,
                            user: User):
    name = (await catalog.get_category(session, user.club_id, callback_data.i)).name if callback_data.i else None
    await _ask_price(cb, state, name)


async def _ask_stock(event, state: FSMContext, price: Decimal | None) -> None:
    data = (await state.get_data()).get("new")
    if not data:
        raise DomainError("Добавление прервано. Начните заново в разделе «📦 Товары».")
    await state.update_data(new=data | {"price": str(price) if price is not None else None})
    await state.set_state(P.stock)
    await show(event, state, f"➕ <b>{h(data['name'])}</b> · 4/4\n\nНачальный остаток, шт:",
               kb([("0 — нет в наличии", Prod(a="newstock")), ("✖️ Отмена", Nav(to="products"))]))


@router.message(P.price, INPUT)
async def new_price(message: Message, state: FSMContext):
    await _ask_stock(message, state, parse_price(message.text))


@router.callback_query(Prod.filter(F.a == "newprice"))
async def new_price_skip(cb: CallbackQuery, state: FSMContext):
    await _ask_stock(cb, state, None)


async def _create(event, state: FSMContext, session: AsyncSession, user: User, qty: Decimal) -> None:
    data = (await state.get_data()).get("new")
    if not data or "price" not in data:
        raise DomainError("Добавление прервано. Начните заново в разделе «📦 Товары».")
    product = await catalog.create_product(session, user.club_id, user.id, NewProduct(
        name=data["name"], category=data["category"], initial_stock=qty,
        purchase_price=Decimal(data["price"]) if data["price"] else None))
    await session.commit()
    await reset(state)
    await card(event, state, session, user, product, "✅ Товар добавлен. Единицу, штрихкод и мин. остаток "
                                                     "можно задать через «✏️ Изменить».")


@router.message(P.stock, INPUT)
async def new_stock(message: Message, state: FSMContext, session: AsyncSession, user: User):
    await _create(message, state, session, user, parse_quantity(message.text))


@router.callback_query(Prod.filter(F.a == "newstock"))
async def new_stock_zero(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    await _create(cb, state, session, user, Decimal(0))


@router.callback_query(Prod.filter(F.a == "bulk"))
async def bulk(cb: CallbackQuery, state: FSMContext):
    await state.set_state(P.bulk)
    await show(cb, state, "📝 <b>Добавление списком</b>\n\nКаждый товар с новой строки:\n"
                          "<code>Название; Категория; Закупочная цена; Остаток</code>\n\nНапример:\n"
                          "<code>Coca-Cola 0.5 л; Напитки; 55; 24\nSnickers 50 г; Снеки; 38; 30</code>\n\n"
                          "Обязательно только название.", kb([("✖️ Отмена", Nav(to="products"))]))


@router.message(P.bulk, INPUT)
async def bulk_save(message: Message, state: FSMContext, session: AsyncSession, user: User):
    result = await catalog.bulk_create(session, user.club_id, user.id, message.text)
    await session.commit()
    if result.created:
        await reset(state)
    lines = [f"✅ Добавлено: {len(result.created)}"]
    if result.errors:
        lines += ["", f"⚠️ Не добавлено: {len(result.errors)}", *(h(e) for e in result.errors[:20])]
    await show(message, state, clip(lines), kb([("📦 К товарам", Nav(to="products"))]), wipe=not result.errors)


# ---------- Excel ----------

@router.callback_query(Prod.filter(F.a == "export"))
async def export(cb: CallbackQuery, session: AsyncSession, user: User):
    items = await catalog.all_products(session, user.club_id, include_archived=True)
    if not items:
        raise DomainError("Каталог пуст — выгружать нечего.")
    await cb.message.answer_document(
        BufferedInputFile(excel.catalog(items, user.club.timezone), "Товары.xlsx"),
        caption=f"📦 Каталог: {len(items)} товаров. Остатки в файле — расчётные.")


@router.callback_query(Prod.filter(F.a == "import"))
async def import_(cb: CallbackQuery, state: FSMContext):
    await state.set_state(P.file)
    await show(cb, state, "📥 <b>Импорт из Excel</b>\n\nПришлите файл .xlsx с колонкой «Название». Остальные колонки "
                          "необязательны — смотрите шаблон.\n\nСначала бот покажет, что изменится. Остаток из файла "
                          "применяется только к новым товарам.",
               kb([("📄 Скачать шаблон", Prod(a="template"))], [("✖️ Отмена", Nav(to="products"))]))


@router.callback_query(Prod.filter(F.a == "template"))
async def template(cb: CallbackQuery):
    await cb.message.answer_document(BufferedInputFile(excel.template(), "Шаблон импорта.xlsx"))


@router.message(F.document.file_name.lower().endswith(".xlsx"))
async def import_preview(message: Message, state: FSMContext, session: AsyncSession, user: User):
    if (message.document.file_size or 0) > MAX_XLSX:
        raise DomainError("Файл больше 5 МБ.")
    buffer = BytesIO()
    await message.bot.download(message.document, buffer)
    plan = await importer.plan(session, user.club_id, buffer.getvalue())
    await reset(state, import_file=message.document.file_id)
    lines = ["📥 <b>Проверьте импорт</b>", "", f"➕ Новых товаров: <b>{len(plan.create)}</b>",
             f"✏️ Изменится: <b>{len(plan.update)}</b>", f"Без изменений: {plan.unchanged}"]
    if plan.create:
        lines += ["", "Новые: " + h(", ".join(p.name for p in plan.create[:8]))
                  + ("…" if len(plan.create) > 8 else "")]
    if plan.update:
        lines += ["Изменятся: " + h(", ".join(name for _, _, name in plan.update[:8]))
                  + ("…" if len(plan.update) > 8 else "")]
    if plan.errors:
        lines += ["", f"⚠️ Пропустим строк с ошибками: {len(plan.errors)}", *(h(e) for e in plan.errors[:10])]
    useful = plan.create or plan.update
    await show(message, state, clip(lines), kb(
        [("✅ Импортировать", Prod(a="apply"))] if useful else None, [("✖️ Отмена", Nav(to="products"))]))


@router.callback_query(Prod.filter(F.a == "apply"))
async def import_apply(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    file_id = (await state.get_data()).get("import_file")
    if not file_id:
        raise DomainError("Импорт уже выполнен или отменён.")
    buffer = BytesIO()
    await cb.bot.download(file_id, buffer)
    plan = await importer.plan(session, user.club_id, buffer.getvalue())
    await importer.apply(session, user.club_id, user.id, plan)
    await session.commit()
    await reset(state)
    await show(cb, state, f"✅ Импорт завершён: добавлено {len(plan.create)}, изменено {len(plan.update)}.",
               kb([("📦 К товарам", Nav(to="products"))]))


# ---------- корректировка ----------

@router.callback_query(Prod.filter(F.a == "adjust"))
async def adjust(cb: CallbackQuery, callback_data: Prod, state: FSMContext, session: AsyncSession, user: User):
    product = await catalog.get_product(session, user.club_id, callback_data.i)
    await state.set_state(P.adjust_qty)
    await state.update_data(product=product.id)
    await show(cb, state, f"⚖️ <b>{h(product.name)}</b>\nРасчётный остаток: {fmt_qty(product.current_stock)} "
                          f"{product.unit}\n\nВведите правильный остаток. Это корректировка учёта, а не "
                          "подтверждение пересчётом.", kb([("✖️ Отмена", Prod(a="card", i=product.id))]))


@router.message(P.adjust_qty, INPUT)
async def adjust_qty(message: Message, state: FSMContext, session: AsyncSession, user: User):
    product = await catalog.get_product(session, user.club_id, (await state.get_data())["product"])
    qty = parse_quantity(message.text, product.unit)
    if qty == product.current_stock:
        raise DomainError("Расчётный остаток уже такой.")
    await state.set_state(P.adjust_comment)
    await state.update_data(qty=str(qty), key=new_key())
    await show(message, state, f"⚖️ <b>{h(product.name)}</b>: {fmt_qty(product.current_stock)} → <b>{fmt_qty(qty)}</b>"
                               "\n\nНапишите причину корректировки — после этого она будет проведена:",
               kb([("✖️ Отмена", Prod(a="card", i=product.id))]))


@router.message(P.adjust_comment, INPUT)
async def adjust_apply(message: Message, state: FSMContext, session: AsyncSession, user: User):
    data = await state.get_data()
    comment = message.text.strip()[:500]
    await stock.set_balances(session, user.club_id, user.id, [stock.Line(data["product"], Decimal(data["qty"]))],
                             f"adj:{data['key']}", comment=comment)
    await session.commit()
    product = await catalog.get_product(session, user.club_id, data["product"])
    await card(message, state, session, user, product, "✅ Остаток скорректирован")
