"use server";
import { and, count, eq, max } from "drizzle-orm";
import { revalidatePath } from "next/cache";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { z } from "zod";
import { BOOKING_STATUSES, GALLERY_CATEGORIES, ORDER_STATUSES, type BookingStatus, type OrderStatus, type SiteSettings } from "@/lib/domain";
import { normalizePhone } from "@/lib/format";
import { isDay } from "@/lib/time";
import { changePassword, login, logout, requireAdmin } from "./auth";
import { moveBooking } from "./bookings";
import { SITE_URL } from "@/lib/site";
import { categories, db, dishes, gallery, promoCodes } from "./db";
import { UserError } from "./errors";
import { clientIp } from "./http";
import { moveOrder } from "./orders";
import { rateLimit } from "./rate-limit";
import { getSettings, saveSettings } from "./settings";
import { callTelegram, telegramConfig } from "./telegram/api";
import { removeImage, saveImage } from "./uploads";

export type ActionState = { ok?: string; error?: string; at?: number };

/** Каждое действие сначала проверяет сеанс: server actions доступны как обычные HTTP-запросы. */
async function guarded(run: (admin: { id: number; login: string }) => Promise<string>): Promise<ActionState> {
  const admin = await requireAdmin();
  try {
    const ok = await run(admin);
    revalidatePath("/", "layout");
    return { ok, at: Date.now() };
  } catch (e) {
    if (e instanceof UserError) return { error: e.message, at: Date.now() };
    if (e instanceof z.ZodError) return { error: e.issues[0].message, at: Date.now() };
    if (e && typeof e === "object" && "digest" in e) throw e; // redirect()
    console.error(e);
    return { error: "Не сохранилось: ошибка на сервере", at: Date.now() };
  }
}
const id = (v: unknown) => z.coerce.number().int().positive().parse(v);
const str = (f: FormData, k: string) => String(f.get(k) ?? "").trim();
const bool = (f: FormData, k: string) => f.get(k) === "on";
const int = (label: string, min: number, max: number) => z.coerce.number({ error: `${label}: введите число` }).int(`${label}: целое число`).min(min, `${label}: не меньше ${min}`).max(max, `${label}: не больше ${max}`);
const required = (f: FormData, k: string, label: string, limit = 120) => z.string().min(1, `${label}: заполните поле`).max(limit, `${label}: не длиннее ${limit} символов`).parse(str(f, k));
const optional = (f: FormData, k: string, label: string, limit: number) => z.string().max(limit, `${label}: не длиннее ${limit} символов`).parse(str(f, k));
const file = (f: FormData, k: string) => {
  const v = f.get(k);
  return v instanceof File && v.size > 0 ? v : null;
};

// ——— вход ———
export async function loginAction(_: ActionState, f: FormData): Promise<ActionState> {
  const name = str(f, "login").slice(0, 80);
  try {
    await rateLimit(`login:${clientIp(await headers())}`, 10, 900);
    await rateLimit(`login-name:${name.toLowerCase()}`, 20, 900);
  } catch (e) {
    return { error: e instanceof UserError ? e.message : "Ошибка на сервере" };
  }
  if (!(await login(name, String(f.get("password") ?? "").slice(0, 200)))) return { error: "Неверный логин или пароль" };
  redirect("/admin");
}
export async function logoutAction() {
  await logout();
  redirect("/admin/login");
}
export async function passwordAction(_: ActionState, f: FormData) {
  return guarded(async (admin) => {
    await rateLimit(`password:${admin.id}`, 10, 900);
    const next = String(f.get("next") ?? "");
    if (next.length < 10 || next.length > 200) throw new UserError("Новый пароль: от 10 символов");
    if (next !== f.get("repeat")) throw new UserError("Новые пароли не совпадают");
    if (!(await changePassword(admin.id, String(f.get("current") ?? ""), next))) throw new UserError("Текущий пароль неверный");
    return "Пароль изменён, остальные устройства отключены";
  });
}

// ——— заказы и брони ———
export async function orderStatusAction(orderId: number, to: OrderStatus) {
  return guarded(async (admin) => {
    await moveOrder({ id: id(orderId) }, z.enum(ORDER_STATUSES).parse(to), admin.login);
    return "Статус изменён";
  });
}
export async function bookingStatusAction(bookingId: number, to: BookingStatus) {
  return guarded(async (admin) => {
    await moveBooking({ id: id(bookingId) }, z.enum(BOOKING_STATUSES).parse(to), admin.login);
    return "Статус изменён";
  });
}

