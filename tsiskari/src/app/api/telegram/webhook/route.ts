import { createHash, timingSafeEqual } from "node:crypto";
import { eq } from "drizzle-orm";
import { z } from "zod";
import { BOOKING_STATUS_LABEL, BOOKING_STATUSES, ORDER_STATUS_LABEL, ORDER_STATUSES } from "@/lib/domain";
import { moveBooking } from "@/server/bookings";
import { db, orders } from "@/server/db";
import { UserError } from "@/server/errors";
import { moveOrder } from "@/server/orders";
import { callTelegram, telegramConfig } from "@/server/telegram/api";
import { cancelKeyboard, orderKeyboard, type Keyboard } from "@/server/telegram/messages";

const update = z.object({
  callback_query: z.object({
    id: z.string(),
    data: z.string().max(64),
    from: z.object({ id: z.number(), first_name: z.string().default("") }),
    message: z.object({ message_id: z.number(), chat: z.object({ id: z.number() }) }),
  }),
});
const sha = (s: string) => createHash("sha256").update(s).digest();
const orderStatus = z.enum(ORDER_STATUSES);
const bookingStatus = z.enum(BOOKING_STATUSES);

/** Запрос принимается только с секретом вебхука, из нашего чата и (если задано) от разрешённых людей. */
export async function POST(req: Request) {
  const c = telegramConfig();
  const given = req.headers.get("x-telegram-bot-api-secret-token") ?? "";
  if (!c.secret || !c.token || !timingSafeEqual(sha(given), sha(c.secret))) return new Response(null, { status: 401 });

  const parsed = update.safeParse(await req.json().catch(() => null));
  if (!parsed.success) return Response.json({ ok: true });
  const q = parsed.data.callback_query;
  const answer = (text: string, alert = false) => callTelegram("answerCallbackQuery", { callback_query_id: q.id, text, show_alert: alert });
  const buttons = (keyboard: Keyboard) =>
    callTelegram("editMessageReplyMarkup", { chat_id: q.message.chat.id, message_id: q.message.message_id, reply_markup: { inline_keyboard: keyboard } });

  try {
    if (String(q.message.chat.id) !== c.chatId || (c.allowedUsers.length && !c.allowedUsers.includes(String(q.from.id)))) {
      await answer("У вас нет прав на это действие", true);
      return Response.json({ ok: true });
    }
    const actor = `${q.from.first_name || q.from.id} (Telegram)`;
    const [kind, idRaw, a, b] = q.data.split(":");
    const id = Number(idRaw);
    if (!Number.isSafeInteger(id)) return Response.json({ ok: true });

    if (kind === "o") {
      const o = await moveOrder({ number: id }, orderStatus.parse(b), actor, orderStatus.parse(a));
      await answer(`Заказ №${o.number}: ${ORDER_STATUS_LABEL[o.status]}`);
      // Дальше управляем из нового сообщения о статусе, на старом кнопки больше не нужны.
      await buttons([]);
    } else if (kind === "x") {
      await answer("Подтвердите отмену");
      await buttons(cancelKeyboard(id, orderStatus.parse(a)));
    } else if (kind === "k") {
      const [o] = await db.select().from(orders).where(eq(orders.number, id));
      await answer("Заказ не отменён");
      await buttons(o ? orderKeyboard(o) : []);
    } else if (kind === "b") {
      const r = await moveBooking({ id }, bookingStatus.parse(a), actor);
      await answer(`Бронь №${r.id}: ${BOOKING_STATUS_LABEL[r.status]}`);
      await buttons([]);
    }
  } catch (e) {
    const known = e instanceof UserError;
    if (!known) console.error("Кнопка Telegram:", e instanceof Error ? e.message : e);
    await answer(known ? e.message : "Не получилось. Откройте панель на сайте.", true).catch(() => {});
    if (known && e.status === 409) await buttons([]).catch(() => {});
  }
  return Response.json({ ok: true });
}
