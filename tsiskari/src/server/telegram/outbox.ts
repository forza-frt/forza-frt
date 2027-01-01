import "server-only";
import { after } from "next/server";
import { and, asc, eq, isNull, lt, lte, sql } from "drizzle-orm";
import { db, outbox, rateLimits, sessions, type Tx } from "../db";
import { callTelegram, telegramConfig, telegramReady } from "./api";
import type { Keyboard } from "./messages";

const MAX_ATTEMPTS = 12;

/** Пишется в той же транзакции, что и заказ: уведомление существует тогда и только тогда, когда заказ сохранён. */
export async function enqueue(tx: Tx, text: string, keyboard: Keyboard) {
  await tx.insert(outbox).values({ text, keyboard: keyboard.length ? keyboard : null });
}

let running: Promise<void> | null = null;
let again = false;

export function flushSoon() {
  if (!telegramReady()) return;
  if (running) {
    again = true;
    return;
  }
  running = flush()
    .catch((e) => console.error("Очередь Telegram:", e instanceof Error ? e.message : e))
    .finally(() => {
      running = null;
      if (again) {
        again = false;
        flushSoon();
      }
    });
  try {
    after(running); // Vercel не заморозит копию сайта, пока сообщение не уйдёт
  } catch {
    /* вызов не из запроса, а из фонового таймера */
  }
}

async function flush() {
  const { chatId } = telegramConfig();
  for (;;) {
    // Бронируем сообщение на минуту вперёд: два процесса не отправят его дважды.
    const [msg] = await db
      .update(outbox)
      .set({ nextAt: sql`now() + interval '1 minute'`, attempts: sql`${outbox.attempts} + 1` })
      .where(
        eq(
          outbox.id,
          sql`(select id from ${outbox} where ${and(isNull(outbox.sentAt), lte(outbox.nextAt, sql`now()`), lt(outbox.attempts, MAX_ATTEMPTS))} order by ${asc(outbox.id)} limit 1 for update skip locked)`,
        ),
      )
      .returning();
    if (!msg) return;
    try {
      await callTelegram("sendMessage", {
        chat_id: chatId,
        text: msg.text,
        parse_mode: "HTML",
        link_preview_options: { is_disabled: true },
        ...(msg.keyboard && telegramConfig().secret ? { reply_markup: { inline_keyboard: msg.keyboard } } : {}),
      });
      await db.update(outbox).set({ sentAt: new Date(), lastError: null }).where(eq(outbox.id, msg.id));
    } catch (e) {
      const delay = Math.min(3600, 10 * 2 ** msg.attempts);
      await db
        .update(outbox)
        .set({ lastError: e instanceof Error ? e.message : "ошибка", nextAt: sql`now() + make_interval(secs => ${delay})` })
        .where(eq(outbox.id, msg.id));
      return;
    }
  }
}

/** Убирает просроченные сессии, счётчики и старые уведомления. */
export const cleanUp = () =>
  Promise.all([
    db.delete(sessions).where(lt(sessions.expiresAt, sql`now()`)),
    db.delete(rateLimits).where(lt(rateLimits.resetAt, sql`now()`)),
    db.delete(outbox).where(lt(outbox.createdAt, sql`now() - interval '60 days'`)),
  ]);

/** Раз в 30 секунд досылает застрявшее, раз в час чистит базу. */
export function startWorker() {
  const g = globalThis as { __worker?: boolean };
  if (g.__worker) return;
  g.__worker = true;
  setInterval(flushSoon, 30_000).unref();
  setInterval(() => cleanUp().catch((e) => console.error("Очистка:", e)), 3600_000).unref();
  flushSoon();
}