// ——— меню ———
const TR: Record<string, string> = { а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "e", ж: "zh", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "h", ц: "c", ч: "ch", ш: "sh", щ: "sch", ъ: "", ы: "y", ь: "", э: "e", ю: "yu", я: "ya" };
const slugify = (s: string) => [...s.toLowerCase()].map((c) => TR[c] ?? c).join("").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "razdel";

export async function saveCategoryAction(categoryId: number | null, _: ActionState, f: FormData) {
  return guarded(async () => {
    const name = required(f, "name", "Название", 60);
    if (categoryId) {
      await db.update(categories).set({ name, sort: int("Порядок", 0, 999).parse(f.get("sort")), hidden: !bool(f, "visible") }).where(eq(categories.id, id(categoryId)));
      return "Категория сохранена";
    }
    const [{ last }] = await db.select({ last: max(categories.sort) }).from(categories);
    const base = slugify(name);
    for (let i = 1; i < 50; i++) {
      const [row] = await db.insert(categories).values({ name, slug: i === 1 ? base : `${base}-${i}`, sort: (last ?? -1) + 1 }).onConflictDoNothing().returning();
      if (row) return "Категория добавлена";
    }
    throw new UserError("Такая категория уже есть");
  });
}
export async function deleteCategoryAction(categoryId: number) {
  return guarded(async () => {
    const [{ n }] = await db.select({ n: count() }).from(dishes).where(eq(dishes.categoryId, id(categoryId)));
    if (n) throw new UserError(`В категории есть блюда (${n}). Сначала перенесите или удалите их.`);
    await db.delete(categories).where(eq(categories.id, categoryId));
    return "Категория удалена";
  });
}
export async function saveDishAction(dishId: number | null, _: ActionState, f: FormData): Promise<ActionState> {
  const state = await guarded(async () => {
    const values = {
      name: required(f, "name", "Название"),
      categoryId: id(f.get("categoryId")),
      description: optional(f, "description", "Описание", 600),
      composition: optional(f, "composition", "Состав", 600),
      portion: optional(f, "portion", "Вес или объём", 40),
      price: int("Цена", 0, 1_000_000).parse(str(f, "price") || undefined),
      sort: int("Порядок", 0, 9999).parse(f.get("sort") || 0),
      popular: bool(f, "popular"),
      hidden: !bool(f, "visible"),
      isDemo: bool(f, "isDemo"),
    };
    const photo = file(f, "photo");
    const [old] = dishId ? await db.select().from(dishes).where(eq(dishes.id, id(dishId))) : [];
    if (dishId && !old) throw new UserError("Блюдо не найдено");
    const image = photo ? (await saveImage(photo)).url : bool(f, "removePhoto") ? null : (old?.image ?? null);
    if (old) await db.update(dishes).set({ ...values, image }).where(eq(dishes.id, old.id));
    else await db.insert(dishes).values({ ...values, image });
    if (old && old.image !== image) await removeImage(old.image);
    return dishId ? "Блюдо сохранено" : "Блюдо добавлено";
  });
  if (state.ok && !dishId) redirect("/admin/menu");
  return state;
}
export async function quickDishAction(dishId: number, patch: { price?: number; hidden?: boolean; popular?: boolean }) {
  return guarded(async () => {
    const clean = z.object({ price: int("Цена", 0, 1_000_000).optional(), hidden: z.boolean().optional(), popular: z.boolean().optional() }).parse(patch);
    await db.update(dishes).set(clean).where(eq(dishes.id, id(dishId)));
    return "Сохранено";
  });
}
export async function deleteDishAction(dishId: number): Promise<ActionState> {
  const state = await guarded(async () => {
    const [old] = await db.delete(dishes).where(eq(dishes.id, id(dishId))).returning();
    await removeImage(old?.image ?? null);
    return "Блюдо удалено";
  });
  if (state.ok) redirect("/admin/menu");
  return state;
}
export async function deleteDemoAction() {
  return guarded(async () => {
    const gone = await db.delete(dishes).where(eq(dishes.isDemo, true)).returning({ image: dishes.image });
    await Promise.all(gone.map((d) => removeImage(d.image)));
    return `Удалено демо-блюд: ${gone.length}`;
  });
}

