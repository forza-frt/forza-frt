"""Сценарии пользователя через настоящий Dispatcher: сообщения и нажатия видимых кнопок."""
from decimal import Decimal as D
from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy import func, select

from app.bot.ui import MENU_TEXTS
from app.db.models import (
    Attachment,
    AuditLog,
    Club,
    InventoryItem,
    InventorySession,
    Product,
    StockMovement,
    StockReceipt,
    StockWriteoff,
    User,
)
from app.db.session import make_engine, make_sessionmaker
from app.demo import demo_products
from app.services import catalog, stock
from app.services.catalog import NewProduct
from tests.conftest import ADMIN, STRANGER, URL, new_dispatcher
from tests.telegram import Client
from tests.test_files import REPORT, picture

GROUP = -100500


async def fill(db, *names, qty=10, price=50):
    for name in names or ("Кола 0.5 л", "Марс 50 г", "Твикс 50 г"):
        await catalog.create_product(db, 1, 1, NewProduct(
            name, "Товары", initial_stock=D(qty), purchase_price=D(price)))
    await db.commit()


async def value(db, query):
    await db.rollback()
    return await db.scalar(query)


async def stocks(db) -> dict[str, D]:
    await db.rollback()
    return dict((await db.execute(select(Product.name, Product.current_stock).order_by(Product.id))).all())


# ---------- доступ ----------

async def test_strangers_are_rejected(db, client, telegram):
    await fill(db)
    stranger = Client(telegram, client.dp, STRANGER)
    for text in ("/start", *MENU_TEXTS, "кола"):
        assert "Доступ только для сотрудников" in await stranger.send(text)
    assert str(STRANGER) in stranger.screen
    # Чужие кнопки не срабатывают, даже если callback_data угадан.
    await client.send("📋 Инвентаризация")
    data = client.buttons()["▶️ Полный пересчёт"]
    await stranger.press_data(client.last, data)
    assert telegram.toasts[-1] == "⛔ Нет доступа"
    assert await value(db, select(func.count()).select_from(InventorySession)) == 0


async def test_disabled_user_loses_access(db, client, telegram):
    await client.send("⚙️ Настройки")
    await client.press("Доступ")
    await client.press("➕ Сотрудник")
    assert "Иван" in await client.send("5555555 Иван")
    staff = Client(telegram, client.dp, 5555555)
    assert "складской учёт" in await staff.send("/start")
    await staff.send("⚙️ Настройки")
    assert not any("Доступ" in b or "копия" in b for b in staff.buttons())
    await staff.press_data(staff.last, "set:users:0:")  # подделанная кнопка
    assert "только администратору" in telegram.toasts[-1]
    await client.press("Отключить Иван")
    await client.press("Да, отключить")
    assert "Доступ только" in await staff.send("/start")


# ---------- инвентаризация ----------

async def test_full_inventory(db, client, telegram):
    await fill(db)
    await client.send("📋 Инвентаризация")
    assert "Кола" in await client.press("Полный пересчёт")
    assert "Учётный остаток (расчётный): <b>10 шт</b>" in client.screen
    assert "Марс" in await client.send("8")
    assert "недостача −2" in client.screen
    assert "нужно целое" in await client.send("1.5")
    assert "Нужно число" in await client.send("5 5")
    await client.press("Совпадает")
    assert "предварительный итог" in await client.send("2*5+1")
    # Исправление ошибки через список введённых.
    await client.press("Исправить")
    assert "Введено: <b>8</b>" in await client.press("Кола")
    await client.send("9")
    await client.press("💬 Комментарий")
    await client.send("Считал после смены")
    await client.press("Завершить и сохранить")
    assert await value(db, select(InventorySession.status)) == "in_progress"  # нужен второй шаг
    done = client.last
    data = client.buttons()["✅ Да, завершить"]
    report = await client.press("Да, завершить")
    for expected in ("Проверено: <b>3</b> из 3", "Недостача: <b>1</b> поз., 1 ед.", "Излишки: <b>1</b>", "50 ₽",
                     "Считал после смены", "Продажи за период в учёт не вносились"):
        assert expected in report
    await client.press_data(done, data)  # повторное нажатие
    assert "уже завершена" in telegram.toasts[-1]
    assert await stocks(db) == {"Кола 0.5 л": 9, "Марс 50 г": 10, "Твикс 50 г": 11}
    await client.press("Excel")
    await client.press_data(done, "rep:pdf:1")
    assert [name for _, name, _ in telegram.documents] == ["Инвентаризация №1.xlsx", "Инвентаризация №1.pdf"]


