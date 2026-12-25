"""История: инвентаризации, операции, движения, действия пользователей."""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Hist, Nav
from app.bot.handlers.inventory import report_kb
from app.bot.ui import M_HISTORY, PAGE, clip, cur, h, kb, pager, pages, reset, show
from app.db.models import (
    MOVEMENT_TYPES,
    WRITEOFF_REASONS,
    AuditLog,
    InventorySession,
    StockReceipt,
    StockWriteoff,
    Supplier,
    User,
)
from app.errors import DomainError
from app.reports import text as text_report
from app.services import inventory, stock
from app.services.audit import ACTIONS
from app.services.numbers import fmt_dt, fmt_money, fmt_qty

router = Router(name="history")
ICONS = {"in_progress": "⏳", "completed": "✅", "cancelled": "🚫"}


@router.message(F.text == M_HISTORY)
async def open_message(message: Message, state: FSMContext):
    await home(message, state)


@router.callback_query(Nav.filter(F.to == "history"))
async def open_button(cb: CallbackQuery, state: FSMContext):
    await home(cb, state)


async def home(event, state: FSMContext) -> None:
    await reset(state)
    await show(event, state, "🕘 <b>История</b>\n\nЗаписи не удаляются: ошибочную операцию можно сторнировать, "
                             "и обе записи останутся в журнале.", kb(
        [("📋 Инвентаризации", Hist(a="invs"))],
        [("📥 Поступления", Hist(a="recs")), ("🗑 Списания", Hist(a="wos"))],
        [("📜 Все движения", Hist(a="moves")), ("👤 Действия", Hist(a="audit"))]))


async def _page(session: AsyncSession, model, club_id: int, page: int, order):
    total = await session.scalar(select(func.count()).select_from(model).where(model.club_id == club_id)) or 0
    rows = await session.scalars(
        select(model).where(model.club_id == club_id).order_by(order.desc()).offset(page * PAGE).limit(PAGE))
    return list(rows), total


BACK = [("⬅️ К истории", Nav(to="history"))]


@router.callback_query(Nav.filter(F.to == "hist_inv"))
@router.callback_query(Hist.filter(F.a == "invs"))
async def inventories(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, callback_data):
    page = getattr(callback_data, "p", 0)
    rows, total = await _page(session, InventorySession, user.club_id, page, InventorySession.number)
    await show(cb, state, f"📋 <b>Инвентаризации</b> · {total}{pages(page, total)}"
               + ("" if total else "\n\nПока не проводились."), kb(
        *([(f"{ICONS[r.status]} №{r.number} · {fmt_dt(r.started_at, user.club.timezone, time=False)} · "
            f"{r.scope_name or 'полная'}", Hist(a="inv", i=r.id))] for r in rows),
        pager(page, total, lambda p: Hist(a="invs", p=p)), BACK))


@router.callback_query(Hist.filter(F.a == "inv"))
async def inventory_card(cb: CallbackQuery, callback_data: Hist, state: FSMContext, session: AsyncSession, user: User):
    r = await inventory.result(session, user.club_id, callback_data.i)
    markup = kb([("▶️ К инвентаризации", Nav(to="inventory"))], [("⬅️ К списку", Hist(a="invs"))]) \
        if r.inventory.status == "in_progress" else report_kb(callback_data.i)
    if r.inventory.status != "in_progress":
        markup.inline_keyboard += kb([("⬅️ К списку", Hist(a="invs"))]).inline_keyboard
    await show(cb, state, clip(text_report.inventory_report(r).split("\n")), markup)


@router.callback_query(Hist.filter(F.a == "recs"))
async def receipts(cb: CallbackQuery, callback_data: Hist, state: FSMContext, session: AsyncSession, user: User):
    rows, total = await _page(session, StockReceipt, user.club_id, callback_data.p, StockReceipt.id)
    await show(cb, state, f"📥 <b>Поступления</b> · {total}{pages(callback_data.p, total)}"
               + ("" if total else "\n\nПока не было."), kb(
        *([(f"{'↩️ ' if r.reversed_at else ''}№{r.id} · {fmt_dt(r.created_at, user.club.timezone, time=False)} · "
            f"{len(r.items)} поз. · {fmt_money(r.total_cost, cur(user))}", Hist(a="rec", i=r.id))] for r in rows),
        pager(callback_data.p, total, lambda p: Hist(a="recs", p=p)), BACK))


@router.callback_query(Hist.filter(F.a == "wos"))
async def writeoffs(cb: CallbackQuery, callback_data: Hist, state: FSMContext, session: AsyncSession, user: User):
    rows, total = await _page(session, StockWriteoff, user.club_id, callback_data.p, StockWriteoff.id)
    await show(cb, state, f"🗑 <b>Списания</b> · {total}{pages(callback_data.p, total)}"
               + ("" if total else "\n\nПока не было."), kb(
        *([(f"{'↩️ ' if r.reversed_at else ''}{fmt_dt(r.created_at, user.club.timezone, time=False)} · "
            f"{r.product_name} −{fmt_qty(r.quantity)}", Hist(a="wo", i=r.id))] for r in rows),
        pager(callback_data.p, total, lambda p: Hist(a="wos", p=p)), BACK))


async def _name(session: AsyncSession, user_id: int | None) -> str:
    person = await session.get(User, user_id) if user_id else None
    return h(person.full_name or str(person.telegram_id)) if person else "—"


async def _document(session: AsyncSession, user: User, model, row_id: int):
    row = await session.scalar(select(model).where(model.club_id == user.club_id, model.id == row_id))
    if row is None:
        raise DomainError("Запись не найдена.")
    return row


