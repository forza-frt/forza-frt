"""Отчёты и отправка в группу."""
from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Hist, Prod, Rep
from app.bot.ui import M_REPORTS, clip, kb, reset, show
from app.db.models import InventorySession, User
from app.errors import DomainError
from app.reports import excel, pdf
from app.reports import text as text_report
from app.services import audit, inventory
from app.services.analytics import month_bounds

router = Router(name="reports")


@router.message(F.text == M_REPORTS)
async def home(message: Message, state: FSMContext, session: AsyncSession, user: User):
    await reset(state)
    last = await session.scalar(select(InventorySession).where(
        InventorySession.club_id == user.club_id, InventorySession.status == "completed")
        .order_by(InventorySession.number.desc()).limit(1))
    now, before = (month_bounds(user.club.timezone, offset)[2] for offset in (0, -1))
    await show(message, state, "📄 <b>Отчёты</b>", kb(
        [(f"📋 Инвентаризация №{last.number}", Hist(a="inv", i=last.id))] if last else None,
        [("🕘 Все инвентаризации", Hist(a="invs"))],
        [("📦 Остатки и каталог · Excel", Prod(a="export"))],
        [(f"📜 Операции за {now} · Excel", Rep(a="month", i=0))],
        [(f"📜 Операции за {before} · Excel", Rep(a="month", i=1))]))


@router.callback_query(Rep.filter(F.a == "month"))
async def month(cb: CallbackQuery, callback_data: Rep, session: AsyncSession, user: User):
    start, end, title = month_bounds(user.club.timezone, -callback_data.i)
    content = await excel.period(session, user.club, start, end)
    await cb.message.answer_document(BufferedInputFile(content, f"Операции {title}.xlsx"),
                                     caption=f"📜 Движения, поступления и списания за {title}")


@router.callback_query(Rep.filter(F.a.in_({"xlsx", "pdf"})))
async def file(cb: CallbackQuery, callback_data: Rep, session: AsyncSession, user: User):
    r = await inventory.result(session, user.club_id, callback_data.i)
    build = excel.inventory_report if callback_data.a == "xlsx" else pdf.inventory_report
    await cb.message.answer_document(
        BufferedInputFile(build(r), f"Инвентаризация №{r.inventory.number}.{callback_data.a}"))


@router.callback_query(Rep.filter(F.a == "group"))
async def to_group(cb: CallbackQuery, callback_data: Rep, session: AsyncSession, user: User, toast):
    chat_id = user.club.group_chat_id
    if not chat_id:
        raise DomainError("Группа не подключена. Добавьте бота в группу клуба и отправьте там команду /bind")
    r = await inventory.result(session, user.club_id, callback_data.i)
    try:
        await cb.bot.send_message(chat_id, clip(text_report.inventory_report(r).split("\n")))
        await cb.bot.send_document(
            chat_id, BufferedInputFile(pdf.inventory_report(r), f"Инвентаризация №{r.inventory.number}.pdf"))
    except TelegramAPIError as error:
        raise DomainError("Не удалось отправить в группу. Проверьте, что бот в ней состоит и может писать.") from error
    audit.log(session, user.club_id, user.id, "report.group", r.inventory.id, number=r.inventory.number)
    await session.commit()
    toast(f"Отчёт отправлен в «{user.club.group_chat_title or 'группу'}»")
