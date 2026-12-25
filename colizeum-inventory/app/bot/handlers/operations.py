"""Поступления, списания и продажи: общая «корзина» из одной или нескольких позиций."""
from decimal import Decimal

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Hist, Nav, Op
from app.bot.handlers.picker import TARGETS, Target, open_picker
from app.bot.ui import INPUT, M_RECEIPT, M_WRITEOFF, clip, cur, grid, h, kb, new_key, reset, show
from app.db.models import WRITEOFF_REASONS, Product, User
from app.errors import AlreadyDone, DomainError
from app.services import catalog, inventory, stock
from app.services.numbers import fmt_money, fmt_qty, money, parse_qty_price, parse_quantity
from app.services.stock import Line

router = Router(name="operations")

TITLES = {"receipt": "📥 Поступление", "writeoff": "🗑 Списание", "sale": "🛒 Продажи (ручной ввод)"}


class Cart(StatesGroup):
    qty = State()
    comment = State()
    supplier = State()


def _empty() -> dict:
    return {"key": new_key(), "lines": [], "comment": None, "supplier": None, "supplier_id": None, "reason": None}


async def _cart(state: FSMContext, kind: str) -> dict:
    return (await state.get_data()).get("carts", {}).get(kind) or _empty()


async def _store(state: FSMContext, kind: str, cart: dict | None) -> None:
    carts = dict((await state.get_data()).get("carts", {}))
    if cart is None:
        carts.pop(kind, None)
    else:
        carts[kind] = cart
    await state.update_data(carts=carts)


# ---------- вход ----------

@router.message(F.text.in_({M_RECEIPT, M_WRITEOFF}))
async def open_section(message: Message, state: FSMContext, session: AsyncSession, user: User):
    await open_kind(message, state, session, user, "receipt" if message.text == M_RECEIPT else "writeoff")


@router.callback_query(Op.filter(F.a == "open"))
async def open_button(cb: CallbackQuery, callback_data: Op, state: FSMContext, session: AsyncSession, user: User):
    if callback_data.i:  # из карточки товара
        await reset(state)
        product = await catalog.get_product(session, user.club_id, callback_data.i)
        await ask_quantity(cb, state, user, callback_data.k, product)
    else:
        await open_kind(cb, state, session, user, callback_data.k)


async def open_kind(event, state: FSMContext, session: AsyncSession, user: User, kind: str) -> None:
    """Непроведённая операция не теряется: повторный вход открывает её же."""
    await reset(state)
    if (await _cart(state, kind))["lines"]:
        await show_cart(event, state, session, user, kind)
    else:
        await open_picker(event, state, session, user, kind)


# ---------- количество ----------

async def ask_quantity(event, state: FSMContext, user: User, kind: str, product: Product) -> None:
    await state.set_state(Cart.qty)
    await state.update_data(kind=kind, product=product.id)
    lines = [f"<b>{TITLES[kind]}</b>", "", f"📦 <b>{h(product.name)}</b>",
             f"Расчётный остаток: {fmt_qty(product.current_stock)} {product.unit}",
             f"Закупочная цена: {fmt_money(product.purchase_price, cur(user))}", ""]
    if kind == "receipt":
        lines.append("Введите количество. Если цена изменилась — добавьте её через пробел: <code>24 45.50</code>")
    else:
        lines.append(f"Введите количество{' проданного' if kind == 'sale' else ''}, {product.unit}:")
    await show(event, state, "\n".join(lines), kb([("⬅️ Другой товар", Op(a="add", k=kind))]))


