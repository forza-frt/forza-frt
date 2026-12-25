"""Выбор товара: поиск по названию/штрихкоду или через категории. Используется всеми операциями."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Pk
from app.bot.ui import INPUT, PAGE, grid, h, kb, pager, pages, show
from app.db.models import Product, User
from app.services import catalog
from app.services.numbers import fmt_qty

router = Router(name="picker")


class Pick(StatesGroup):
    search = State()


@dataclass(frozen=True)
class Target:
    title: str
    on_pick: Callable[..., Awaitable[None]]  # (event, state, session, user, product)
    on_back: Callable[..., Awaitable[None]]  # (event, state, session, user)


TARGETS: dict[str, Target] = {}


async def category_buttons(session: AsyncSession, club_id: int, make) -> list[list]:
    """Кнопки категорий с числом активных товаров; make(category_id) → CallbackData."""
    counts = dict((await session.execute(
        select(Product.category_id, func.count()).where(Product.club_id == club_id, Product.is_active)
        .group_by(Product.category_id))).all())
    buttons = [(f"{c.name} · {counts[c.id]}", make(c.id))
               for c in await catalog.categories(session, club_id) if counts.get(c.id)]
    if counts.get(None):
        buttons.append((f"{catalog.NO_CATEGORY} · {counts[None]}", make(0)))
    return grid(buttons)


async def open_picker(event: Message | CallbackQuery, state: FSMContext, session: AsyncSession, user: User,
                      target: str) -> None:
    await state.set_state(Pick.search)
    await state.update_data(pick=target)
    rows = await category_buttons(session, user.club_id, lambda i: Pk(a="cat", i=i))
    text = (f"<b>{TARGETS[target].title}</b>\n\nВведите часть названия или штрихкод — или выберите категорию."
            if rows else "В каталоге пока нет товаров. Добавьте их в разделе «📦 Товары».")
    await show(event, state, text, kb(*rows, [("✖️ Назад", Pk(a="back"))]))


async def _list(event, state: FSMContext, title: str, items: list[Product], total: int, page: int, make) -> None:
    await show(event, state, f"<b>{h(title)}</b> · {total}{pages(page, total)}\nВыберите товар или введите название:",
               kb(*([(f"{p.name} · {fmt_qty(p.current_stock)}", Pk(a="prod", i=p.id))] for p in items),
                  pager(page, total, make), [("⬅️ К категориям", Pk(a="home"))]))


@router.callback_query(Pk.filter())
async def on_button(cb: CallbackQuery, callback_data: Pk, state: FSMContext, session: AsyncSession, user: User, toast):
    data = await state.get_data()
    target = TARGETS.get(data.get("pick", ""))
    if target is None:
        toast("Этот экран устарел. Откройте раздел заново.", alert=True)
        return
    if callback_data.a == "prod":
        product = await catalog.get_product(session, user.club_id, callback_data.i)
        await target.on_pick(cb, state, session, user, product)
    elif callback_data.a == "cat":
        name = (await catalog.get_category(session, user.club_id, callback_data.i)).name if callback_data.i \
            else catalog.NO_CATEGORY
        items, total = await catalog.list_products(session, user.club_id, "category", callback_data.i,
                                                   page=callback_data.p)
        await _list(cb, state, name, items, total, callback_data.p,
                    lambda p: Pk(a="cat", i=callback_data.i, p=p))
    elif callback_data.a == "find":
        query = data.get("query", "")
        items, total = await catalog.list_products(session, user.club_id, "search", query, page=callback_data.p)
        await _list(cb, state, f"Поиск: {query}", items, total, callback_data.p, lambda p: Pk(a="find", p=p))
    elif callback_data.a == "home":
        await open_picker(cb, state, session, user, data["pick"])
    else:
        await target.on_back(cb, state, session, user)


@router.message(Pick.search, INPUT)
async def on_search(message: Message, state: FSMContext, session: AsyncSession, user: User):
    data = await state.get_data()
    query = message.text.strip()[:100]
    items, total = await catalog.list_products(session, user.club_id, "search", query, size=PAGE)
    if total == 1:
        await TARGETS[data["pick"]].on_pick(message, state, session, user, items[0])
    elif total:
        await state.update_data(query=query)
        await _list(message, state, f"Поиск: {query}", items, total, 0, lambda p: Pk(a="find", p=p))
    else:
        await show(message, state, f"По запросу «{h(query)}» ничего не найдено. Введите другое название.",
                   kb([("⬅️ К категориям", Pk(a="home")), ("✖️ Назад", Pk(a="back"))]))


