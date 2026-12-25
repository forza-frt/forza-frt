from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Nav
from app.bot.callbacks import Set as St
from app.bot.ui import INPUT, M_SETTINGS, clip, h, kb, reset, show
from app.config import get_settings
from app.db.models import Club, User, utcnow
from app.errors import DomainError
from app.services import audit, backup, catalog, stock
from app.services.numbers import fmt_dt, fmt_qty

router = Router(name="settings")


class S(StatesGroup):
    club = State()
    user = State()
    category = State()


def _admin(user: User) -> None:
    if user.role != "admin":
        raise DomainError("Раздел доступен только администратору.")


@router.message(F.text == M_SETTINGS)
async def open_message(message: Message, state: FSMContext, user: User):
    await home(message, state, user)


@router.callback_query(Nav.filter(F.to == "settings"))
async def open_button(cb: CallbackQuery, state: FSMContext, user: User):
    await home(cb, state, user)


BACK = [("⬅️ К настройкам", Nav(to="settings"))]


async def home(event, state: FSMContext, user: User) -> None:
    await reset(state)
    club, admin = user.club, user.role == "admin"
    await show(event, state,
               f"⚙️ <b>Настройки</b>\n\nКлуб: <b>{h(club.name)}</b>\nЧасовой пояс: {club.timezone}\n"
               f"Валюта: {h(club.currency)}\nГруппа: {h(club.group_chat_title or 'не подключена')}\n"
               f"Продажи Colizeum: автоматически не поступают",
               kb([("📂 Категории", St(a="cats"))],
                  [("👥 Доступ", St(a="users")), ("💬 Группа", St(a="group"))] if admin else None,
                  [("🏷 Клуб", St(a="club")), ("🔎 Проверка учёта", St(a="check"))] if admin else None,
                  [("💾 Резервная копия", St(a="backup"))] if admin else None))


# ---------- категории ----------