@router.message(Cart.qty, INPUT)
async def enter_quantity(message: Message, state: FSMContext, session: AsyncSession, user: User):
    data = await state.get_data()
    kind = data["kind"]
    product = await catalog.get_product(session, user.club_id, data["product"])
    if kind == "receipt":
        qty, price = parse_qty_price(message.text, product.unit)
    else:
        qty, price = parse_quantity(message.text, product.unit, allow_zero=False), None
    cart = await _cart(state, kind)
    for line in cart["lines"]:
        if line["id"] == product.id:  # повторный ввод товара заменяет строку, а не дублирует её
            line.update(qty=str(qty), price=str(price) if price is not None else None)
            break
    else:
        if len(cart["lines"]) >= 100:
            raise DomainError("В одной операции не больше 100 позиций. Проведите эту и начните новую.")
        cart["lines"].append({"id": product.id, "qty": str(qty), "price": str(price) if price is not None else None})
    await _store(state, kind, cart)
    if kind == "writeoff" and not cart["reason"]:
        await show_reasons(message, state, cart)
    else:
        await show_cart(message, state, session, user, kind)


# ---------- корзина ----------

async def show_cart(event, state: FSMContext, session: AsyncSession, user: User, kind: str, note: str = "") -> None:
    await state.set_state(None)
    cart, currency = await _cart(state, kind), cur(user)
    if not cart["lines"]:
        await open_picker(event, state, session, user, kind)
        return
    lines, total, unpriced, short_stock = [note, ""] if note else [], Decimal(0), 0, []
    lines += [f"<b>{TITLES[kind]}</b> · позиций: {len(cart['lines'])}", ""]
    for number, line in enumerate(cart["lines"], 1):
        product = await catalog.get_product(session, user.club_id, line["id"])
        qty = Decimal(line["qty"])
        price = Decimal(line["price"]) if line["price"] else product.purchase_price
        cost = money(qty * (price or 0))
        total += cost
        unpriced += price is None
        if kind != "receipt" and qty > product.current_stock:
            short_stock.append(product.name)
        change = f" (было {fmt_money(product.purchase_price, currency)})" \
            if line["price"] and product.purchase_price not in (None, price) else ""
        lines.append(f"{number}. {h(product.name)} — <b>{fmt_qty(qty)} {product.unit}</b> × "
                     f"{fmt_money(price, currency)}{change} = {fmt_money(cost, currency)}")
    lines += ["", f"{'По закупочной цене' if kind == 'sale' else 'Итого'}: <b>{fmt_money(total, currency)}</b>"]
    if cart["reason"]:
        lines.append(f"Причина: {WRITEOFF_REASONS[cart['reason']]}")
    if cart["supplier"]:
        lines.append(f"Поставщик: {h(cart['supplier'])}")
    if cart["comment"]:
        lines.append(f"💬 {h(cart['comment'])}")
    if unpriced:
        lines.append(f"⚠️ Без закупочной цены: {unpriced} поз. — сумма неполная.")
    if short_stock:
        lines.append(f"⚠️ Больше расчётного остатка: {h(', '.join(short_stock[:3]))}. Провести можно, "
                     "остаток станет отрицательным — проверьте количество.")
    if kind == "sale":
        current = await inventory.active(session, user.club_id)
        if current:
            lines.append(f"ℹ️ Идёт инвентаризация №{current.number}: продажи будут отнесены к периоду до пересчёта.")
    lines += ["", "Остаток изменится только после проведения."]
    key = cart["key"]
    await show(event, state, clip(lines), kb(
        [("✅ Провести", Op(a="post", k=kind, v=key))],
        [("➕ Ещё товар", Op(a="add", k=kind)), ("➖ Убрать строку", Op(a="lines", k=kind))],
        [("💬 Комментарий", Op(a="note", k=kind)),
         *([("🚚 Поставщик", Op(a="sup", k=kind))] if kind == "receipt" else []),
         *([("❔ Причина", Op(a="reasons", k=kind))] if kind == "writeoff" else [])],
        [("✖️ Отменить", Op(a="drop?", k=kind, v=key))]))


@router.callback_query(Op.filter(F.a == "add"))
async def add_line(cb: CallbackQuery, callback_data: Op, state: FSMContext, session: AsyncSession, user: User):
    await open_picker(cb, state, session, user, callback_data.k)


