import { expect, test, type Page } from "@playwright/test";
import postgres from "postgres";
import sharp from "sharp";

const sql = postgres(process.env.TEST_DATABASE_URL!, { max: 2 });
const TG = "http://localhost:3199";
type Call = { method: string; text?: string; reply_markup?: { inline_keyboard: { text: string; callback_data: string }[][] }; show_alert?: boolean };
const calls = async () => (await (await fetch(`${TG}/_calls`)).json()) as Call[];
const waitMessage = async (part: string) => {
  await expect.poll(async () => (await calls()).some((c) => c.text?.includes(part)), { timeout: 8000 }).toBe(true);
  return (await calls()).findLast((c) => c.text?.includes(part))!;
};

let errors: string[] = [];
test.beforeAll(async () => {
  const hours = Array.from({ length: 7 }, () => ({ open: "00:00", close: "23:59" }));
  await sql`update settings set data = data || ${sql.json({ hours, prepMinutes: 5, deliveryMinutes: 5, seats: 10, maxGuests: 8 })}`;
});
test.afterAll(() => sql.end());
test.beforeEach(async ({ page }) => {
  await sql`delete from rate_limits`;
  errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/status of (4\d\d)/.test(m.text()) && errors.push(m.text()));
});
test.afterEach(() => expect(errors).toEqual([]));

const add = (page: Page, name: string) => page.getByRole("button", { name: `Добавить «${name}» в корзину` }).click();
const login = async (page: Page) => {
  await page.goto("/admin/login");
  await page.getByLabel("Логин").fill("owner");
  await page.getByLabel("Пароль").fill("test-password-1");
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(page.getByRole("heading", { name: "Сводка" })).toBeVisible();
};
const contacts = async (page: Page, name: string) => {
  await page.getByLabel("Имя", { exact: true }).fill(name);
  await page.getByLabel("Телефон", { exact: true }).fill("89991234567");
  await page.getByRole("checkbox", { name: /Согласен/ }).check();
};

