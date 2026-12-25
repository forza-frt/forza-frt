from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Nav
from app.bot.handlers import products
from app.bot.ui import INPUT, h, kb, main_menu, reset, show
from app.db.models import User
from app.errors import DomainError
from app.services import catalog, inventory

router = Router(name="common")
fallback = Router(name="fallback")

HELP = (
    "<b>Как пользоваться</b>\n\n"
    "📋 <b>Инвентаризация</b> — бот показывает товары по одному, вы отправляете число. "
    "Можно считать упаковками: <code>2*24+5</code>. Любое название или штрихкод сразу открывает нужную позицию. "
    "Всё сохраняется после каждого товара, продолжить можно в любой момент.\n\n"
    "📥 🗑 <b>Поступление и списание</b> — выберите товар, введите количество, проведите операцию.\n\n"
    "📷 <b>Фото чека, скриншот или пересланное сообщение</b> — просто отправьте сюда. "
    "Бот распознает строки и покажет их на проверку, без подтверждения учёт не меняется.\n\n"
    "🔍 <b>Быстрый поиск</b> — напишите название товара в любой момент.\n\n"
    "⚠️ <b>Продажи Colizeum автоматически не поступают.</b> Их можно внести вручную (карточка товара → 🛒) "
    "или из фото отчёта. Иначе недостача на инвентаризации включает и проданный товар.\n\n"
    "/menu — главное меню · /cancel — выйти из текущего ввода"
)


@router.message(CommandStart())
@router.message(Command("menu", "cancel"))
async def start(message: Message, state: FSMContext, session: AsyncSession, user: User):
    await reset(state)
    lines = [f"<b>{h(user.club.name)}</b> · складской учёт"]
    current = await inventory.active(session, user.club_id)
    if current:
        progress = await inventory.progress(session, current.id)
        lines.append(f"\n⏳ Не завершена инвентаризация №{current.number}: {progress.done} из {progress.total}.")
    elif not (await catalog.list_products(session, user.club_id))[1]:
        lines.append("\nКаталог пуст. Начните с «📦 Товары» → импорт из Excel или добавление списком.")
    lines.append("\nВыберите раздел в меню ниже. Подсказки: /help")
    await message.answer("\n".join(lines), reply_markup=main_menu())
    if current:
        await message.answer("Продолжить?", reply_markup=kb([("▶️ К инвентаризации", Nav(to="inventory"))]))


@router.message(Command("help"))
async def help_(message: Message):
    await message.answer(HELP, reply_markup=main_menu())


@fallback.message(INPUT)
async def quick_search(message: Message, state: FSMContext, session: AsyncSession, user: User):
    """Текст вне диалога — быстрый поиск товара."""
    await products.search(message, state, session, user, message.text)


@fallback.message(F.document)
async def unsupported(message: Message):
    raise DomainError("Такой файл не поддерживается. Подойдут фото или скриншот (JPG, PNG) либо каталог в .xlsx.")


@fallback.message()
async def unknown(message: Message, state: FSMContext):
    await show(message, state, "Не понял сообщение. Отправьте название товара, фото чека или выберите раздел в меню.",
               keep=True)


@fallback.callback_query(F.data)
async def stale(cb: CallbackQuery, toast):
    toast("Эта кнопка устарела. Откройте раздел заново из меню.", alert=True)