@router.callback_query(Op.filter(F.a == "cart"))
async def back_to_cart(cb: CallbackQuery, callback_data: Op, state: FSMContext, session: AsyncSession, user: User):
    await show_cart(cb, state, session, user, callback_data.k)


@router.callback_query(Op.filter(F.a.in_({"lines", "del"})))
async def remove_line(cb: CallbackQuery, callback_data: Op, state: FSMContext, session: AsyncSession, user: User):
    kind, cart = callback_data.k, await _cart(state, callback_data.k)
    if callback_data.a == "del":
        cart["lines"] = [line for line in cart["lines"] if line["id"] != callback_data.i]
        await _store(state, kind, cart)
        await show_cart(cb, state, session, user, kind)
        return
    buttons = []
    for line in cart["lines"][:90]:
        product = await catalog.get_product(session, user.club_id, line["id"])
        buttons.append([(f"🗑 {product.name} — {fmt_qty(Decimal(line['qty']))}", Op(a="del", k=kind, i=product.id))])
    await show(cb, state, "Какую строку убрать?", kb(*buttons, [("⬅️ Назад", Op(a="cart", k=kind))]))


async def show_reasons(event, state: FSMContext, cart: dict) -> None:
    await state.set_state(None)
    await show(event, state, "🗑 <b>Причина списания</b>", kb(
        *([(title, Op(a="reason", k="writeoff", v=code))] for code, title in WRITEOFF_REASONS.items()),
        [("⬅️ Назад", Op(a="cart", k="writeoff"))]))


@router.callback_query(Op.filter(F.a == "reasons"))
async def choose_reason(cb: CallbackQuery, state: FSMContext):
    await show_reasons(cb, state, await _cart(state, "writeoff"))


@router.callback_query(Op.filter(F.a == "reason"))
async def set_reason(cb: CallbackQuery, callback_data: Op, state: FSMContext, session: AsyncSession, user: User):
    cart = await _cart(state, "writeoff")
    cart["reason"] = callback_data.v
    await _store(state, "writeoff", cart)
    await show_cart(cb, state, session, user, "writeoff")


# ---------- комментарий и поставщик ----------

@router.callback_query(Op.filter(F.a == "note"))
async def ask_comment(cb: CallbackQuery, callback_data: Op, state: FSMContext):
    await state.set_state(Cart.comment)
    await state.update_data(kind=callback_data.k)
    await show(cb, state, "💬 Напишите комментарий:", kb([("⬅️ Назад", Op(a="cart", k=callback_data.k))]))


@router.message(Cart.comment, INPUT)
async def save_comment(message: Message, state: FSMContext, session: AsyncSession, user: User):
    kind = (await state.get_data())["kind"]
    cart = await _cart(state, kind)
    cart["comment"] = message.text.strip()[:500]
    await _store(state, kind, cart)
    await show_cart(message, state, session, user, kind)


