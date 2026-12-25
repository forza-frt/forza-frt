"""Общие элементы интерфейса: меню, клавиатуры и «один экран» вместо ленты сообщений."""
import contextlib
import secrets
from dataclasses import dataclass
from html import escape as h
from typing import Any

from aiogram import F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from app.db.models import User

__all__ = ["h"]

PAGE = 8
M_INVENTORY, M_PRODUCTS = "📋 Инвентаризация", "📦 Товары"
M_RECEIPT, M_WRITEOFF = "📥 Поступление", "🗑 Списание"
M_ANALYTICS, M_HISTORY = "📊 Аналитика", "🕘 История"
M_REPORTS, M_SETTINGS = "📄 Отчёты", "⚙️ Настройки"
MENU = [[M_INVENTORY, M_PRODUCTS], [M_RECEIPT, M_WRITEOFF], [M_ANALYTICS, M_HISTORY], [M_REPORTS, M_SETTINGS]]
MENU_TEXTS = [text for row in MENU for text in row]

# Ввод в диалоге: кнопки меню и команды всегда работают как навигация, а не как данные.
INPUT = F.text & ~F.text.in_(MENU_TEXTS) & ~F.text.startswith("/")

SALES_WARNING = "⚠️ Продажи из Colizeum не поступают автоматически — расчётный остаток может быть неточным."


@dataclass
class Toast:
    """Всплывающий ответ на нажатие кнопки (отправляет middleware)."""
    text: str | None = None
    alert: bool = False

    def __call__(self, text: str, *, alert: bool = False) -> None:
        self.text, self.alert = text[:200], alert


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=text) for text in row] for row in MENU], resize_keyboard=True,
        is_persistent=True)


Button = tuple[str, CallbackData]


def kb(*rows: list[Button] | None) -> InlineKeyboardMarkup:
    """Пустые ряды и None пропускаются — удобно для условных кнопок."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=short(text, 60), callback_data=data.pack()) for text, data in row]
        for row in rows if row])


def grid(buttons: list[Button], width: int = 2) -> list[list[Button]]:
    return [buttons[i:i + width] for i in range(0, len(buttons), width)]


def pager(page: int, total: int, make, size: int = PAGE) -> list[Button]:
    """make(page) → CallbackData. Кнопки появляются, только когда есть куда листать."""
    row = []
    if page > 0:
        row.append(("⬅️", make(page - 1)))
    if (page + 1) * size < total:
        row.append(("➡️", make(page + 1)))
    return row


def pages(page: int, total: int, size: int = PAGE) -> str:
    count = max(1, -(-total // size))
    return f" · стр. {page + 1}/{count}" if count > 1 else ""


def short(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def clip(lines: list[str], limit: int = 3900) -> str:
    """Обрезка по целым строкам, чтобы не разорвать HTML-теги."""
    result, size = [], 0
    for line in lines:
        size += len(line) + 1
        if size > limit:
            result.append("…")
            break
        result.append(line)
    return "\n".join(result)


def new_key() -> str:
    return secrets.token_hex(6)


def bar(done: int, total: int, width: int = 10) -> str:
    filled = round(width * done / total) if total else 0
    return "▰" * filled + "▱" * (width - filled)


async def reset(state: FSMContext, **data: Any) -> None:
    """Сбрасывает диалог, сохраняя id экрана и непроведённые корзины операций."""
    old = await state.get_data()
    await state.set_state(None)
    await state.set_data({key: old[key] for key in ("_scr", "carts") if key in old} | data)


async def show(event: Message | CallbackQuery, state: FSMContext, text: str,
               markup: InlineKeyboardMarkup | None = None, *, keep: bool = False,
               wipe: bool = True) -> Message | None:
    """Показывает экран: по кнопке — правит сообщение, по вводу — заменяет старый экран новым.

    keep=True: сообщение остаётся в чате (итоги операций и отчёты). wipe=False: не удалять ввод пользователя.
    """
    result = None
    if isinstance(event, CallbackQuery):
        try:
            if isinstance(event.message, Message):
                await event.message.edit_text(text, reply_markup=markup)
                result = event.message
        except TelegramBadRequest as error:
            if "not modified" in str(error):
                result = event.message
        if result is None:  # старое сообщение или файл с подписью
            result = await event.bot.send_message(event.message.chat.id, text, reply_markup=markup)
    else:
        result = await event.answer(text, reply_markup=markup)
        old = (await state.get_data()).get("_scr")
        for message_id in {old, event.message_id if event.text and wipe else None} - {None}:
            with contextlib.suppress(TelegramBadRequest):
                await event.bot.delete_message(event.chat.id, message_id)
    await state.update_data(_scr=None if keep else result.message_id)
    return result


def cur(user: User) -> str:
    return user.club.currency
