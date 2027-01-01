import { sql } from "drizzle-orm";
import { boolean, check, customType, date, index, integer, jsonb, pgEnum, pgTable, serial, text, timestamp, uuid } from "drizzle-orm/pg-core";
import { BOOKING_STATUSES, GALLERY_CATEGORIES, ORDER_STATUSES, type Address, type SiteSettings } from "../../lib/domain";

export const orderType = pgEnum("order_type", ["delivery", "pickup"]);
export const orderStatus = pgEnum("order_status", ORDER_STATUSES);
export const bookingStatus = pgEnum("booking_status", BOOKING_STATUSES);
export const promoKind = pgEnum("promo_kind", ["percent", "fixed"]);
export const galleryCategory = pgEnum("gallery_category", GALLERY_CATEGORIES);

const createdAt = () => timestamp("created_at", { withTimezone: true }).notNull().defaultNow();

export const admins = pgTable("admins", {
  id: serial().primaryKey(),
  login: text().notNull().unique(),
  passwordHash: text("password_hash").notNull(),
  createdAt: createdAt(),
});

/** В базе лежит только SHA-256 от токена: утечка таблицы не даёт войти в панель. */
export const sessions = pgTable("sessions", {
  tokenHash: text("token_hash").primaryKey(),
  adminId: integer("admin_id").notNull().references(() => admins.id, { onDelete: "cascade" }),
  expiresAt: timestamp("expires_at", { withTimezone: true }).notNull(),
  createdAt: createdAt(),
});

export const categories = pgTable("categories", {
  id: serial().primaryKey(),
  slug: text().notNull().unique(),
  name: text().notNull(),
  sort: integer().notNull().default(0),
  hidden: boolean().notNull().default(false),
});

export const dishes = pgTable(
  "dishes",
  {
    id: serial().primaryKey(),
    categoryId: integer("category_id").notNull().references(() => categories.id, { onDelete: "restrict" }),
    name: text().notNull(),
    description: text().notNull().default(""),
    composition: text().notNull().default(""),
    portion: text().notNull().default(""),
    /** Целые рубли. */
    price: integer().notNull(),
    image: text(),
    popular: boolean().notNull().default(false),
    hidden: boolean().notNull().default(false),
    isDemo: boolean("is_demo").notNull().default(false),
    sort: integer().notNull().default(0),
  },
  (t) => [index("dishes_category_idx").on(t.categoryId), check("dishes_price_positive", sql`${t.price} >= 0`)],
);

export const promoCodes = pgTable("promo_codes", {
  id: serial().primaryKey(),
  code: text().notNull().unique(),
  kind: promoKind().notNull(),
  value: integer().notNull(),
  minSubtotal: integer("min_subtotal").notNull().default(0),
  usageLimit: integer("usage_limit"),
  usedCount: integer("used_count").notNull().default(0),
  expiresOn: date("expires_on"),
  active: boolean().notNull().default(true),
});

export const orders = pgTable(
  "orders",
  {
    id: serial().primaryKey(),
    /** Номер для людей; отдельная последовательность, начиная с 1001. */
    number: integer().notNull().unique().default(sql`nextval('order_number_seq')`),
    /** Неугадываемый адрес страницы заказа для клиента. */
    publicId: uuid("public_id").notNull().unique().defaultRandom(),
    /** Защита от повторной отправки: один ключ — один заказ. */
    requestId: uuid("request_id").notNull().unique(),
    type: orderType().notNull(),
    status: orderStatus().notNull().default("new"),
    name: text().notNull(),
    phone: text().notNull(),
    address: jsonb().$type<Address>(),
    comment: text().notNull().default(""),
    /** null — как можно скорее. */
    desiredAt: timestamp("desired_at", { withTimezone: true }),
    subtotal: integer().notNull(),
    discount: integer().notNull().default(0),
    deliveryFee: integer("delivery_fee").notNull().default(0),
    total: integer().notNull(),
    promoCode: text("promo_code"),
    paymentMethod: text("payment_method").notNull().default("cash"),
    paymentStatus: text("payment_status").notNull().default("unpaid"),
    createdAt: createdAt(),
  },
  (t) => [index("orders_created_idx").on(t.createdAt), index("orders_status_idx").on(t.status)],
);

export const orderItems = pgTable(
  "order_items",
  {
    id: serial().primaryKey(),
    orderId: integer("order_id").notNull().references(() => orders.id, { onDelete: "cascade" }),
    dishId: integer("dish_id").references(() => dishes.id, { onDelete: "set null" }),
    /** Название и цена фиксируются на момент заказа. */
    name: text().notNull(),
    price: integer().notNull(),
    quantity: integer().notNull(),
  },
  (t) => [index("order_items_order_idx").on(t.orderId)],
);

export const orderEvents = pgTable(
  "order_events",
  {
    id: serial().primaryKey(),
    orderId: integer("order_id").notNull().references(() => orders.id, { onDelete: "cascade" }),
    status: orderStatus().notNull(),
    actor: text().notNull(),
    createdAt: createdAt(),
  },
  (t) => [index("order_events_order_idx").on(t.orderId)],
);

export const bookings = pgTable(
  "bookings",
  {
    id: serial().primaryKey(),
    publicId: uuid("public_id").notNull().unique().defaultRandom(),
    requestId: uuid("request_id").notNull().unique(),
    name: text().notNull(),
    phone: text().notNull(),
    day: date().notNull(),
    /** Минуты от начала дня. */
    startMin: integer("start_min").notNull(),
    durationMin: integer("duration_min").notNull(),
    guests: integer().notNull(),
    comment: text().notNull().default(""),
    wishes: text().notNull().default(""),
    status: bookingStatus().notNull().default("new"),
    createdAt: createdAt(),
  },
  (t) => [index("bookings_day_idx").on(t.day)],
);

export const gallery = pgTable("gallery", {
  id: serial().primaryKey(),
  image: text().notNull(),
  width: integer().notNull(),
  height: integer().notNull(),
  title: text().notNull().default(""),
  category: galleryCategory().notNull(),
  /** Временное стоковое фото, не снятое в кафе. */
  isStock: boolean("is_stock").notNull().default(false),
  sort: integer().notNull().default(0),
});

const bytea = customType<{ data: Buffer }>({ dataType: () => "bytea" });

/** Загруженные фото лежат в базе: сайту не нужен свой диск, а резервная копия одна. */
export const files = pgTable("files", {
  name: text().primaryKey(),
  data: bytea().notNull(),
  createdAt: createdAt(),
});

export const settings = pgTable("settings", {
  id: integer().primaryKey().default(1),
  data: jsonb().$type<Partial<SiteSettings>>().notNull(),
});

export const rateLimits = pgTable("rate_limits", {
  key: text().primaryKey(),
  count: integer().notNull(),
  resetAt: timestamp("reset_at", { withTimezone: true }).notNull(),
});

/** Очередь уведомлений: если Telegram недоступен, сообщение не теряется, а отправляется позже. */
export const outbox = pgTable(
  "telegram_outbox",
  {
    id: serial().primaryKey(),
    text: text().notNull(),
    keyboard: jsonb().$type<{ text: string; callback_data: string }[][]>(),
    attempts: integer().notNull().default(0),
    nextAt: timestamp("next_at", { withTimezone: true }).notNull().defaultNow(),
    sentAt: timestamp("sent_at", { withTimezone: true }),
    lastError: text("last_error"),
    createdAt: createdAt(),
  },
  (t) => [index("outbox_pending_idx").on(t.nextAt).where(sql`${t.sentAt} is null`)],
);