@router.callback_query(Op.filter(F.a == "sup"))
async def ask_supplier(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    await state.set_state(Cart.supplier)
    known = (await catalog.suppliers(session, user.club_id))[:20]
    await show(cb, state, "🚚 Выберите поставщика или напишите название нового:", kb(
        *grid([(s.name, Op(a="setsup", k="receipt", i=s.id)) for s in known]),
        [("⬅️ Назад", Op(a="cart", k="receipt"))]))


async def _set_supplier(event, state: FSMContext, session: AsyncSession, user: User, supplier) -> None:
    cart = await _cart(state, "receipt")
    cart["supplier"], cart["supplier_id"] = supplier.name, supplier.id
    await _store(state, "receipt", cart)
    await show_cart(event, state, session, user, "receipt")


@router.message(Cart.supplier, INPUT)
async def new_supplier(message: Message, state: FSMContext, session: AsyncSession, user: User):
    supplier = await catalog.ensure_supplier(session, user.club_id, user.id, message.text)
    await session.commit()
    await _set_supplier(message, state, session, user, supplier)


@router.callback_query(Op.filter(F.a == "setsup"))
async def pick_supplier(cb: CallbackQuery, callback_data: Op, state: FSMContext, session: AsyncSession, user: User):
    supplier = next((s for s in await catalog.suppliers(session, user.club_id) if s.id == callback_data.i), None)
    if supplier is None:
        raise DomainError("Поставщик не найден.")
    await _set_supplier(cb, state, session, user, supplier)


# ---------- проведение ----------

@router.callback_query(Op.filter(F.a.in_({"post", "drop?", "drop!"})))
async def finish(cb: CallbackQuery, callback_data: Op, state: FSMContext, session: AsyncSession, user: User, toast):
    kind, cart = callback_data.k, await _cart(state, callback_data.k)
    if not cart["lines"] or cart["key"] != callback_data.v:
        toast("Эта операция уже проведена или отменена.", alert=True)
        return
    if callback_data.a == "drop?":
        await show(cb, state, f"Отменить «{TITLES[kind]}»? Введённые строки ({len(cart['lines'])}) будут удалены, "
                              "остатки не изменятся.",
                   kb([("⬅️ Нет", Op(a="cart", k=kind)), ("✖️ Да, отменить", Op(a="drop!", k=kind, v=cart["key"]))]))
        return
    if callback_data.a == "drop!":
        await _store(state, kind, None)
        await show(cb, state, "Операция отменена, остатки не изменились.")
        return
    if kind == "writeoff" and not cart["reason"]:
        await show_reasons(cb, state, cart)
        return
    lines = [Line(line["id"], Decimal(line["qty"]), Decimal(line["price"]) if line["price"] else None)
             for line in cart["lines"]]
    key, args = f"cart:{cart['key']}", (session, user.club_id, user.id, lines)
    undo = None
    try:
        if kind == "receipt":
            row = await stock.post_receipt(*args, key, supplier_id=cart["supplier_id"], comment=cart["comment"])
            text = f"✅ <b>Поступление №{row.id} проведено</b>\nСумма: {fmt_money(row.total_cost, cur(user))}"
            undo = Hist(a="rec", i=row.id)
        elif kind == "writeoff":
            rows = await stock.post_writeoffs(*args, cart["reason"], key, comment=cart["comment"])
            text = (f"✅ <b>Списание проведено</b>\nПричина: {WRITEOFF_REASONS[cart['reason']]}\nСтоимость: "
                    f"{fmt_money(sum(r.total_cost for r in rows), cur(user))}")
            undo = Hist(a="wo", i=rows[0].id) if len(rows) == 1 else Hist(a="wos")
        else:
            await stock.post_sales(*args, key, comment=cart["comment"])
            text = "✅ <b>Продажи внесены в учёт</b>"
        await session.commit()
    except AlreadyDone:
        await _store(state, kind, None)
        raise
    await _store(state, kind, None)
    result = [text, "", "Расчётные остатки:"]
    for line in lines:
        product = await catalog.get_product(session, user.club_id, line.product_id)
        result.append(f"• {h(product.name)}: {fmt_qty(product.current_stock)} {product.unit}")
    current = await inventory.active(session, user.club_id)
    await show(cb, state, clip(result), kb(
        [("▶️ Вернуться к инвентаризации", Nav(to="inventory"))] if current else None,
        [("➕ Новая операция", Op(a="open", k=kind)), *([("🔎 Открыть", undo)] if undo else [])]), keep=True)


# ---------- связь с выбором товара ----------

def _target(kind: str) -> Target:
    async def on_pick(event, state, session, user, product):
        await ask_quantity(event, state, user, kind, product)

    async def on_back(event, state, session, user):
        if (await _cart(state, kind))["lines"]:
            await show_cart(event, state, session, user, kind)
        else:
            await reset(state)
            await show(event, state, "Выберите раздел в меню ниже.")

    return Target(TITLES[kind], on_pick, on_back)


TARGETS.update({kind: _target(kind) for kind in TITLES})
