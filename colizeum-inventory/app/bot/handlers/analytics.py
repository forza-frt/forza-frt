from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import An, Prod
from app.bot.ui import M_ANALYTICS, bar, clip, cur, h, kb, reset, show
from app.db.models import WRITEOFF_REASONS, User
from app.services import analytics as stats
from app.services import catalog
from app.services.numbers import fmt_dt, fmt_money, fmt_qty

router = Router(name="analytics")
NO_DATA = "Пока недостаточно данных."
BACK = [("⬅️ К аналитике", An(a="home"))]


@router.message(F.text == M_ANALYTICS)
async def open_message(message: Message, state: FSMContext, session: AsyncSession, user: User):
    await home(message, state, session, user)


@router.callback_query(An.filter(F.a == "home"))
async def open_button(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    await home(cb, state, session, user)


async def home(event, state: FSMContext, session: AsyncSession, user: User) -> None:
    await reset(state)
    o, c = await stats.overview(session, user.club_id), cur(user)
    if not o.positions:
        await show(event, state, f"📊 <b>Аналитика</b>\n\n{NO_DATA} Сначала добавьте товары.")
        return
    lines = ["📊 <b>Аналитика</b>", "",
             f"📦 Товарных позиций: <b>{o.positions}</b>",
             f"💰 Запас по закупке (расчётный): <b>{fmt_money(o.stock_value, c)}</b>",
             f"🔻 Ниже минимума: {o.low_stock}", "",
             f"📋 Завершено инвентаризаций: <b>{o.inventories}</b>",
             f"🗑 Списано за всё время: {fmt_money(o.writeoffs_total, c)}"]
    if o.inventories:
        lines += [f"➖ Недостачи: {fmt_money(o.shortage_total, c)}", f"➕ Излишки: {fmt_money(o.surplus_total, c)}"]
    else:
        lines.append("Недостачи и излишки появятся после первой инвентаризации.")
    if o.without_price:
        lines += ["", f"⚠️ Без закупочной цены: {o.without_price} — их стоимость не учтена."]
    if o.negative:
        lines.append(f"⚠️ Отрицательный расчётный остаток: {o.negative} — нужна инвентаризация.")
    await show(event, state, "\n".join(lines), kb(
        [("📅 Сравнение месяцев", An(a="months")), ("📈 Динамика", An(a="trend"))],
        [("🔥 Наибольшие потери", An(a="loss")), ("🗑 Топ списаний", An(a="woff"))],
        [("🔻 Низкий остаток", An(a="low"))]))


@router.callback_query(An.filter(F.a == "months"))
async def months(cb: CallbackQuery, callback_data: An, state: FSMContext, session: AsyncSession, user: User):
    offset, c = -callback_data.p, cur(user)
    now = await stats.month(session, user.club_id, user.club.timezone, offset)
    before = await stats.month(session, user.club_id, user.club.timezone, offset - 1)
    lines = [f"📅 <b>{now.title.capitalize()}</b> и {before.title}", ""]
    if now.empty and before.empty:
        lines.append("За эти месяцы операций не было.")
    else:
        for label, key in (("📥 Поступления", "receipts"), ("🗑 Списания", "writeoffs"), ("🔻 Недостачи", "shortage"),
                           ("🔺 Излишки", "surplus")):
            a, b = getattr(now, key), getattr(before, key)
            if key in ("shortage", "surplus") and not (now.inventories and before.inventories):
                change = ""  # сравнивать не с чем: в одном из месяцев не было инвентаризации
            else:
                change = f" ({'+' if a > b else ''}{(a - b) * 100 / b:.0f}%)" if b else ""
            lines.append(f"{label}: <b>{fmt_money(a, c)}</b> ← {fmt_money(b, c)}{change}")
        lines.append(f"📋 Инвентаризаций: <b>{now.inventories}</b> ← {before.inventories}")
    await show(cb, state, "\n".join(lines), kb(
        [("⬅️ Раньше", An(a="months", p=callback_data.p + 1)),
         *([("Позже ➡️", An(a="months", p=callback_data.p - 1))] if callback_data.p else [])], BACK))


@router.callback_query(An.filter(F.a == "trend"))
async def trend(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    rows, c = await stats.dynamics(session, user.club_id), cur(user)
    lines = ["📈 <b>Динамика расхождений</b>", ""]
    if len(rows) < 2:
        lines.append("Для динамики нужны минимум две завершённые инвентаризации.")
    top = max((r[1] for r in rows), default=0)
    for row, short, over, differ, counted in rows:
        lines += [f"№{row.number} · {fmt_dt(row.closed_at, user.club.timezone, time=False)} · "
                  f"{h(row.scope_name or 'полная')}",
                  f"{bar(int(short), int(top))} −{fmt_money(short, c)} / +{fmt_money(over, c)}",
                  f"Расхождения: {differ} из {counted} ({100 * differ / counted if counted else 0:.0f}%)", ""]
    await show(cb, state, "\n".join(lines), kb(BACK))


@router.callback_query(An.filter(F.a == "loss"))
async def losses(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    rows = await stats.top_losses(session, user.club_id)
    lines = ["🔥 <b>Товары с наибольшими потерями</b>", "По недостачам всех завершённых инвентаризаций", ""]
    lines += [f"{n}. {h(name)} — −{fmt_qty(qty)} {unit}, <b>{fmt_money(cost, cur(user))}</b> ({times} раз)"
              for n, (name, unit, qty, cost, times) in enumerate(rows, 1)] or [NO_DATA]
    await show(cb, state, clip(lines), kb(BACK))


@router.callback_query(An.filter(F.a == "woff"))
async def writeoffs(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    rows, c = await stats.top_writeoffs(session, user.club_id), cur(user)
    lines = ["🗑 <b>Самые часто списываемые</b>", ""]
    if rows:
        lines += [f"{n}. {h(name)} — {times} раз, {fmt_qty(qty)} {unit}, <b>{fmt_money(cost, c)}</b>"
                  for n, (name, unit, times, qty, cost) in enumerate(rows, 1)]
        lines += ["", "<b>По причинам</b>"]
        lines += [f"• {WRITEOFF_REASONS[reason]}: {count}, {fmt_money(cost, c)}"
                  for reason, count, cost in await stats.writeoffs_by_reason(session, user.club_id)]
    else:
        lines.append(NO_DATA)
    await show(cb, state, clip(lines), kb(BACK))


@router.callback_query(An.filter(F.a == "low"))
async def low(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    items, total = await catalog.list_products(session, user.club_id, "low", size=30)
    lines = [f"🔻 <b>Низкий остаток</b> · {total}", ""]
    lines += [f"• {h(p.name)} — {fmt_qty(p.current_stock)} {p.unit} (мин. {fmt_qty(p.min_stock)})" for p in items]
    if not items:
        lines.append("Все товары выше минимума. Минимальный остаток задаётся в карточке товара.")
    await show(cb, state, clip(lines),
               kb([("📦 Открыть список", Prod(a="low"))] if items else None, BACK))
