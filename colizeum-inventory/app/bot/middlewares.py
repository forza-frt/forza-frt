"""Доступ по белому списку, сессия БД на обработчик, единая обработка ожидаемых ошибок."""
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.ui import Toast
from app.db.models import User
from app.errors import DomainError

log = logging.getLogger("bot.access")


class ContextMiddleware(BaseMiddleware):
    def __init__(self, sessions: async_sessionmaker[AsyncSession]):
        self.sessions = sessions

    async def __call__(self, handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
                       event: Message | CallbackQuery, data: dict[str, Any]) -> Any:
        sender = event.from_user
        toast = data["toast"] = Toast()
        async with self.sessions() as session:
            user = None
            if sender and not sender.is_bot:
                user = await session.scalar(select(User).where(User.telegram_id == sender.id, User.is_active))
            data["session"], data["user"] = session, user
            if user is None and not await self._stranger(event):
                return None
            try:
                return await handler(event, data)
            except DomainError as error:
                await session.rollback()
                if isinstance(event, Message):
                    await event.answer(f"⚠️ {error}", parse_mode=None)
                else:
                    toast(str(error), alert=True)
            finally:
                # Незафиксированное намеренно отбрасывается: обработчик обязан сделать commit до ответа об успехе.
                await session.rollback()
                if isinstance(event, CallbackQuery):
                    try:
                        await event.answer(toast.text, show_alert=toast.alert)
                    except TelegramAPIError:
                        pass  # нажатие устарело

    async def _stranger(self, event: Message | CallbackQuery) -> bool:
        """Посторонним разрешено одно: писать в группе клуба (сообщение станет лишь черновиком)."""
        if isinstance(event, CallbackQuery):
            log.warning("Отказ в доступе: telegram_id=%s (кнопка)", event.from_user.id)
            await event.answer("⛔ Нет доступа", show_alert=True)
            return False
        if event.chat.type != "private":
            return True
        log.warning("Отказ в доступе: telegram_id=%s", event.from_user.id if event.from_user else None)
        if event.from_user:
            await event.answer("⛔ Доступ только для сотрудников клуба.\n"
                               f"Ваш Telegram ID: <code>{event.from_user.id}</code> — передайте его администратору.")
        return False