async def test_inventory_survives_restart(db, client, telegram):
    """Новый процесс (движок, диспетчер, хранилище) продолжает с того же места без потерь."""
    await fill(db)
    await client.send("📋 Инвентаризация")
    await client.press("Полный пересчёт")
    await client.send("7")
    engine = make_engine(URL)
    try:
        after = Client(telegram, new_dispatcher(make_sessionmaker(engine)), ADMIN)
        assert "Твикс" in await after.send("6")  # ввод идёт сразу, без команд
        await after.send("/start")
        assert "2 из 3" in await after.press("К инвентаризации")
        assert "Твикс" in await after.press("Продолжить")
        assert "предварительный итог" in await after.send("5")
        await after.press("Завершить и сохранить")
        await after.press("Да, завершить")
    finally:
        await engine.dispose()
    assert list((await stocks(db)).values()) == [7, 6, 5]


async def test_failure_does_not_lose_saved_count(db, client, telegram):
    """Обрыв сети сразу после ввода: число уже в базе, следующий ввод не попадает к чужому товару."""
    await fill(db)
    await client.send("📋 Инвентаризация")
    await client.press("Полный пересчёт")
    telegram.fail_next_send = True
    assert "Произошла ошибка" in await client.send("7")
    assert await value(db, select(InventoryItem.actual_qty).where(InventoryItem.position == 1)) == 7
    await client.send("📋 Инвентаризация")
    assert "Марс" in await client.press("Продолжить")


async def test_numbers_queued_while_offline_are_not_misassigned(db, client):
    await fill(db)
    await client.send("📋 Инвентаризация")
    await client.press("Полный пересчёт")
    first, second = client.compose("7"), client.compose("3")  # оба отправлены до ответа бота
    await client.deliver(first)
    await client.deliver(second)
    assert "Марс" in client.screen and "не записано" in client.screen
    assert await value(db, select(InventoryItem.status).where(InventoryItem.position == 2)) == "pending"


async def test_inventory_navigation(db, client):
    await fill(db, *(f"Товар {n:02}" for n in range(1, 13)))
    await fill(db, "7UP 0.5 л", "Кола 0.5 л")
    await client.send("📋 Инвентаризация")
    await client.press("Полный пересчёт")
    assert "Товар 05" in await client.send("товар 05")  # переход по названию
    assert "Товар 06" in await client.press("Следующий товар")
    assert "Товар 05" in await client.press("◀️ Назад")
    assert "Кола" in await client.send("кола")
    assert "7UP" in await client.send("7up")
    assert "выберите товар" in await client.send("товар")
    assert "Товар 03" in await client.press("Товар 03")
    assert "Всё верно?" in await client.send("500")
    assert await value(db, select(func.count()).where(InventoryItem.status == "counted")) == 0
    assert "500" in await client.press("Да, 500")
    await client.press("⏭ Пропустить")
    await client.press("Категории")
    await client.press("Товары")
    await client.press("Завершить категорию")
    assert "пропущено 12" in await client.press("Да, пропустить")
    assert "Введите фактическое" in await client.press("К пропущенным")


async def test_partial_inventory_and_cancel(db, client):
    await fill(db)
    await catalog.create_product(db, 1, 1, NewProduct("Чай", "Горячее"))
    await db.commit()
    await client.send("📋 Инвентаризация")
    await client.press("Одна категория")
    assert "0/1" in await client.press("Горячее")
    await client.send("4")
    await client.press("Отменить")
    assert "Остатки не изменятся" in client.screen
    assert "сохранена в истории" in await client.press("Да, отменить")
    assert (await stocks(db))["Чай"] == 0
    assert "отменена" in await _open_history(client)


