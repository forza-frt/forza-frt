"""Рабочая группа клуба. Сообщения из неё — только черновики, проверка идёт в личном чате."""
from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Dr
from app.bot.handlers import drafts as private
from app.bot.ui import h, kb
from app.db.models import Club, User
from app.errors import DomainError
from app.services import audit, drafts

router = Router(name="group")
router.message.filter(F.chat.type.in_({"group", "supergroup"}))
router.callback_query.filter(F.message.chat.type.in_({"group", "supergroup"}))


@router.message(Command("bind"))
async def bind(message: Message, session: AsyncSession, user: User | None):
    if user is None or user.role != "admin":
        return
    owner = await session.scalar(select(Club).where(Club.group_chat_id == message.chat.id))
    if owner and owner.id != user.club_id:
        raise DomainError("Эта группа уже подключена к другому клубу.")
    club = await session.get(Club, user.club_id)
    club.group_chat_id, club.group_chat_title = message.chat.id, (message.chat.title or "")[:255]
    audit.log(session, club.id, user.id, "club.update", None, name="Группа", new=club.group_chat_title)
    await session.commit()
    await message.answer(f"✅ Группа подключена к учёту «{h(club.name)}».\nФото отчётов и сообщения о поступлениях или "
                         "списаниях я предложу проверить. Без подтверждения администратора в учёт ничего не попадёт.")


@router.message(F.migrate_to_chat_id)
async def migrated(message: Message, session: AsyncSession):
    """Группа стала супергруппой — у неё меняется id."""
    club = await session.scalar(select(Club).where(Club.group_chat_id == message.chat.id))
    if club:
        club.group_chat_id = message.migrate_to_chat_id
        await session.commit()


@router.message(private.IS_IMAGE | F.text.func(private.looks_like_operation))
async def offer(message: Message, session: AsyncSession):
    club = await session.scalar(select(Club).where(Club.group_chat_id == message.chat.id))
    if club is None:
        return
    is_text = bool(message.text)
    row = await drafts.create(session, club.id, kind="text" if is_text else "photo", text=message.text,
                              file_id=None if is_text else private.image_id(message),
                              sender=private.sender_name(message))
    await session.commit()
    await message.reply("📎 Похоже на складскую операцию. Проверить и внести?" if is_text
                        else "📎 Распознать товары на фото?",
                        reply_markup=kb([("🔎 Проверить", Dr(a="take", i=row.id)),
                                         ("✖️ Не нужно", Dr(a="no", i=row.id))]))


@router.callback_query(Dr.filter(F.a == "take"))
async def take(cb: CallbackQuery, callback_data: Dr, session: AsyncSession, user: User, toast):
    row = await drafts.get_open(session, user.club_id, callback_data.i)
    try:
        await cb.bot.send_message(user.telegram_id, f"📎 Черновик из группы «{h(cb.message.chat.title or '')}»",
                                  reply_markup=kb([("🔎 Открыть", Dr(a="view", i=row.id))]))
    except TelegramAPIError as error:
        raise DomainError("Сначала откройте личный чат с ботом и нажмите «Старт».") from error
    await cb.message.edit_text(f"🔎 На проверке у {h(user.full_name or 'администратора')}")
    toast("Черновик отправлен вам в личный чат")


@router.callback_query(Dr.filter(F.a == "no"))
async def dismiss(cb: CallbackQuery, callback_data: Dr, session: AsyncSession, user: User):
    await drafts.reject(session, user.club_id, user.id, callback_data.i)
    await session.commit()
    await cb.message.edit_text("✖️ Не внесено в учёт")
