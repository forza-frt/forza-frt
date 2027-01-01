import "server-only";
import { and, eq, inArray, sql } from "drizzle-orm";
import { canMoveOrder, ORDER_STATUS_LABEL, type OrderStatus, type OrderType } from "@/lib/domain";
import { mskDate, mskNow, orderSlots, toMin } from "@/lib/time";
import { categories, db, dishes, orderEvents, orderItems, orders, promoCodes, type Tx } from "./db";
import { UserError } from "./errors";
import { calculate } from "./pricing";
import { getSettings } from "./settings";
import { enqueue, flushSoon } from "./telegram/outbox";
import { orderKeyboard, orderMessage, orderStatusMessage } from "./telegram/messages";
import type { OrderInput } from "./validation";

type Cart = { dishId: number; quantity: number }[];

export async function quote(type: OrderType, cart: Cart, promoCode: string | undefined, tx: Tx | typeof db = db) {
  const [settings, menu, promo] = await Promise.all([
    getSettings(),
    tx
      .select({ id: dishes.id, name: dishes.name, price: dishes.price, image: dishes.image, isDemo: dishes.isDemo })
      .from(dishes)
      .innerJoin(categories, eq(categories.id, dishes.categoryId))
      .where(and(inArray(dishes.id, cart.map((c) => c.dishId)), eq(dishes.hidden, false), eq(categories.hidden, false))),
    promoCode ? tx.select().from(promoCodes).where(eq(promoCodes.code, promoCode)) : null,
  ]);
  return calculate(cart, menu, type, settings, promoCode ? { code: promoCode, promo: promo?.[0] ?? null, today: mskNow(new Date()).day } : null);
}

export async function createOrder(input: OrderInput) {
  const s = await getSettings();
  if (input.type === "delivery" && !s.deliveryEnabled) throw new UserError("Доставка сейчас не работает. Можно оформить самовывоз.");
  if (input.type === "pickup" && !s.pickupEnabled) throw new UserError("Самовывоз сейчас не работает. Можно оформить доставку.");

  const existing = async () =>
    (await db.select({ publicId: orders.publicId, number: orders.number }).from(orders).where(eq(orders.requestId, input.requestId)))[0];
  const repeat = await existing();
  if (repeat) return repeat;

  const slots = orderSlots(s, input.type, new Date());
  const { desired } = input;
  if (desired) {
    if (!slots.days.some((d) => d.day === desired.day && d.times.includes(desired.time))) throw new UserError("Это время уже недоступно. Выберите другое.", 409, { slots });
  } else if (!slots.asap) throw new UserError("Сейчас кухня закрыта. Выберите время получения.", 409, { slots });

  try {
    const created = await db.transaction(async (tx) => {
      // Блокировка строки промокода: лимит использований нельзя превысить параллельными заказами.
      if (input.promo) await tx.select({ id: promoCodes.id }).from(promoCodes).where(eq(promoCodes.code, input.promo)).for("update");
      const q = await quote(input.type, input.cart, input.promo, tx);
      if (q.missing.length) throw new UserError("Часть блюд больше не продаётся. Мы обновили корзину.", 409, { quote: q });
      if (q.promo && !q.promo.ok) throw new UserError(q.promo.message, 409, { quote: q });
      if (q.shortBy) throw new UserError(`До минимальной суммы доставки не хватает ${q.shortBy} ₽`, 409, { quote: q });
      if (q.total !== input.expectedTotal) throw new UserError("Цены изменились. Проверьте новую сумму и подтвердите заказ ещё раз.", 409, { quote: q });

      const [order] = await tx
        .insert(orders)
        .values({
          requestId: input.requestId,
          type: input.type,
          name: input.name,
          phone: input.phone,
          address: input.type === "delivery" ? input.address : null,
          comment: input.comment,
          desiredAt: desired ? mskDate(desired.day, toMin(desired.time)) : null,
          subtotal: q.subtotal,
          discount: q.discount,
          deliveryFee: q.deliveryFee,
          total: q.total,
          promoCode: q.promo?.code ?? null,
          paymentMethod: input.paymentMethod,
        })
        .returning();
      const items = q.lines.map((l) => ({ orderId: order.id, dishId: l.dishId, name: l.name, price: l.price, quantity: l.quantity }));
      await tx.insert(orderItems).values(items);
      await tx.insert(orderEvents).values({ orderId: order.id, status: "new", actor: "Клиент" });
      if (q.promo) await tx.update(promoCodes).set({ usedCount: sql`${promoCodes.usedCount} + 1` }).where(eq(promoCodes.code, q.promo.code));
      await enqueue(tx, orderMessage(order, items), orderKeyboard(order));
      return { publicId: order.publicId, number: order.number };
    });
    flushSoon();
    return created;
  } catch (e) {
    // Двойной клик: второй запрос проиграл гонку за уникальный ключ — вернём уже созданный заказ.
    const won = e instanceof UserError ? undefined : await existing();
    if (won) return won;
    throw e;
  }
}

/** Смена статуса. `expected` защищает от нажатия на устаревшую кнопку. */
export async function moveOrder(where: { id: number } | { number: number } | { publicId: string }, to: OrderStatus, actor: string, expected?: OrderStatus) {
  const cond = "id" in where ? eq(orders.id, where.id) : "number" in where ? eq(orders.number, where.number) : eq(orders.publicId, where.publicId);
  const moved = await db.transaction(async (tx) => {
    const [order] = await tx.select().from(orders).where(cond).for("update");
    if (!order) throw new UserError("Заказ не найден", 404);
    if (expected && order.status !== expected) throw new UserError(`Статус уже изменён: «${ORDER_STATUS_LABEL[order.status]}»`, 409);
    if (!canMoveOrder(order.type, order.status, to)) throw new UserError(`Нельзя перевести заказ из статуса «${ORDER_STATUS_LABEL[order.status]}»`, 409);
    const paymentStatus = to === "done" ? "paid" : order.paymentStatus;
    const [next] = await tx.update(orders).set({ status: to, paymentStatus }).where(eq(orders.id, order.id)).returning();
    await tx.insert(orderEvents).values({ orderId: order.id, status: to, actor });
    if (to === "cancelled" && order.promoCode)
      await tx.update(promoCodes).set({ usedCount: sql`greatest(${promoCodes.usedCount} - 1, 0)` }).where(eq(promoCodes.code, order.promoCode));
    await enqueue(tx, orderStatusMessage(next, order.status, actor), orderKeyboard(next));
    return next;
  });
  flushSoon();
  return moved;
}

export async function getPublicOrder(publicId: string) {
  const [order] = await db.select().from(orders).where(eq(orders.publicId, publicId));
  if (!order) return null;
  const items = await db.select().from(orderItems).where(eq(orderItems.orderId, order.id)).orderBy(orderItems.id);
  return { ...order, items };
}