async def _open_history(client) -> str:
    await client.send("🕘 История")
    await client.press("Инвентаризации")
    return await client.press("№1")


async def test_150_products_end_to_end(db, client):
    for item in demo_products():
        await catalog.create_product(db, 1, 1, item)
    await db.commit()
    await client.send("📋 Инвентаризация")
    await client.press("Полный пересчёт")
    expected = {}
    for n in range(150):
        item = await value(db, select(InventoryItem).where(InventoryItem.status == "pending")
                           .order_by(InventoryItem.position).limit(1))
        fact = max(item.expected_qty - (n % 4 == 0), D(0))
        expected[item.product_name] = fact
        if n % 3:
            await client.send(str(int(fact)))
        else:
            await client.press("Совпадает") if fact == item.expected_qty else await client.send(str(int(fact)))
    assert "Посчитано <b>150</b> из 150" in client.screen
    # На экране одна карточка, а не 300 сообщений.
    assert len(client.tg.chats[ADMIN]) < 5
    await client.press("Завершить и сохранить")
    assert "Проверено: <b>150</b> из 150" in await client.press("Да, завершить")
    assert await stocks(db) == expected
    assert await stock.find_mismatches(db, 1) == []


# ---------- операции ----------

async def test_receipt(db, client, telegram):
    await fill(db)
    await client.send("📥 Поступление")
    assert "Закупочная цена: 50 ₽" in await client.send("кола")
    await client.send("24 55.50")
    assert "было 50 ₽" in client.screen
    await client.press("Ещё товар")
    await client.press("Товары")
    await client.press("Марс")
    await client.send("10")
    await client.press("Поставщик")
    await client.send("ООО Снабжение")
    await client.press("Комментарий")
    assert "накладная 5" in await client.send("накладная 5")
    assert (await stocks(db))["Кола 0.5 л"] == 10
    # Корзина не теряется при уходе в другой раздел.
    await client.send("📊 Аналитика")
    await client.send("📥 Поступление")
    screen, data = client.last, client.buttons()["✅ Провести"]
    assert "1 832 ₽" in await client.press("Провести")
    await client.press_data(screen, data)
    assert "уже проведена" in telegram.toasts[-1]
    assert (await stocks(db))["Кола 0.5 л"] == 34 and await value(db, select(func.count(StockReceipt.id))) == 1
    await client.press("Открыть")
    assert "ООО Снабжение" in client.screen
    await client.press("Сторнировать")
    assert "Сторнировано" in await client.press("Да, сторнировать")
    assert (await stocks(db))["Кола 0.5 л"] == 10


async def test_writeoff_requires_reason(db, client):
    await fill(db)
    await client.send("🗑 Списание")
    await client.send("марс")
    assert "Причина списания" in await client.send("12")
    screen = await client.press("Истёк срок")
    assert "600 ₽" in screen and "Больше расчётного остатка" in screen
    await client.press("Убрать строку")
    await client.press("Марс")
    await client.send("марс")
    await client.send("2")
    assert "100 ₽" in await client.press("Провести")
    row = await value(db, select(StockWriteoff))
    assert (row.quantity, row.reason, row.total_cost) == (2, "expired", 100)


async def test_sales_entry_and_warning(db, client):
    await fill(db)
    assert "Продажи из Colizeum не поступают" in await client.send("кола")
    await client.press("Продажа")
    await client.send("3")
    await client.press("Провести")
    screen = await client.send("кола")
    assert "<b>7 шт</b>" in screen and "не поступают" not in screen


# ---------- каталог ----------

async def test_product_card_and_edit(db, client, telegram):
    await client.send("📦 Товары")
    await client.press("➕ Добавить")
    await client.send("Чай зелёный")
    await client.send("Горячее")
    await client.send("12,50")
    assert "Товар добавлен" in await client.send("30")
    await client.press("Изменить")
    await client.press("Мин. остаток")
    assert "пора заказать" in await client.send("40")
    await client.press("Изменить")
    await client.press("Единица")
    await client.press("порц")
    await client.press("Корректировка")
    await client.send("28")
    assert await value(db, select(Product.current_stock)) == 30
    assert "<b>28 порц</b>" in await client.send("разбили два")
    await client.press("Движение")
    assert "разбили два" in client.screen
    await client.press("К товару")
    await client.press("В архив")
    assert "в архиве" in await client.press("Да, в архив")
    await client.press("Восстановить")
    await client.send("📦 Товары")
    await client.press("Списком")
    assert "Добавлено: 2" in await client.send("Кола; Напитки; 55; 24\nМарс")


