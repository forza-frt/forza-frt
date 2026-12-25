"""Инвентаризация: одна карточка на экране, ввод числом, автосохранение."""
from decimal import Decimal

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Inv, Nav, Op, Rep
from app.bot.handlers.picker import category_buttons
from app.bot.ui import INPUT, M_INVENTORY, bar, clip, cur, h, kb, pager, pages, reset, short, show
from app.db.models import InventoryItem, User
from app.errors import DomainError
from app.reports import text as text_report
from app.services import catalog
from app.services import inventory as inv
from app.services.numbers import fmt_dt, fmt_money, fmt_qty, parse_quantity

router = Router(name="inventory")


class Count(StatesGroup):
    qty = State()
    comment = State()


def report_kb(session_id: int):
    return kb([("📗 Excel", Rep(a="xlsx", i=session_id)), ("📕 PDF", Rep(a="pdf", i=session_id))],
              [("📤 Отправить в группу", Rep(a="group", i=session_id))],
              [("💬 Комментарий", Inv(a="note", i=session_id))])


# ---------- вход ----------

@router.message(F.text == M_INVENTORY)
async def open_message(message: Message, state: FSMContext, session: AsyncSession, user: User):
    await home(message, state, session, user)


@router.callback_query(Nav.filter(F.to == "inventory"))
async def open_button(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    await home(cb, state, session, user)


async def home(event, state: FSMContext, session: AsyncSession, user: User) -> None:
    await reset(state)
    current = await inv.active(session, user.club_id)
    if current:
        p = await inv.progress(session, current.id)
        await show(event, state,
                   f"⏳ <b>Инвентаризация №{current.number}</b> · {h(current.scope_name or 'полный пересчёт')}\n"
                   f"Начата {fmt_dt(current.started_at, user.club.timezone)}\n\n"
                   f"{bar(p.done, p.total)} {p.done} из {p.total}\n"
                   f"Посчитано {p.counted}, пропущено {p.skipped}, осталось {p.pending}. Всё введённое сохранено.",
                   kb([("▶️ Продолжить", Inv(a="go", i=current.id))],
                      [("🏁 К завершению", Inv(a="sum", i=current.id))],
                      [("🚫 Отменить инвентаризацию", Inv(a="cancel?", i=current.id))]))
        return
    await show(event, state,
               "📋 <b>Инвентаризация</b>\n\nПри старте бот сохранит снимок расчётных остатков и покажет товары "
               "по одному. Что считаем?",
               kb([("▶️ Полный пересчёт", Inv(a="start", i=-1))],
                  [("📂 Одна категория", Inv(a="cats"))],
                  [("🕘 Прошлые инвентаризации", Nav(to="hist_inv"))]))


@router.callback_query(Inv.filter(F.a == "cats"))
async def choose_category(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    rows = await category_buttons(session, user.club_id, lambda i: Inv(a="start", i=i))
    await show(cb, state, "📂 Какую категорию пересчитать?" if rows else "В каталоге пока нет товаров.",
               kb(*rows, [("⬅️ Назад", Nav(to="inventory"))]))


@router.callback_query(Inv.filter(F.a == "start"))
async def start(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    row = await inv.start(session, user.club_id, user.id, None if callback_data.i < 0 else callback_data.i)
    await session.commit()
    await go(cb, state, session, user, await inv.next_item(session, row.id))


# ---------- карточка позиции ----------

async def go(event, state: FSMContext, session: AsyncSession, user: User, item: InventoryItem | None,
             note: str = "", session_id: int = 0) -> None:
    """Показывает позицию; если непосчитанных не осталось — экран завершения."""
    if item is None:
        await summary(event, state, session, user, session_id, note)
        return
    await state.set_state(Count.qty)
    await state.update_data(item=item.id)
    p = await inv.progress(session, item.session_id)
    done, total = next((d, t) for name, d, t in p.categories if name == item.category_name)
    now = (await catalog.get_product(session, user.club_id, item.product_id)).current_stock
    lines = [note, ""] if note else []
    lines += [
        f"{bar(p.done, p.total)} {p.done}/{p.total} · {h(item.category_name)} {done}/{total}",
        "",
        f"📦 <b>{h(item.product_name)}</b>",
        f"Учётный остаток (расчётный): <b>{fmt_qty(item.expected_qty)} {item.unit}</b>",
    ]
    if item.status == "counted":
        if item.base_qty != item.expected_qty:
            lines.append(f"С учётом операций до пересчёта: {fmt_qty(item.base_qty)} {item.unit}")
        lines += [f"Введено: <b>{fmt_qty(item.actual_qty)}</b> ({_diff(item)})", "",
                  "Чтобы исправить, отправьте новое количество:"]
    else:
        if item.status == "skipped":
            lines.append("⏭ Позиция пропущена")
        if now != item.expected_qty:
            lines.append(f"После старта были операции, сейчас по расчёту: <b>{fmt_qty(now)}</b>")
        lines += ["", "Введите фактическое количество:"]
    same = item.status != "counted" and now >= 0
    await show(event, state, "\n".join(lines), kb(
        [(f"✅ Совпадает: {fmt_qty(now)}", Inv(a="set", i=item.id, v=str(now)))] if same else None,
        [("⏭ Пропустить", Inv(a="skip", i=item.id))] if item.status == "pending" else None,
        [("◀️ Назад", Inv(a="prev", i=item.id)), ("Следующий товар ▶️", Inv(a="next", i=item.id))],
        [("✏️ Исправить", Inv(a="list", i=item.session_id)), ("📂 Категории", Inv(a="jump", i=item.session_id))],
        [("☑️ Завершить категорию", Inv(a="cat?", i=item.id)), ("🏁 Завершить", Inv(a="sum", i=item.session_id))]))


def _diff(item: InventoryItem) -> str:
    if not item.difference:
        return "совпадает"
    return f"{'недостача' if item.difference < 0 else 'излишек'} {fmt_qty(item.difference, sign=True)}"


async def _save(event, state: FSMContext, session: AsyncSession, user: User, item_id: int, qty: Decimal) -> None:
    item = await inv.record(session, user.club_id, user.id, item_id, qty)
    await session.commit()
    mark = "✅" if not item.difference else ("🔻" if item.difference < 0 else "🔺")
    note = f"{mark} {h(item.product_name)}: <b>{fmt_qty(item.actual_qty)}</b> ({_diff(item)})"
    following = await inv.next_item(session, item.session_id, item.position)
    await go(event, state, session, user, following, note, item.session_id)


@router.message(Count.qty, INPUT)
async def enter(message: Message, state: FSMContext, session: AsyncSession, user: User):
    data = await state.get_data()
    item = await inv.get_item(session, user.club_id, data["item"])
    if message.message_id < (data.get("_scr") or 0):
        # Число отправлено до появления этой карточки (например, пока бот был недоступен): к какому товару
        # оно относилось, неизвестно — в учёт не берём.
        await go(message, state, session, user, item,
                 f"⚠️ «{h(short(message.text, 30))}» отправлено до показа этой карточки и не записано.")
        return
    looks_like_number = message.text.strip()[0] in "0123456789-−+.,"
    digits = message.text.strip()
    if not looks_like_number or (digits.isdigit() and len(digits) >= 7):
        await _jump(message, state, session, user, item)
        return
    try:
        qty = parse_quantity(message.text, item.unit)
    except DomainError as error:
        found = await inv.find_items(session, item.session_id, message.text)  # «7up» — это название
        if found and any(c.isalpha() for c in digits):
            await _jump(message, state, session, user, item)
        else:
            await go(message, state, session, user, item, f"⚠️ {h(str(error))}")
        return
    if qty >= 50 and qty > 5 * max(item.expected_qty, Decimal(10)):
        await show(message, state,
                   f"❓ <b>{h(item.product_name)}</b>\nВведено <b>{fmt_qty(qty)}</b> при расчётном остатке "
                   f"{fmt_qty(item.expected_qty)}. Всё верно?\n\nИли отправьте правильное число.",
                   kb([(f"Да, {fmt_qty(qty)}", Inv(a="set", i=item.id, v=str(qty))),
                       ("Нет, ввести заново", Inv(a="open", i=item.id))]))
        return
    await _save(message, state, session, user, item.id, qty)


async def _jump(message: Message, state: FSMContext, session: AsyncSession, user: User, item: InventoryItem) -> None:
    """Текст вместо числа — переход к товару: удобно считать в порядке расстановки на полке."""
    found = await inv.find_items(session, item.session_id, message.text)
    if len(found) == 1:
        await go(message, state, session, user, found[0])
    elif found:
        await show(message, state, f"🔍 «{h(short(message.text, 50))}» — выберите товар:", kb(
            *([(f"{_mark(i)} {i.product_name}", Inv(a="open", i=i.id))] for i in found),
            [("⬅️ Назад", Inv(a="open", i=item.id))]))
    else:
        await go(message, state, session, user, item,
                 f"⚠️ «{h(short(message.text, 50))}» — не число и не товар из этой инвентаризации.")


def _mark(item: InventoryItem) -> str:
    return {"counted": "✅", "skipped": "⏭", "pending": "▫️"}[item.status]


@router.callback_query(Inv.filter(F.a == "set"))
async def accept(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    # Количество берётся из кнопки: записывается ровно то число, которое видел пользователь.
    await _save(cb, state, session, user, callback_data.i, Decimal(callback_data.v))


@router.callback_query(Inv.filter(F.a.in_({"open", "prev", "next", "skip"})))
async def navigate(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User, toast):
    item = await inv.get_item(session, user.club_id, callback_data.i)
    await _ensure_open(session, user, item.session_id)
    if callback_data.a == "skip":
        await inv.skip(session, user.club_id, item.id)
        await session.commit()
        following = await inv.next_item(session, item.session_id, item.position)
        await go(cb, state, session, user, following, f"⏭ {h(item.product_name)}: пропущено", item.session_id)
        return
    if callback_data.a in ("prev", "next"):
        other = await inv.neighbour(session, item, 1 if callback_data.a == "next" else -1)
        if other is None:
            toast("Это последний товар" if callback_data.a == "next" else "Это первый товар")
            return
        item = other
    await go(cb, state, session, user, item)


async def _ensure_open(session: AsyncSession, user: User, session_id: int) -> None:
    row = await inv.get(session, user.club_id, session_id)
    if row.status != "in_progress":
        raise DomainError(f"Инвентаризация №{row.number} уже закрыта.")


@router.callback_query(Inv.filter(F.a.in_({"go", "skipped"})))
async def resume(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    await _ensure_open(session, user, callback_data.i)
    status = "pending" if callback_data.a == "go" else "skipped"
    item = await inv.next_item(session, callback_data.i, status=status)
    await go(cb, state, session, user, item, session_id=callback_data.i)


# ---------- категории и исправления ----------

@router.callback_query(Inv.filter(F.a == "jump"))
async def categories(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    await _ensure_open(session, user, callback_data.i)
    p = await inv.progress(session, callback_data.i)
    await show(cb, state, f"📂 <b>Категории</b> · готово {p.done} из {p.total}", kb(
        *([(f"{'✅' if done == total else '▫️'} {name} · {done}/{total}", Inv(a="tocat", i=callback_data.i, p=index))]
          for index, (name, done, total) in enumerate(p.categories[:90])),
        [("▶️ К следующему товару", Inv(a="go", i=callback_data.i))]))


@router.callback_query(Inv.filter(F.a == "tocat"))
async def open_category(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    await _ensure_open(session, user, callback_data.i)
    p = await inv.progress(session, callback_data.i)
    name = p.categories[callback_data.p][0]
    await go(cb, state, session, user, await inv.first_in_category(session, callback_data.i, name))


@router.callback_query(Inv.filter(F.a == "cat?"))
async def finish_category(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    item = await inv.get_item(session, user.club_id, callback_data.i)
    await _ensure_open(session, user, item.session_id)
    p = await inv.progress(session, item.session_id)
    done, total = next((d, t) for name, d, t in p.categories if name == item.category_name)
    if done == total:
        following = await inv.next_item(session, item.session_id, item.position)
        await go(cb, state, session, user, following, f"☑️ {h(item.category_name)}: готово", item.session_id)
        return
    await show(cb, state, f"☑️ <b>{h(item.category_name)}</b>: не посчитано {total - done} из {total}.\n"
                          "Отметить их пропущенными? Остаток по ним не изменится, вернуться можно в любой момент.",
               kb([(f"Да, пропустить {total - done}", Inv(a="cat!", i=item.id))],
                  [("⬅️ Продолжить подсчёт", Inv(a="open", i=item.id))]))


@router.callback_query(Inv.filter(F.a == "cat!"))
async def finish_category_yes(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession,
                              user: User):
    item = await inv.get_item(session, user.club_id, callback_data.i)
    count = await inv.skip_category(session, user.club_id, item.session_id, item.category_name)
    await session.commit()
    following = await inv.next_item(session, item.session_id, item.position)
    await go(cb, state, session, user, following,
             f"☑️ {h(item.category_name)}: завершена, пропущено {count}", item.session_id)


@router.callback_query(Inv.filter(F.a == "list"))
async def counted_list(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    await _ensure_open(session, user, callback_data.i)
    items, total = await inv.items_page(session, callback_data.i, "counted", callback_data.p)
    text = (f"✏️ <b>Введённые значения</b> · {total}{pages(callback_data.p, total)}\nВыберите, что пересчитать:"
            if total else "Пока ничего не введено.")
    await show(cb, state, text, kb(
        *([(f"{i.product_name}: {fmt_qty(i.actual_qty)} ({fmt_qty(i.difference, sign=True)})",
            Inv(a="open", i=i.id))] for i in items),
        pager(callback_data.p, total, lambda p: Inv(a="list", i=callback_data.i, p=p)),
        [("▶️ К следующему товару", Inv(a="go", i=callback_data.i))]))


# ---------- завершение ----------

async def summary(event, state: FSMContext, session: AsyncSession, user: User, session_id: int, note: str = "") -> None:
    await _ensure_open(session, user, session_id)
    await reset(state)
    r = await inv.result(session, user.club_id, session_id)
    p = await inv.progress(session, session_id)
    lines = [note, ""] if note else []
    lines += [
        f"🏁 <b>Инвентаризация №{r.inventory.number}: предварительный итог</b>", "",
        f"Посчитано <b>{len(r.counted)}</b> из {len(r.items)}",
        f"🔻 Недостача: {len(r.shortages)} поз., {fmt_money(r.shortage_cost, cur(user))}",
        f"🔺 Излишки: {len(r.surpluses)} поз., {fmt_money(r.surplus_cost, cur(user))}",
    ]
    if p.pending or p.skipped:
        lines += ["", f"⚠️ Осталось: не посчитано {p.pending}, пропущено {p.skipped}. "
                      "Остаток по ним не изменится."]
    lines += ["", "ℹ️ Есть отчёт о продажах за период? Внесите их до завершения — фото отчёта или вручную: "
                  "так сверка отделит продажи от потерь."]
    await show(event, state, "\n".join(lines), kb(
        [(f"▶️ Считать дальше ({p.pending})", Inv(a="go", i=session_id))] if p.pending else None,
        [(f"⏭ К пропущенным ({p.skipped})", Inv(a="skipped", i=session_id))] if p.skipped else None,
        [("✏️ Исправить", Inv(a="list", i=session_id)), ("💬 Комментарий", Inv(a="note", i=session_id))],
        [("🛒 Внести продажи", Op(a="open", k="sale"))],
        [("🏁 Завершить и сохранить", Inv(a="done?", i=session_id))] if p.counted else None,
        [("🚫 Отменить инвентаризацию", Inv(a="cancel?", i=session_id))]))


@router.callback_query(Inv.filter(F.a == "sum"))
async def open_summary(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    await summary(cb, state, session, user, callback_data.i)


@router.callback_query(Inv.filter(F.a == "done?"))
async def ask_complete(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    await _ensure_open(session, user, callback_data.i)
    p = await inv.progress(session, callback_data.i)
    rest = p.total - p.counted
    await show(cb, state,
               f"🏁 <b>Завершить инвентаризацию?</b>\n\nРасчётный остаток {p.counted} товаров станет равен "
               "фактическому. Изменить результат после этого нельзя."
               + (f"\n\n⚠️ Не посчитано: {rest}." if rest else ""),
               kb([("✅ Да, завершить", Inv(a="done!", i=callback_data.i))],
                  [("⬅️ Нет, вернуться", Inv(a="sum", i=callback_data.i))]))


@router.callback_query(Inv.filter(F.a == "done!"))
async def complete(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    row = await inv.complete(session, user.club_id, user.id, callback_data.i)
    await session.commit()
    await reset(state)
    r = await inv.result(session, user.club_id, row.id)
    await show(cb, state, clip(text_report.inventory_report(r).split("\n")), report_kb(row.id), keep=True)


@router.callback_query(Inv.filter(F.a == "cancel?"))
async def ask_cancel(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    await _ensure_open(session, user, callback_data.i)
    p = await inv.progress(session, callback_data.i)
    await show(cb, state, f"🚫 <b>Отменить инвентаризацию?</b>\n\nПосчитано {p.counted} позиций. Остатки не изменятся, "
                          "введённые значения останутся в истории, но продолжить будет нельзя.",
               kb([("⬅️ Нет, вернуться", Nav(to="inventory"))],
                  [("🚫 Да, отменить", Inv(a="cancel!", i=callback_data.i))]))


@router.callback_query(Inv.filter(F.a == "cancel!"))
async def cancel(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    row = await inv.cancel(session, user.club_id, user.id, callback_data.i)
    await session.commit()
    await reset(state)
    await show(cb, state, f"🚫 Инвентаризация №{row.number} отменена. Она сохранена в истории.",
               kb([("📋 К инвентаризации", Nav(to="inventory"))]))


# ---------- комментарий ----------

@router.callback_query(Inv.filter(F.a == "note"))
async def ask_comment(cb: CallbackQuery, callback_data: Inv, state: FSMContext, session: AsyncSession, user: User):
    await inv.get(session, user.club_id, callback_data.i)
    await state.set_state(Count.comment)
    await state.update_data(note=callback_data.i)
    # Отчёт остаётся в чате, поэтому вопрос — отдельным сообщением.
    sent = await cb.message.answer("💬 Напишите комментарий к инвентаризации (попадёт в отчёт):")
    await state.update_data(_scr=sent.message_id)


@router.message(Count.comment, INPUT)
async def save_comment(message: Message, state: FSMContext, session: AsyncSession, user: User):
    session_id = (await state.get_data())["note"]
    await inv.set_comment(session, user.club_id, user.id, session_id, message.text)
    await session.commit()
    row = await inv.get(session, user.club_id, session_id)
    if row.status == "in_progress":
        await summary(message, state, session, user, session_id, "💬 Комментарий сохранён.")
        return
    await reset(state)
    r = await inv.result(session, user.club_id, session_id)
    await show(message, state, clip(text_report.inventory_report(r).split("\n")), report_kb(session_id), keep=True)