@router.callback_query(St.filter(F.a == "cats"))
async def categories(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    await _categories(cb, state, session, user)


async def _categories(event, state: FSMContext, session: AsyncSession, user: User, note: str = "") -> None:
    await state.set_state(None)
    rows = await catalog.categories(session, user.club_id)
    await show(event, state, (f"{note}\n\n" if note else "")
               + "📂 <b>Категории</b>\n\nПорядок здесь — это порядок обхода при пересчёте.", kb(
        *([(c.name, St(a="cat", i=c.id))] for c in rows[:90]), [("➕ Добавить", St(a="newcat"))], BACK))


@router.callback_query(St.filter(F.a == "cat"))
async def category(cb: CallbackQuery, callback_data: St, state: FSMContext, session: AsyncSession, user: User):
    row = await catalog.get_category(session, user.club_id, callback_data.i)
    await show(cb, state, f"📂 <b>{h(row.name)}</b>", kb(
        [("⬆️ Выше", St(a="catup", i=row.id)), ("✏️ Переименовать", St(a="newcat", i=row.id))],
        [("🗄 В архив", St(a="catdel", i=row.id))], [("⬅️ К категориям", St(a="cats"))]))


@router.callback_query(St.filter(F.a.in_({"catup", "catdel"})))
async def category_action(cb: CallbackQuery, callback_data: St, state: FSMContext, session: AsyncSession, user: User):
    if callback_data.a == "catup":
        await catalog.move_category_up(session, user.club_id, callback_data.i)
    else:
        await catalog.archive_category(session, user.club_id, user.id, callback_data.i)
    await session.commit()
    await _categories(cb, state, session, user)


@router.callback_query(St.filter(F.a == "newcat"))
async def ask_category(cb: CallbackQuery, callback_data: St, state: FSMContext):
    await state.set_state(S.category)
    await state.update_data(category=callback_data.i)
    await show(cb, state, "Напишите новое название:" if callback_data.i else "Напишите название категории:",
               kb([("✖️ Отмена", St(a="cats"))]))


@router.message(S.category, INPUT)
async def save_category(message: Message, state: FSMContext, session: AsyncSession, user: User):
    category_id = (await state.get_data()).get("category")
    if category_id:
        row = await catalog.rename_category(session, user.club_id, user.id, category_id, message.text)
    else:
        row = await catalog.ensure_category(session, user.club_id, user.id, message.text)
    await session.commit()
    await _categories(message, state, session, user, f"✅ {h(row.name)}")


# ---------- клуб ----------

CLUB_FIELDS = {"name": "Название", "timezone": "Часовой пояс", "currency": "Валюта"}


@router.callback_query(St.filter(F.a == "club"))
async def club(cb: CallbackQuery, state: FSMContext, user: User):
    _admin(user)
    await show(cb, state, "🏷 Что изменить?", kb(
        *([(f"{title}: {getattr(user.club, key)}", St(a="clubset", v=key))] for key, title in CLUB_FIELDS.items()),
        BACK))


@router.callback_query(St.filter(F.a == "clubset"))
async def ask_club(cb: CallbackQuery, callback_data: St, state: FSMContext, user: User):
    _admin(user)
    await state.set_state(S.club)
    await state.update_data(field=callback_data.v)
    hint = " (например, Europe/Moscow или Asia/Yekaterinburg)" if callback_data.v == "timezone" else ""
    await show(cb, state, f"{CLUB_FIELDS[callback_data.v]}{hint}:", kb([("✖️ Отмена", St(a="club"))]))


@router.message(S.club, INPUT)
async def save_club(message: Message, state: FSMContext, session: AsyncSession, user: User):
    _admin(user)
    field, value = (await state.get_data())["field"], message.text.strip()
    if field == "timezone":
        try:
            ZoneInfo(value)
        except Exception as error:
            raise DomainError("Неизвестный часовой пояс. Пример: Europe/Moscow") from error
    elif not 1 <= len(value) <= (8 if field == "currency" else 120):
        raise DomainError("Слишком длинное значение.")
    row = await session.get(Club, user.club_id)
    audit.log(session, user.club_id, user.id, "club.update", None, name=CLUB_FIELDS[field],
              old=getattr(row, field), new=value)
    setattr(row, field, value)
    await session.commit()
    await home(message, state, user)


# ---------- доступ ----------

@router.callback_query(St.filter(F.a == "users"))
async def users(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    _admin(user)
    await _users(cb, state, session, user)


async def _users(event, state: FSMContext, session: AsyncSession, user: User) -> None:
    await state.set_state(None)
    rows = list(await session.scalars(
        select(User).where(User.club_id == user.club_id, User.is_active).order_by(User.id)))
    lines = ["👥 <b>Доступ к боту</b>", ""]
    lines += [f"• {h(u.full_name or 'без имени')} · <code>{u.telegram_id}</code> · "
              f"{'администратор' if u.role == 'admin' else 'сотрудник'}" for u in rows]
    lines += ["", "Сотрудник ведёт учёт и инвентаризацию, но не меняет доступ, клуб и группу."]
    await show(event, state, clip(lines), kb(
        *([(f"⛔ Отключить {u.full_name or u.telegram_id}", St(a="off?", i=u.id))] for u in rows if u.id != user.id),
        [("➕ Сотрудник", St(a="adduser", v="staff")), ("➕ Администратор", St(a="adduser", v="admin"))], BACK))


@router.callback_query(St.filter(F.a == "adduser"))
async def ask_user(cb: CallbackQuery, callback_data: St, state: FSMContext, user: User):
    _admin(user)
    await state.set_state(S.user)
    await state.update_data(role=callback_data.v)
    await show(cb, state, "Отправьте Telegram ID и имя через пробел, например:\n<code>123456789 Иван</code>\n\n"
                          "Свой ID человек увидит, если напишет этому боту.", kb([("✖️ Отмена", St(a="users"))]))


@router.message(S.user, INPUT)
async def save_user(message: Message, state: FSMContext, session: AsyncSession, user: User):
    _admin(user)
    telegram_id, _, name = message.text.strip().partition(" ")
    if not telegram_id.isdigit() or not 4 < len(telegram_id) < 16:
        raise DomainError("Telegram ID — это число, например 123456789.")
    role = (await state.get_data())["role"]
    row = await session.scalar(select(User).where(User.telegram_id == int(telegram_id)))
    if row and row.club_id != user.club_id:
        raise DomainError("Этот пользователь уже привязан к другому клубу.")
    if row is None:
        row = User(club_id=user.club_id, telegram_id=int(telegram_id))
        session.add(row)
    row.role, row.is_active, row.full_name = role, True, name.strip()[:255] or row.full_name or ""
    await session.flush()
    audit.log(session, user.club_id, user.id, "user.add", row.id, name=row.full_name or telegram_id, role=role)
    await session.commit()
    await _users(message, state, session, user)


@router.callback_query(St.filter(F.a.in_({"off?", "off!"})))
async def disable_user(cb: CallbackQuery, callback_data: St, state: FSMContext, session: AsyncSession, user: User):
    _admin(user)
    row = await session.scalar(select(User).where(User.club_id == user.club_id, User.id == callback_data.i))
    if row is None or row.id == user.id:
        raise DomainError("Нельзя отключить этого пользователя.")
    if row.telegram_id in get_settings().admin_ids:
        raise DomainError("Этот администратор задан в ADMIN_IDS на сервере — уберите его оттуда.")
    name = row.full_name or str(row.telegram_id)
    if callback_data.a == "off?":
        await show(cb, state, f"Отключить доступ: {h(name)}? История действий сохранится.",
                   kb([("⬅️ Нет", St(a="users")), ("⛔ Да, отключить", St(a="off!", i=row.id))]))
        return
    row.is_active = False
    audit.log(session, user.club_id, user.id, "user.disable", row.id, name=name)
    await session.commit()
    await _users(cb, state, session, user)


# ---------- группа, проверка, копия ----------

@router.callback_query(St.filter(F.a.in_({"group", "unbind"})))
async def group(cb: CallbackQuery, callback_data: St, state: FSMContext, session: AsyncSession, user: User):
    _admin(user)
    row = await session.get(Club, user.club_id)
    if callback_data.a == "unbind":
        audit.log(session, user.club_id, user.id, "club.update", None, name="Группа",
                  old=row.group_chat_title, new=None)
        row.group_chat_id = row.group_chat_title = None
        await session.commit()
    if row.group_chat_id:
        await show(cb, state, f"💬 Подключена группа «{h(row.group_chat_title or '')}».\n\nФото, а также сообщения о "
                              "поступлениях и списаниях бот предложит проверить. Сам он ничего в учёт не вносит.",
                   kb([("🔌 Отключить группу", St(a="unbind"))], BACK))
    else:
        await show(cb, state, "💬 <b>Как подключить группу клуба</b>\n\n1. В @BotFather: /setprivacy → ваш бот → "
                              "Disable (иначе бот не увидит сообщения).\n2. Добавьте бота в группу. Если он уже был "
                              "там — удалите и добавьте снова.\n3. Отправьте в группе команду /bind", kb(BACK))


@router.callback_query(St.filter(F.a == "check"))
async def check(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    _admin(user)
    rows = await stock.find_mismatches(session, user.club_id)
    lines = ["🔎 <b>Проверка учёта</b>", ""]
    if rows:
        lines.append("❌ Остаток не совпадает с журналом движений:")
        lines += [f"• {h(name)}: {fmt_qty(a)} ≠ {fmt_qty(b)}" for name, a, b in rows[:30]]
        lines.append("\nСообщите разработчику и сохраните резервную копию.")
    else:
        lines.append("✅ Остатки всех товаров совпадают с журналом движений.")
    await show(cb, state, clip(lines), kb(BACK))


@router.callback_query(St.filter(F.a == "backup"))
async def make_backup(cb: CallbackQuery, session: AsyncSession, user: User, toast):
    _admin(user)
    content = await backup.dump(get_settings().database_url)
    if len(content) > 49 * 1024 * 1024:
        raise DomainError("Копия больше 50 МБ — Telegram её не примет. Заберите файл с сервера из папки backups.")
    stamp = fmt_dt(utcnow(), user.club.timezone).replace(":", "-")
    await cb.message.answer_document(
        BufferedInputFile(content, f"colizeum {stamp}.dump"),
        caption="💾 Резервная копия базы. Храните её в надёжном месте: внутри все данные клуба.")
    audit.log(session, user.club_id, user.id, "backup.create", None, size=len(content))
    await session.commit()