async def test_excel_import_through_chat(db, client, telegram):
    await fill(db, "Кола")
    await client.send("📦 Товары")
    await client.press("Импорт")
    await client.press_data(client.last, "prd:template:0:0:")
    template = telegram.documents[-1][2]
    assert "Новых товаров: <b>2</b>" in await client.document(template, "каталог.xlsx")
    screen, data = client.last, client.buttons()["✅ Импортировать"]
    assert "добавлено 2" in await client.press("Импортировать")
    await client.press_data(screen, data)
    assert "уже выполнен" in telegram.toasts[-1]
    assert (await stocks(db))["Coca-Cola 0.5 л"] == 24
    await client.send("📦 Товары")
    await client.press("Экспорт")
    book = load_workbook(BytesIO(telegram.documents[-1][2]))
    assert book["Товары"].max_row == 4
    assert "не поддерживается" in await client.document(b"%PDF", "a.pdf")


# ---------- распознавание и группа ----------

async def test_photo_draft_flow(db, client):
    await fill(db, "Coca-Cola 0.5 л", "Snickers 50 г", qty=0)
    screen = await client.photo(picture(REPORT))
    assert "строк: 3" in screen and "товар не найден" in screen and "05.12.2025" in screen
    assert not any("Поступление" in b for b in client.buttons())  # есть неразобранная строка
    await client.press("✏️ 3")
    assert "создан" in await client.press("Создать")
    await client.press("✏️ 1")
    await client.press("Количество")
    await client.send("20")
    await client.press("✏️ 2")
    await client.press("Выбрать товар")
    await client.send("snick")
    assert set((await stocks(db)).values()) == {0}
    await client.press("Поступление")
    assert "проведено позиций — 3" in await client.press("Подтвердить")
    assert list((await stocks(db)).values()) == [20, 10, 7]


async def test_forwarded_message_becomes_draft_even_during_inventory(db, client):
    await fill(db)
    await client.send("📋 Инвентаризация")
    await client.press("Полный пересчёт")
    assert "Черновик №1" in await client.forward("Продажи за период: кола 0,5 — 4, марс 2")
    await client.press("Продажи")
    await client.press("Подтвердить")
    assert "Вернуться к инвентаризации" in " ".join(client.buttons())
    assert list((await stocks(db)).values()) == [6, 8, 10]


async def test_group_flow(db, client, telegram):
    await fill(db)
    boss, group = Client(telegram, client.dp, STRANGER, GROUP), Client(telegram, client.dp, ADMIN, GROUP)
    await boss.send("Привезли кола 24")
    assert GROUP in telegram.chats and len(telegram.chats[GROUP]) == 1  # группа не подключена — бот молчит
    await boss.send("/bind")
    assert await value(db, select(Club.group_chat_id)) is None
    assert "Группа подключена" in await group.send("/bind")
    before = len(telegram.chats[GROUP])
    await boss.send("Всем привет, завтра в 10")
    assert len(telegram.chats[GROUP]) == before + 1  # обычная переписка игнорируется
    assert "Проверить и внести" in await boss.send("Привезли: кола 24, марс 5")
    await boss.press("Проверить")
    assert telegram.toasts[-1] == "⛔ Нет доступа"
    await group.press("Проверить")
    assert "На проверке" in group.screen
    assert "Черновик №1" in await client.press("Открыть")
    assert set((await stocks(db)).values()) == {10}
    await client.press("Поступление")
    await client.press("Подтвердить")
    assert list((await stocks(db)).values()) == [34, 15, 10]
    assert await value(db, select(Attachment.status)) == "confirmed"