test("все страницы открываются", async ({ page }) => {
  for (const p of ["/", "/menu", "/delivery", "/booking", "/gallery", "/contacts", "/checkout", "/privacy", "/photo-credits"]) {
    const r = await page.goto(p);
    expect(r?.status(), p).toBe(200);
    await expect(page.locator("h1").first()).toBeVisible();
  }
  expect((await page.goto("/net-takoy"))?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Такой страницы нет" })).toBeVisible();
});

test("меню: категории, поиск, карточка блюда", async ({ page }) => {
  await page.goto("/menu");
  await page.getByRole("group", { name: "Категории меню" }).getByRole("button", { name: "Хинкали" }).click();
  await expect(page).toHaveURL(/c=khinkali/);
  await expect(page.locator("article")).toHaveCount(3);
  await page.getByLabel("Поиск по меню").fill("баранина");
  await expect(page.getByRole("heading", { name: "Чакапули" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Харчо из говядины" })).toHaveCount(0);
  await page.getByLabel("Поиск по меню").fill("пицца");
  await expect(page.getByText("Такого блюда не нашлось")).toBeVisible();
  await page.getByRole("button", { name: "Показать всё меню" }).click();
  await page.getByRole("button", { name: "Чкмерули", exact: true }).click();
  await expect(page.getByRole("dialog", { name: "Чкмерули" }).getByText("Состав:")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("доставка: корзина, минимум, промокод, заказ, Telegram", async ({ page }) => {
  await sql`insert into promo_codes (code, kind, value, usage_limit) values ('GAMARJOBA', 'percent', 10, 1)`;
  await page.goto("/menu");
  await add(page, "Чкмерули");
  await add(page, "Ткемали");
  await page.getByRole("button", { name: /^Корзина, 2/ }).last().click();
  const drawer = page.getByRole("dialog", { name: "Корзина" });
  await expect(drawer.getByText("До доставки не хватает")).toBeVisible();
  await drawer.getByRole("button", { name: "Удалить «Ткемали»" }).click();
  await expect(drawer.getByText("Ткемали")).toHaveCount(0);
  await drawer.getByRole("button", { name: "Больше" }).click();
  await expect(drawer.getByText("1 580 ₽").first()).toBeVisible();
  await drawer.getByRole("link", { name: "Оформить заказ" }).click();

  await expect(page.getByText("1 830 ₽")).toBeVisible();
  await page.locator("#promo").fill("gamarjoba");
  await page.getByRole("button", { name: "Применить" }).click();
  await expect(page.getByText("Скидка 10%")).toBeVisible();
  await expect(page.getByText("1 672 ₽")).toBeVisible();

  // Пустая форма не проходит, ошибки видны у полей.
  await page.getByRole("button", { name: "Заказать доставку" }).click();
  await expect(page.getByText("Укажите улицу")).toBeVisible();
  await expect(page.getByText("Укажите имя")).toBeVisible();

  await page.getByLabel("Улица").fill("Ленинский проспект");
  await page.getByLabel("Дом", { exact: true }).fill("10");
  await page.getByLabel("Кв.").fill("5");
  await contacts(page, "Иван <script>");
  await page.getByRole("button", { name: "Заказать доставку" }).dblclick();
  await expect(page).toHaveURL(/\/order\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { name: "Спасибо, заказ принят" })).toBeVisible();

  const rows = await sql`select * from orders where name like 'Иван%'`;
  expect(rows.length).toBe(1);
  expect(rows[0]).toMatchObject({ total: 1672, discount: 158, phone: "+79991234567", status: "new" });
  const msg = await waitMessage(`НОВЫЙ ЗАКАЗ №${rows[0].number}`);
  expect(msg.text).toContain("Ленинский проспект, д. 10, кв. 5");
  expect(msg.text).toContain("&lt;script&gt;");
  await expect(page.getByRole("button", { name: "Корзина пуста" }).first()).toBeAttached();
});

test("самовывоз: заказ и отмена клиентом", async ({ page }) => {
  await page.goto("/menu");
  await add(page, "Ткемали");
  await page.goto("/checkout");
  await page.getByText("Самовывоз", { exact: true }).first().click();
  await expect(page.getByText("Вы забираете заказ сами, курьера не будет.")).toBeVisible();
  await page.getByText("К определённому времени").click();
  const day = page.getByLabel("День", { exact: true });
  await day.selectOption({ index: 1 });
  await page.getByLabel("Время", { exact: true }).selectOption("14:00");
  await contacts(page, "Нино");
  await page.getByRole("button", { name: "Заказать самовывоз" }).click();
  await expect(page.getByText("Вы забираете заказ сами.")).toBeVisible();
  const [o] = await sql`select * from orders where name = 'Нино'`;
  expect(o.type).toBe("pickup");
  expect(o.desired_at.toISOString()).toContain("T11:00"); // 14:00 по Москве, хотя браузер во Владивостоке
  await page.getByRole("button", { name: "Отменить заказ" }).click();
  await page.getByRole("button", { name: "Да, отменить" }).click();
  await expect(page.getByRole("heading", { name: "Заказ отменён" })).toBeVisible();
  await waitMessage(`ЗАКАЗ №${o.number} ОТМЕНЁН`);
});

test("цена изменилась во время оформления: заказ не создаётся молча", async ({ page }) => {
  await page.goto("/menu");
  await add(page, "Аджика");
  await page.goto("/checkout");
  await page.getByText("Самовывоз", { exact: true }).first().click();
  await contacts(page, "Гиорги");
  await expect(page.getByText("120 ₽").last()).toBeVisible();
  await expect(page.getByRole("button", { name: "Заказать самовывоз" })).toBeEnabled();
  await sql`update dishes set price = 150 where name = 'Аджика'`;
  await page.getByRole("button", { name: "Заказать самовывоз" }).click();
  await expect(page.getByText("Цены изменились")).toBeVisible();
  expect((await sql`select 1 from orders where name = 'Гиорги'`).length).toBe(0);
  await page.getByRole("button", { name: "Заказать самовывоз" }).click();
  await expect(page).toHaveURL(/\/order\//);
});

test("сервер недоступен: успех не имитируется, корзина цела", async ({ page }) => {
  await page.goto("/menu");
  await add(page, "Мчади");
  await page.goto("/checkout");
  await page.getByText("Самовывоз", { exact: true }).first().click();
  await contacts(page, "Оффлайн");
  await expect(page.getByRole("button", { name: "Заказать самовывоз" })).toBeEnabled();
  await page.route("**/api/orders", (r) => r.fulfill({ status: 500, json: { error: "Не получилось сохранить" } }));
  errors = [];
  await page.getByRole("button", { name: "Заказать самовывоз" }).click();
  await expect(page.getByRole("alert").getByText("Не получилось сохранить")).toBeVisible();
  await expect(page).toHaveURL(/checkout/);
  await expect(page.getByText("Мчади")).toBeVisible();
  errors = errors.filter((e) => !e.includes("500"));
});

test("бронь: заявка, подтверждение, занятый зал", async ({ page, browser }) => {
  const tomorrow = new Date(Date.now() + 27 * 3600_000).toISOString().slice(0, 10);
  await page.goto(`/booking?day=${tomorrow}&time=19:00&guests=8`);
  await expect(page.getByRole("radio", { name: "19:00" })).toBeChecked();
  await contacts(page, "Тамара");
  await page.getByLabel(/Особые пожелания/).fill("Стол у окна");
  await page.getByRole("button", { name: "Отправить заявку" }).click();
  await expect(page.getByRole("heading", { name: "Заявка отправлена" })).toBeVisible();
  const [b] = await sql`select * from bookings where name = 'Тамара'`;
  expect(b.status).toBe("new"); // сам сайт ничего не подтверждает
  expect((await waitMessage(`НОВАЯ БРОНЬ №${b.id}`)).text).toContain("Стол у окна");

  const guest = await (await browser.newContext()).newPage();
  await guest.goto(`/booking?day=${tomorrow}&guests=4`);
  await expect(guest.getByRole("radio", { name: "19:30" })).toBeDisabled();
  await expect(guest.getByRole("radio", { name: "21:00" })).toBeEnabled();

  const admin = await (await browser.newContext()).newPage();
  await login(admin);
  await admin.goto("/admin/bookings");
  await admin.locator("article", { hasText: "Тамара" }).getByRole("button", { name: "Подтвердить" }).click();
  await expect(admin.locator("article", { hasText: "Тамара" }).getByText("Подтверждена")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Ждём вас" })).toBeVisible();
});

test("панель: заказ, статусы, цена, категория, блюдо с фото, настройки", async ({ page }) => {
  await login(page);
  await page.goto("/admin/orders");
  const card = page.locator("article", { hasText: "Иван" });
  await card.getByRole("button", { name: "Принят" }).click();
  await expect(card.getByRole("button", { name: "Готовится" })).toBeVisible();
  await waitMessage("Принят");
  await card.getByRole("link", { name: "Состав" }).click();
  await expect(page.getByText("Чкмерули")).toBeVisible();
  for (const s of ["Готовится", "Готов к выдаче", "Передан курьеру", "Выполнен"]) await page.getByRole("button", { name: s, exact: true }).click();
  await expect(page.getByText("Заказ закрыт")).toBeVisible();
  await page.goto("/admin");
  await expect(page.getByText("1 672 ₽").first()).toBeVisible();

  await page.goto("/admin/menu");
  const price = page.getByLabel("Цена: Мчади");
  await price.fill("333");
  await price.press("Enter");
  await expect(page.getByText("Сохранено")).toBeVisible();
  await page.goto("/menu?c=garniry");
  await expect(page.locator("article", { hasText: "Мчади" }).getByText("333 ₽")).toBeVisible();

  await page.goto("/admin/menu");
  await page.getByPlaceholder("Например, Завтраки").fill("Завтраки");
  await page.getByRole("button", { name: "Добавить", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Завтраки" })).toBeVisible();
  await page.getByRole("link", { name: "Добавить в «Завтраки»" }).click();
  await expect(page.getByRole("heading", { name: "Новое блюдо" })).toBeVisible();
  await page.getByLabel("Название").fill("Чирбули");
  await page.getByLabel("Цена, ₽").fill("390");
  await page.locator("input[type=file]").setInputFiles("public/photos/lobio2.jpg");
  await page.getByRole("button", { name: "Добавить блюдо" }).click();
  await expect(page).toHaveURL(/\/admin\/menu$/);
  await page.goto("/menu?c=zavtraki");
  const img = page.locator("article", { hasText: "Чирбули" }).locator("img");
  await expect.poll(() => img.evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(0);

  await page.goto("/admin/settings");
  await page.getByLabel("Телефон").fill("8 495 123 45 67");
  await page.locator("form", { has: page.getByLabel("Телефон") }).getByRole("button", { name: "Сохранить" }).click();
  await expect(page.getByText("Сохранено")).toBeVisible();
  await page.getByLabel("Демо-режим").uncheck();
  await page.locator("form", { has: page.getByLabel("Демо-режим") }).getByRole("button", { name: "Сохранить" }).click();
  await expect(page.getByText("Перед открытием заполните")).toBeVisible();
  await page.goto("/contacts");
  await expect(page.getByRole("link", { name: "+7 (495) 123-45-67" }).first()).toBeVisible();
});

test("галерея: большие снимки с телефона уменьшаются и сохраняются", async ({ page }) => {
  const noise = crypto.getRandomValues(new Uint8Array(60_000));
  const raw = Buffer.alloc(4000 * 3000 * 3, Buffer.from(noise));
  const big = await sharp(raw, { raw: { width: 4000, height: 3000, channels: 3 } }).jpeg({ quality: 90 }).toBuffer();
  expect(big.length).toBeGreaterThan(5 * 1024 * 1024);
  await login(page);
  await page.goto("/admin/gallery");
  await page.locator("input[type=file]").setInputFiles(["a.jpg", "b.jpg"].map((name) => ({ name, mimeType: "image/jpeg", buffer: big })));
  await page.getByRole("button", { name: "Загрузить" }).click();
  await expect(page.getByText("Добавлено фото: 2")).toBeVisible({ timeout: 25_000 });
  const rows = await sql`select width, height from gallery where not is_stock`;
  expect(rows.map((r) => [r.width, r.height])).toEqual([[2200, 1650], [2200, 1650]]);
});

test("кнопки Telegram: права, смена статуса, устаревшая кнопка", async ({ request }) => {
  const [{ id, number }] = await sql`insert into orders (request_id, type, name, phone, subtotal, total) values (gen_random_uuid(), 'pickup', 'Кнопка', '+79990000000', 100, 100) returning id, number`;
  const press = (data: string, secret = "hook-secret", chat = -100500) =>
    request.post("/api/telegram/webhook", { headers: { "x-telegram-bot-api-secret-token": secret }, data: { callback_query: { id: "1", data, from: { id: 7, first_name: "Лали" }, message: { message_id: 5, chat: { id: chat } } } } });
  const status = async () => (await sql`select status from orders where id = ${id}`)[0].status;
  expect((await press(`o:${number}:new:accepted`, "wrong")).status()).toBe(401);
  await press(`o:${number}:new:accepted`, "hook-secret", 42);
  expect(await status()).toBe("new");
  await press(`o:${number}:new:accepted`);
  expect(await status()).toBe("accepted");
  await press(`o:${number}:new:cancelled`);
  expect(await status()).toBe("accepted");
  await press(`x:${number}:accepted`);
  expect(await status()).toBe("accepted");
  await press(`o:${number}:accepted:cancelled`);
  expect(await status()).toBe("cancelled");
  expect((await sql`select actor from order_events where order_id = ${id} order by id desc limit 1`)[0].actor).toBe("Лали (Telegram)");
});

test("безопасность: доступ, чужой источник, боты, подмена цены, лимиты", async ({ page, request, baseURL }) => {
  for (const p of ["/admin", "/admin/orders", "/admin/settings"]) {
    await page.goto(p);
    await expect(page).toHaveURL(/admin\/login/);
  }
  // Поддельный cookie проходит быстрый отсев, но не настоящую проверку.
  await page.context().addCookies([{ name: "tsiskari_admin", value: "fake", url: baseURL! }]);
  await page.goto("/admin/orders");
  await expect(page).toHaveURL(/admin\/login/);

  const [dish] = await sql`select id from dishes where name = 'Пахлава'`;
  const body = { requestId: crypto.randomUUID(), type: "pickup", cart: [{ dishId: dish.id, quantity: 1 }], expectedTotal: 1, name: "Хакер", phone: "+79991112233", comment: "", desired: null, paymentMethod: "cash", consent: true };
  const headers = { origin: baseURL! };
  expect((await request.post("/api/orders", { data: body })).status()).toBe(403);
  expect((await request.post("/api/orders", { data: body, headers: { origin: "https://evil.example" } })).status()).toBe(403);
  expect((await request.post("/api/orders", { data: body, headers })).status()).toBe(409);
  expect((await request.post("/api/orders", { data: { ...body, website: "spam" }, headers })).status()).toBe(400);
  expect((await request.post("/api/orders", { data: { ...body, cart: [{ dishId: dish.id, quantity: -5 }] }, headers })).status()).toBe(422);
  expect((await request.post("/api/orders", { data: { ...body, name: "x'; drop table orders; --", expectedTotal: 360 }, headers })).status()).toBe(200);
  expect((await sql`select count(*)::int as n from orders`)[0].n).toBeGreaterThan(0);
  expect((await sql`select 1 from orders where name = 'Хакер'`).length).toBe(0);
  let last = 0;
  for (let i = 0; i < 14; i++) last = (await request.post("/api/orders", { data: body, headers })).status();
  expect(last).toBe(429);
  expect((await request.get("/api/cron")).status()).toBe(401);
  expect((await request.get("/api/cron", { headers: { authorization: "Bearer cron-secret" } })).status()).toBe(200);
  expect((await request.get("/media/..%2f..%2f.env")).status()).toBe(404);
});

test("Telegram недоступен: заказ сохранён, уведомление ждёт в очереди", async ({ request, baseURL }) => {
  await fetch(`${TG}/_down1`);
  const [dish] = await sql`select id from dishes where name = 'Чурчхела'`;
  const r = await request.post("/api/orders", { headers: { origin: baseURL! }, data: { requestId: crypto.randomUUID(), type: "pickup", cart: [{ dishId: dish.id, quantity: 1 }], expectedTotal: 320, name: "Очередь", phone: "+79991112233", comment: "", desired: null, paymentMethod: "cash", consent: true } });
  expect(r.status()).toBe(200);
  await expect.poll(async () => (await sql`select last_error from telegram_outbox where text like '%Очередь%'`)[0]?.last_error).toContain("Bad Gateway");
  await fetch(`${TG}/_down0`);
  await sql`update telegram_outbox set next_at = now() where sent_at is null`;
  await expect.poll(async () => (await calls()).some((c) => c.text?.includes("Очередь")), { timeout: 35_000 }).toBe(true);
});

test.describe("телефон", () => {
  test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  test("меню, корзина, галерея и отсутствие горизонтальной прокрутки", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Открыть меню сайта" }).click();
    await page.getByRole("navigation", { name: "Мобильная навигация" }).getByRole("link", { name: "Меню" }).click();
    await expect(page).toHaveURL(/\/menu/);
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await add(page, "Бадриджани с орехом");
    await page.getByRole("navigation", { name: "Быстрые действия" }).getByRole("button", { name: /Корзина/ }).click();
    await expect(page.getByRole("dialog", { name: "Корзина" }).getByText("Бадриджани с орехом")).toBeVisible();
    await page.goto("/gallery");
    await page.getByRole("button", { name: /Увеличить/ }).first().click();
    const box = page.getByRole("dialog", { name: "Просмотр фотографий" });
    await expect(box.getByText(/^1 из/)).toBeVisible();
    await box.getByRole("button", { name: "Следующее фото" }).click();
    await expect(box.getByText(/^2 из/)).toBeVisible();
    await box.getByRole("button", { name: "Закрыть" }).click();
    await expect(box).toHaveCount(0);
    await login(page);
    for (const p of ["/", "/menu", "/checkout", "/booking", "/gallery", "/contacts", "/delivery", "/admin", "/admin/orders", "/admin/menu", "/admin/menu/1", "/admin/bookings", "/admin/promos", "/admin/gallery", "/admin/settings"]) {
      await page.goto(p);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), p).toBeLessThanOrEqual(0);
    }
  });
});