// ——— промокоды ———
export async function createPromoAction(_: ActionState, f: FormData) {
  return guarded(async () => {
    const kind = z.enum(["percent", "fixed"]).parse(f.get("kind"));
    const expires = str(f, "expiresOn");
    if (expires && !isDay(expires)) throw new UserError("Проверьте дату окончания");
    const limit = str(f, "usageLimit");
    const [row] = await db
      .insert(promoCodes)
      .values({
        code: z.string().regex(/^[\p{L}\d_-]{3,40}$/u, "Код: 3–40 букв, цифр или дефисов").parse(str(f, "code").toUpperCase()),
        kind,
        value: int("Скидка", 1, kind === "percent" ? 100 : 100_000).parse(str(f, "value") || undefined),
        minSubtotal: int("Сумма от", 0, 1_000_000).parse(str(f, "minSubtotal") || 0),
        usageLimit: limit ? int("Лимит", 1, 1_000_000).parse(limit) : null,
        expiresOn: expires || null,
      })
      .onConflictDoNothing()
      .returning();
    if (!row) throw new UserError("Такой код уже есть");
    return "Промокод создан";
  });
}
export async function promoAction(promoId: number, what: "on" | "off" | "delete") {
  return guarded(async () => {
    const where = eq(promoCodes.id, id(promoId));
    if (what === "delete") await db.delete(promoCodes).where(where);
    else await db.update(promoCodes).set({ active: what === "on" }).where(where);
    return "Готово";
  });
}

// ——— галерея ———
export async function addPhotosAction(_: ActionState, f: FormData) {
  return guarded(async () => {
    const category = z.enum(GALLERY_CATEGORIES).parse(f.get("category"));
    const title = optional(f, "title", "Подпись", 120);
    const files = f.getAll("photos").filter((x): x is File => x instanceof File && x.size > 0);
    if (!files.length) throw new UserError("Выберите фото");
    const [{ last }] = await db.select({ last: max(gallery.sort) }).from(gallery);
    let sort = (last ?? -1) + 1;
    for (const x of files.slice(0, 20)) {
      const { url, width, height } = await saveImage(x);
      await db.insert(gallery).values({ image: url, width, height, title, category, sort: sort++ });
    }
    return `Добавлено фото: ${Math.min(files.length, 20)}`;
  });
}
export async function savePhotoAction(photoId: number, _: ActionState, f: FormData) {
  return guarded(async () => {
    await db
      .update(gallery)
      .set({ title: optional(f, "title", "Подпись", 120), category: z.enum(GALLERY_CATEGORIES).parse(f.get("category")), sort: int("Порядок", 0, 9999).parse(f.get("sort")) })
      .where(eq(gallery.id, id(photoId)));
    return "Сохранено";
  });
}
export async function deletePhotoAction(photoId: number | "stock") {
  return guarded(async () => {
    const gone = await db.delete(gallery).where(photoId === "stock" ? eq(gallery.isStock, true) : and(eq(gallery.id, id(photoId)))).returning();
    await Promise.all(gone.map((g) => removeImage(g.image)));
    return `Удалено фото: ${gone.length}`;
  });
}