async def test_report_to_group(db, client, telegram):
    await fill(db, "Кола")
    await client.send("📋 Инвентаризация")
    await client.press("Полный пересчёт")
    await client.send("9")
    await client.press("Завершить и сохранить")
    await client.press("Да, завершить")
    await client.press("В группу".lower()[2:])
    assert "Группа не подключена" in telegram.toasts[-1]
    await Client(telegram, client.dp, ADMIN, GROUP).send("/bind")
    await client.press("группу")
    assert "Отчёт отправлен" in telegram.toasts[-1]
    assert telegram.documents[-1][0] == GROUP
    assert await value(db, select(func.count()).where(AuditLog.action == "report.group")) == 1


# ---------- каждая кнопка что-то делает ----------

async def test_every_reachable_button_works(db, client, telegram):
    """Обходит экраны в ширину и нажимает каждую кнопку каждого вида: нет ошибок и нет «пустых» кнопок."""
    await fill(db, *(f"Товар {n:02}" for n in range(1, 12)))
    await fill(db, "Без цены", price=0)
    await catalog.update_product(db, 1, 1, 12, "purchase_price", "-")
    await catalog.update_product(db, 1, 1, 1, "min_stock", "50")
    await catalog.create_product(db, 1, 1, NewProduct("Старый"))
    await catalog.set_archived(db, 1, 1, 13, True)
    await catalog.ensure_supplier(db, 1, 1, "Поставщик")
    db.add(User(club_id=1, telegram_id=777777, full_name="Сменщик", role="staff"))
    await stock.post_writeoffs(db, 1, 1, [stock.Line(1, D(1))], "other", "x")
    await db.commit()
    failures, seen, queue = [], set(), []

    import logging

    class Catch(logging.Handler):
        def emit(self, record):
            failures.append((current, record.getMessage(), str(record.exc_info[1]) if record.exc_info else ""))

    handler, current = Catch(level=logging.ERROR), ""
    logging.getLogger("bot").addHandler(handler)

    def shape(data: str) -> tuple:
        """Кнопки одного вида (разные id/страницы) проверяются один раз."""
        prefix, action, *rest = (data.split(":") + ["", ""])[:4] if data else ("", "")
        return prefix, action, rest[0] if prefix in ("op", "nav") else rest[-1] if prefix in ("set", "prd") else ""

    def collect(client):
        for message in list(telegram.chats.get(ADMIN, {}).values()):
            for label, data in client.buttons(message).items():
                if shape(data) not in seen:
                    seen.add(shape(data))
                    queue.append((label, data, message))

    async def drain():
        nonlocal current
        while queue:
            label, data, message = queue.pop(0)
            current = f"{label} [{data}]"
            telegram.toasts.clear()
            count, before = len(telegram.documents), telegram.chats[ADMIN].copy()
            await client.press_data(message, data)
            changed = telegram.chats[ADMIN] != before or len(telegram.documents) > count
            toast = next((t for t in telegram.toasts if t), None)
            if toast and "устарел" in toast and not data.startswith(("pk:", "op:")):
                failures.append((current, toast))
            if not changed and not toast:
                again = {b for b in client.buttons(message).values()}
                if data not in again:
                    failures.append((current, "кнопка ничего не сделала"))
            collect(client)

    try:
        for text in ("/start", *MENU_TEXTS, "товар", "Товар 01", "нет такого", "Привезли: товар 02 5, шаурма 3"):
            current = text
            await client.send(text)
            collect(client)
            await drain()
        # Экраны, которые открываются только после ввода.
        for section, steps in {"📥 Поступление": ("Товар 01", "5"), "🗑 Списание": ("Товар 01", "5")}.items():
            await client.send(section)
            for step in steps:
                await client.send(step)
                collect(client)
            await drain()
        await client.send("📋 Инвентаризация")
        collect(client)
        await drain()
    finally:
        logging.getLogger("bot").removeHandler(handler)
    assert not failures, "\n".join(map(str, failures))
    kinds = {data[0] for data in seen}
    assert kinds == {"nav", "pk", "inv", "prd", "op", "dr", "hst", "an", "rep", "set"} and len(seen) > 100, len(seen)
    assert await stock.find_mismatches(db, 1) == []
    assert await value(db, select(func.count()).select_from(StockMovement)) > 12
