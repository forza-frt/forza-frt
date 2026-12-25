"""Имитация Telegram: настоящий Dispatcher и обработчики, подменён только сетевой слой Bot API."""
import itertools
from dataclasses import dataclass, field
from datetime import UTC, datetime

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import (
    AnswerCallbackQuery,
    DeleteMessage,
    EditMessageText,
    GetFile,
    SendDocument,
    SendMessage,
)
from aiogram.types import (
    CallbackQuery,
    Chat,
    Document,
    File,
    InlineKeyboardMarkup,
    Message,
    MessageOriginUser,
    PhotoSize,
    Update,
    User,
)

BOT = User(id=42, is_bot=True, first_name="bot")


@dataclass
class Telegram(BaseSession):
    """Хранит чаты как «сервер»: сообщения, клавиатуры, файлы, всплывающие ответы."""

    chats: dict[int, dict[int, Message]] = field(default_factory=dict)
    files: dict[str, bytes] = field(default_factory=dict)
    documents: list[tuple[int, str, bytes]] = field(default_factory=list)
    toasts: list[str | None] = field(default_factory=list)
    ids: itertools.count = field(default_factory=lambda: itertools.count(100))
    fail_next_send: bool = False

    def __post_init__(self):
        super().__init__()

    async def close(self):
        pass

    async def stream_content(self, url, *args, **kwargs):
        yield self.files[url.rsplit("/", 1)[-1]]

    def store(self, chat_id: int, **kwargs) -> Message:
        kind = "private" if chat_id > 0 else "supergroup"
        chat = Chat(id=chat_id, type=kind, title=None if chat_id > 0 else "Группа клуба")
        message = Message(message_id=next(self.ids), date=datetime.now(UTC), chat=chat, **kwargs)
        self.chats.setdefault(chat_id, {})[message.message_id] = message
        return message

    async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109
        if isinstance(method, SendMessage):
            if self.fail_next_send:
                self.fail_next_send = False
                raise ConnectionError("сеть недоступна")
            assert 0 < len(method.text) <= 4096
            markup = method.reply_markup if isinstance(method.reply_markup, InlineKeyboardMarkup) else None
            return self.store(method.chat_id, text=method.text, from_user=BOT, reply_markup=markup).as_(bot)
        if isinstance(method, EditMessageText):
            assert 0 < len(method.text) <= 4096
            old = self.chats.get(method.chat_id, {}).get(method.message_id)
            if old is None or old.text is None:
                raise TelegramBadRequest(method, "message to edit not found")
            if old.text == method.text and old.reply_markup == method.reply_markup:
                raise TelegramBadRequest(method, "message is not modified")
            new = old.model_copy(update={"text": method.text, "reply_markup": method.reply_markup})
            self.chats[method.chat_id][method.message_id] = new
            return new.as_(bot)
        if isinstance(method, DeleteMessage):
            if self.chats.get(method.chat_id, {}).pop(method.message_id, None) is None:
                raise TelegramBadRequest(method, "message to delete not found")
            return True
        if isinstance(method, SendDocument):
            self.documents.append((method.chat_id, method.document.filename, method.document.data))
            return self.store(method.chat_id, from_user=BOT, caption=method.caption).as_(bot)
        if isinstance(method, AnswerCallbackQuery):
            self.toasts.append(method.text)
            return True
        if isinstance(method, GetFile):
            return File(file_id=method.file_id, file_unique_id="u", file_path=method.file_id)
        return True


class Client:
    """Пользователь: пишет сообщения и нажимает кнопки, которые реально видит."""

    def __init__(self, telegram: Telegram, dispatcher, user_id: int, chat_id: int | None = None):
        self.tg, self.dp, self.chat_id = telegram, dispatcher, chat_id or user_id
        self.bot = Bot("42:TEST", session=telegram, default=DefaultBotProperties(parse_mode="HTML"))
        self.user = User(id=user_id, is_bot=False, first_name=f"User{user_id}")
        self.updates = itertools.count(1)

    async def _feed(self, **kwargs):
        await self.dp.feed_update(self.bot, Update(update_id=next(self.updates), **kwargs))

    def compose(self, text: str | None = None, **kwargs) -> Message:
        return self.tg.store(self.chat_id, text=text, from_user=self.user, **kwargs)

    async def deliver(self, message: Message) -> None:
        await self._feed(message=message)

    async def send(self, text: str) -> str:
        await self.deliver(self.compose(text))
        return self.screen

    async def forward(self, text: str) -> str:
        origin = MessageOriginUser(date=datetime.now(UTC), sender_user=User(id=9, is_bot=False, first_name="Владелец"))
        await self.deliver(self.compose(text, forward_origin=origin))
        return self.screen

    async def photo(self, content: bytes, file_id: str = "photo") -> str:
        self.tg.files[file_id] = content
        await self.deliver(self.compose(photo=[PhotoSize(file_id=file_id, file_unique_id="p", width=9, height=9)]))
        return self.screen

    async def document(self, content: bytes, name: str, mime: str = "application/octet-stream") -> str:
        self.tg.files[name] = content
        await self.deliver(self.compose(document=Document(
            file_id=name, file_unique_id="d", file_name=name, mime_type=mime, file_size=len(content))))
        return self.screen

    @property
    def last(self) -> Message:
        return next((m for m in reversed(self.tg.chats[self.chat_id].values()) if m.from_user.is_bot), None)

    @property
    def screen(self) -> str:
        return (self.last.text or self.last.caption or "") if self.last else ""

    def buttons(self, message: Message | None = None) -> dict[str, str]:
        markup = (message or self.last).reply_markup
        return {b.text: b.callback_data for row in markup.inline_keyboard for b in row} if markup else {}

    async def press_data(self, message: Message, data: str) -> str:
        await self._feed(callback_query=CallbackQuery(
            id="1", from_user=self.user, chat_instance="1", message=message, data=data))
        return self.screen

    async def press(self, label: str) -> str:
        """Находит кнопку по части текста на последнем сообщении бота."""
        message = self.last
        found = [data for text, data in self.buttons(message).items() if label in text]
        assert found, f"Нет кнопки «{label}». Экран: {self.screen}\nКнопки: {list(self.buttons(message))}"
        return await self.press_data(message, found[0])