// ——— настройки ———
const url = (f: FormData, k: string, label: string) => {
  const v = str(f, k);
  if (v && !/^https:\/\/[^\s"<>]+$/.test(v)) throw new UserError(`${label}: ссылка должна начинаться с https://`);
  return v;
};
const coord = (f: FormData, k: string, label: string, limit: number) => {
  const v = str(f, k).replace(",", ".");
  if (!v) return null;
  return z.coerce.number({ error: `${label}: введите число` }).min(-limit, `${label}: проверьте число`).max(limit, `${label}: проверьте число`).parse(v);
};

export async function saveSettingsAction(section: "contacts" | "hours" | "delivery" | "booking" | "legal" | "mode", _: ActionState, f: FormData) {
  return guarded(async () => {
    let patch: Partial<SiteSettings>;
    if (section === "contacts") {
      const raw = str(f, "phone");
      const phone = raw ? normalizePhone(raw) : "";
      if (phone === null) throw new UserError("Телефон: введите номер в формате +7 999 123-45-67");
      patch = {
        phone,
        address: optional(f, "address", "Адрес", 200),
        latitude: coord(f, "latitude", "Широта", 90),
        longitude: coord(f, "longitude", "Долгота", 180),
        telegramUrl: url(f, "telegramUrl", "Telegram"),
        vkUrl: url(f, "vkUrl", "ВКонтакте"),
        whatsappUrl: url(f, "whatsappUrl", "WhatsApp"),
        instagramUrl: url(f, "instagramUrl", "Instagram"),
      };
    } else if (section === "hours") {
      const time = z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/, "Проверьте часы работы");
      patch = { hours: Array.from({ length: 7 }, (_, i) => (bool(f, `on${i}`) ? { open: time.parse(str(f, `open${i}`)), close: time.parse(str(f, `close${i}`)) } : null)) };
    } else if (section === "delivery") {
      const free = str(f, "freeDeliveryFrom");
      patch = {
        deliveryEnabled: bool(f, "deliveryEnabled"),
        pickupEnabled: bool(f, "pickupEnabled"),
        deliveryArea: required(f, "deliveryArea", "Зона доставки"),
        minOrder: int("Минимальный заказ", 0, 1_000_000).parse(str(f, "minOrder") || 0),
        deliveryFee: int("Стоимость доставки", 0, 100_000).parse(str(f, "deliveryFee") || 0),
        freeDeliveryFrom: free ? int("Бесплатная доставка", 0, 1_000_000).parse(free) : null,
        prepMinutes: int("Время приготовления", 5, 600).parse(f.get("prepMinutes")),
        deliveryMinutes: int("Время в дороге", 0, 600).parse(f.get("deliveryMinutes")),
        orderDaysAhead: int("Дней вперёд", 1, 30).parse(f.get("orderDaysAhead")),
      };
    } else if (section === "booking") {
      patch = {
        bookingEnabled: bool(f, "bookingEnabled"),
        seats: int("Мест в зале", 1, 2000).parse(f.get("seats")),
        maxGuests: int("Гостей в одной брони", 1, 200).parse(f.get("maxGuests")),
        bookingDuration: int("Длительность", 30, 720).parse(f.get("bookingDuration")),
        bookingStep: int("Шаг", 15, 120).parse(f.get("bookingStep")),
        bookingDaysAhead: int("Дней вперёд", 1, 365).parse(f.get("bookingDaysAhead")),
        lastBookingBeforeClose: int("Последняя бронь", 0, 600).parse(f.get("lastBookingBeforeClose")),
      };
    } else if (section === "legal") {
      const inn = str(f, "legalInn");
      if (inn && !/^(\d{10}|\d{12})$/.test(inn)) throw new UserError("ИНН: 10 или 12 цифр");
      patch = { legalName: optional(f, "legalName", "Название", 200), legalInn: inn, legalAddress: optional(f, "legalAddress", "Адрес", 300), legalEmail: str(f, "legalEmail") ? z.email("Проверьте почту").parse(str(f, "legalEmail")) : "" };
    } else {
      const demoMode = bool(f, "demoMode");
      if (!demoMode) {
        const s = await getSettings();
        const [{ n }] = await db.select({ n: count() }).from(dishes).where(and(eq(dishes.isDemo, true), eq(dishes.hidden, false)));
        const missing = [!s.phone && "телефон", !s.address && "адрес", (!s.legalName || !s.legalInn || !s.legalEmail) && "реквизиты", n > 0 && `настоящее меню (демо-блюд: ${n})`].filter(Boolean);
        if (missing.length) throw new UserError(`Перед открытием заполните: ${missing.join(", ")}`);
      }
      patch = { demoMode };
    }
    await saveSettings(patch);
    return "Сохранено";
  });
}
export async function telegramTestAction() {
  return guarded(async () => {
    const { token, chatId, secret } = telegramConfig();
    if (!token) throw new UserError("Бот не подключён: задайте TELEGRAM_BOT_TOKEN на сервере");
    try {
      if (!chatId) {
        await callTelegram("deleteWebhook", {});
        type Chat = { id: number; title?: string; first_name?: string };
        const updates = await callTelegram<{ message?: { chat: Chat }; my_chat_member?: { chat: Chat } }[]>("getUpdates", {});
        const chats = new Map(updates.flatMap((u) => (u.message ?? u.my_chat_member ? [(u.message ?? u.my_chat_member)!.chat] : [])).map((c) => [c.id, c.title ?? c.first_name ?? ""]));
        if (!chats.size) throw new UserError("Чатов нет. Напишите боту /start или добавьте его в группу и нажмите ещё раз");
        return [...chats].map(([id, name]) => `TELEGRAM_CHAT_ID для «${name}»: ${id}`).join("; ");
      }
      await callTelegram("sendMessage", { chat_id: chatId, text: "ЦИСКАРИ: проверка связи. Уведомления работают." });
      if (!secret || !SITE_URL.startsWith("https://")) return "Сообщение отправлено, проверьте чат";
      await callTelegram("setWebhook", { url: `${SITE_URL}/api/telegram/webhook`, secret_token: secret, allowed_updates: ["callback_query"] });
      return "Сообщение отправлено, кнопки под заказами включены";
    } catch (e) {
      throw e instanceof UserError ? e : new UserError(e instanceof Error ? e.message : "Не отправилось");
    }
  });
}