async def _reversed(session: AsyncSession, user: User, row) -> list[str]:
    if not row.reversed_at:
        return []
    return ["", f"↩️ Сторнировано {fmt_dt(row.reversed_at, user.club.timezone)} · "
                f"{await _name(session, row.reversed_by)}"]


@router.callback_query(Hist.filter(F.a == "rec"))
async def receipt_card(cb: CallbackQuery, callback_data: Hist, state: FSMContext, session: AsyncSession, user: User):
    row = await _document(session, user, StockReceipt, callback_data.i)
    currency = cur(user)
    lines = [f"📥 <b>Поступление №{row.id}</b>",
             f"{fmt_dt(row.created_at, user.club.timezone)} · {await _name(session, row.user_id)}", ""]
    lines += [f"• {h(i.product_name)} — {fmt_qty(i.quantity)} {i.unit} × {fmt_money(i.purchase_price, currency)} = "
              f"{fmt_money(i.total_cost, currency)}" for i in row.items]
    lines += ["", f"Итого: <b>{fmt_money(row.total_cost, currency)}</b>"]
    if row.supplier_id:
        lines.append(f"Поставщик: {h((await session.get(Supplier, row.supplier_id)).name)}")
    if row.comment:
        lines.append(f"💬 {h(row.comment)}")
    lines += await _reversed(session, user, row)
    await show(cb, state, clip(lines), kb(
        [("↩️ Сторнировать", Hist(a="unrec?", i=row.id))] if not row.reversed_at else None,
        [("⬅️ К списку", Hist(a="recs"))]))


@router.callback_query(Hist.filter(F.a == "wo"))
async def writeoff_card(cb: CallbackQuery, callback_data: Hist, state: FSMContext, session: AsyncSession, user: User):
    row = await _document(session, user, StockWriteoff, callback_data.i)
    lines = [f"🗑 <b>Списание №{row.id}</b>",
             f"{fmt_dt(row.created_at, user.club.timezone)} · {await _name(session, row.user_id)}", "",
             f"{h(row.product_name)} — <b>{fmt_qty(row.quantity)} {row.unit}</b>",
             f"Причина: {WRITEOFF_REASONS[row.reason]}", f"Стоимость: {fmt_money(row.total_cost, cur(user))}"]
    if row.comment:
        lines.append(f"💬 {h(row.comment)}")
    lines += await _reversed(session, user, row)
    await show(cb, state, clip(lines), kb(
        [("↩️ Сторнировать", Hist(a="unwo?", i=row.id))] if not row.reversed_at else None,
        [("⬅️ К списку", Hist(a="wos"))]))


@router.callback_query(Hist.filter(F.a.in_({"unrec?", "unwo?"})))
async def ask_reverse(cb: CallbackQuery, callback_data: Hist, state: FSMContext):
    kind = callback_data.a[2:-1]
    what = "поступление" if kind == "rec" else "списание"
    await show(cb, state, f"↩️ Сторнировать {what} №{callback_data.i}?\n\nОстаток вернётся обратной записью, "
                          "сама операция останется в истории с пометкой.",
               kb([("⬅️ Нет", Hist(a=kind, i=callback_data.i)),
                   ("↩️ Да, сторнировать", Hist(a=f"un{kind}!", i=callback_data.i))]))


@router.callback_query(Hist.filter(F.a.in_({"unrec!", "unwo!"})))
async def reverse(cb: CallbackQuery, callback_data: Hist, state: FSMContext, session: AsyncSession, user: User, toast):
    if callback_data.a == "unrec!":
        await stock.reverse_receipt(session, user.club_id, user.id, callback_data.i)
        view = receipt_card
    else:
        await stock.reverse_writeoff(session, user.club_id, user.id, callback_data.i)
        view = writeoff_card
    await session.commit()
    toast("Сторнировано, остаток обновлён")
    await view(cb, callback_data, state, session, user)


@router.callback_query(Hist.filter(F.a == "moves"))
async def movements(cb: CallbackQuery, callback_data: Hist, state: FSMContext, session: AsyncSession, user: User):
    rows, total = await stock.product_movements(session, user.club_id, page=callback_data.p)
    lines = [f"📜 <b>Все движения</b> · {total}{pages(callback_data.p, total, 10)}", ""]
    lines += [f"{fmt_dt(m.created_at, user.club.timezone)} · {MOVEMENT_TYPES[m.type]}\n   {h(name)} "
              f"<b>{fmt_qty(m.quantity, sign=True)}</b> → {fmt_qty(m.balance_after)} {unit}" for m, name, unit in rows]
    await show(cb, state, clip(lines) if rows else "📜 Движений ещё не было.",
               kb(pager(callback_data.p, total, lambda p: Hist(a="moves", p=p), 10), BACK))


@router.callback_query(Hist.filter(F.a == "audit"))
async def audit_log(cb: CallbackQuery, callback_data: Hist, state: FSMContext, session: AsyncSession, user: User):
    rows, total = await _page(session, AuditLog, user.club_id, callback_data.p, AuditLog.id)
    lines = [f"👤 <b>Действия</b> · {total}{pages(callback_data.p, total)}", ""]
    for r in rows:
        d = r.details
        what = d.get("name") or (f"№{d['number']}" if "number" in d else f"№{r.entity_id}" if r.entity_id else "")
        change = f": {d['old'] or '—'} → {d['new'] or '—'}" if "old" in d and "new" in d else ""
        lines.append(f"{fmt_dt(r.created_at, user.club.timezone)} · {await _name(session, r.user_id)}\n"
                     f"   {ACTIONS[r.action]} {h(str(what))}{h(change[:120])}")
    await show(cb, state, clip(lines), kb(pager(callback_data.p, total, lambda p: Hist(a="audit", p=p)), BACK))
