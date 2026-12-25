"""Сборка и запуск бота."""
import asyncio
import logging
import logging.handlers
import os
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError, TelegramUnauthorizedError
from aiogram.fsm.storage.memory import SimpleEventIsolation
from aiogram.types import BotCommand, CallbackQuery, ErrorEvent
from aiogram.utils.token import TokenValidationError, validate_token
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.handlers import build_router
from app.bot.middlewares import ContextMiddleware
from app.bot.storage import PostgresStorage
from app.config import Settings, get_settings
from app.db.models import Club, User
from app.db.session import make_engine, make_sessionmaker

log = logging.getLogger("bot")


class SecretFormatter(logging.Formatter):
    """Токен бота не должен попасть в журнал даже в тексте сетевой ошибки."""

    def __init__(self, secret: str):
        super().__init__("%(asctime)s %(levelname)s %(name)s: %(message)s")
        self.secret = secret

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        return text.replace(self.secret, "***") if self.secret else text


def setup_logging(settings: Settings) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if settings.log_dir:
        Path(settings.log_dir).mkdir(parents=True, exist_ok=True)
        handlers.append(logging.handlers.RotatingFileHandler(
            os.path.join(settings.log_dir, "bot.log"), maxBytes=5_000_000, backupCount=5, encoding="utf-8"))
    for handler in handlers:
        handler.setFormatter(SecretFormatter(settings.bot_token.get_secret_value()))
    logging.basicConfig(level=settings.log_level.upper(), handlers=handlers, force=True)


async def bootstrap(sessions: async_sessionmaker[AsyncSession], settings: Settings) -> None:
    """Первый запуск: создаёт клуб и администраторов из ADMIN_IDS. Повторный — ничего не портит."""
    async with sessions.begin() as session:
        await session.execute(select(func.pg_advisory_xact_lock(741_852)))
        club = await session.scalar(select(Club).order_by(Club.id).limit(1))
        if club is None:
            club = Club(name=settings.club_name, timezone=settings.timezone, currency=settings.currency)
            session.add(club)
            await session.flush()
            log.info("Создан клуб «%s»", club.name)
        for telegram_id in settings.admin_ids:
            user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
            if user is None:
                session.add(User(club_id=club.id, telegram_id=telegram_id, full_name="Администратор", role="admin"))
            else:
                user.is_active, user.role = True, "admin"
        await session.flush()
        if not await session.scalar(select(func.count()).select_from(User).where(User.is_active)):
            log.warning("Нет ни одного пользователя: укажите ADMIN_IDS в .env и перезапустите бота")


async def on_error(event: ErrorEvent) -> bool:
    log.error("Необработанная ошибка в обновлении %s", event.update.update_id, exc_info=event.exception)
    target = event.update.message or event.update.callback_query
    if target is None or not target.from_user:
        return True
    text = "⚠️ Произошла ошибка, операция не записана. Ранее сохранённые данные не пострадали. Попробуйте ещё раз."
    try:
        if isinstance(target, CallbackQuery):
            if target.message and target.message.chat.type == "private":
                await target.bot.send_message(target.message.chat.id, text)
        elif target.chat.type == "private":
            await target.answer(text)
    except Exception:
        log.exception("Не удалось сообщить об ошибке")
    return True


def build_dispatcher(sessions: async_sessionmaker[AsyncSession]) -> Dispatcher:
    # Изоляция событий: сообщения одного пользователя обрабатываются строго по очереди.
    dispatcher = Dispatcher(storage=PostgresStorage(sessions), events_isolation=SimpleEventIsolation())
    context = ContextMiddleware(sessions)
    dispatcher.message.outer_middleware(context)
    dispatcher.callback_query.outer_middleware(context)
    dispatcher.include_router(build_router())
    dispatcher.errors.register(on_error)
    return dispatcher


async def run() -> None:
    settings = get_settings()
    setup_logging(settings)
    token = settings.bot_token.get_secret_value()
    if not token:
        raise SystemExit("Не задан BOT_TOKEN. Получите токен у @BotFather и впишите его в .env")
    try:
        validate_token(token)
    except TokenValidationError:
        raise SystemExit("BOT_TOKEN неверного формата. Скопируйте его из @BotFather целиком") from None
    engine = make_engine(settings.database_url)
    sessions = make_sessionmaker(engine)
    await bootstrap(sessions, settings)
    bot = Bot(token, default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True),
              session=AiohttpSession(proxy=settings.telegram_proxy or None))
    try:
        await bot.set_my_commands([
            BotCommand(command="menu", description="Главное меню"),
            BotCommand(command="help", description="Как пользоваться"),
            BotCommand(command="cancel", description="Выйти из текущего ввода"),
        ])
        log.info("Бот запущен")
        await build_dispatcher(sessions).start_polling(bot, allowed_updates=["message", "callback_query"])
    except TelegramUnauthorizedError:
        raise SystemExit("Telegram не принял BOT_TOKEN. Проверьте токен в .env") from None
    except TelegramNetworkError as error:
        raise SystemExit(f"Нет связи с Telegram: {error}. При блокировке задайте TELEGRAM_PROXY") from None
    finally:
        await bot.session.close()
        await engine.dispose()


def main() -> None:
    asyncio.run(run())
