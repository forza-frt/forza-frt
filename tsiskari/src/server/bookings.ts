import "server-only";
import { and, eq, inArray, ne, sql } from "drizzle-orm";
import { BOOKING_STATUS_LABEL, canMoveBooking, type BookingStatus } from "@/lib/domain";
import { bookingSlots, peakLoad, toMin } from "@/lib/time";
import { bookings, db, type Tx } from "./db";
import { UserError } from "./errors";
import { getSettings } from "./settings";
import { bookingKeyboard, bookingMessage, bookingStatusMessage } from "./telegram/messages";
import { enqueue, flushSoon } from "./telegram/outbox";
import type { BookingInput } from "./validation";

/** Места держат и новые заявки, и подтверждённые: так зал не уйдёт в перебор до ответа администратора. */
const taken = (tx: Tx | typeof db, day: string, exceptId = 0) =>
  tx
    .select({ startMin: bookings.startMin, durationMin: bookings.durationMin, guests: bookings.guests })
    .from(bookings)
    .where(and(eq(bookings.day, day), inArray(bookings.status, ["new", "confirmed"]), ne(bookings.id, exceptId)));

export async function freeSlots(day: string, guests: number) {
  const s = await getSettings();
  return bookingSlots(s, day, guests, await taken(db, day), new Date());
}

const lockDay = (tx: Tx, day: string) => tx.execute(sql`select pg_advisory_xact_lock(hashtext(${"booking:" + day}))`);

export async function createBooking(input: BookingInput) {
  const s = await getSettings();
  if (!s.bookingEnabled) throw new UserError("Онлайн-бронирование сейчас отключено.");
  if (input.guests > s.maxGuests) throw new UserError(`Онлайн можно забронировать до ${s.maxGuests} гостей. Для большой компании позвоните нам.`);
  const created = await db.transaction(async (tx) => {
    await lockDay(tx, input.day);
    const [repeat] = await tx.select().from(bookings).where(eq(bookings.requestId, input.requestId));
    if (repeat) return repeat;
    const slot = bookingSlots(s, input.day, input.guests, await taken(tx, input.day), new Date()).find((x) => x.time === input.time);
    if (!slot?.free) throw new UserError("На это время свободных мест уже нет. Выберите другое.", 409);
    const [b] = await tx
      .insert(bookings)
      .values({
        requestId: input.requestId,
        name: input.name,
        phone: input.phone,
        day: input.day,
        startMin: toMin(input.time),
        durationMin: s.bookingDuration,
        guests: input.guests,
        comment: input.comment,
        wishes: input.wishes,
      })
      .returning();
    await enqueue(tx, bookingMessage(b), bookingKeyboard(b));
    return b;
  });
  flushSoon();
  return { publicId: created.publicId };
}

export async function moveBooking(where: { id: number } | { publicId: string }, to: BookingStatus, actor: string) {
  const cond = "id" in where ? eq(bookings.id, where.id) : eq(bookings.publicId, where.publicId);
  const moved = await db.transaction(async (tx) => {
    const [b] = await tx.select().from(bookings).where(cond).for("update");
    if (!b) throw new UserError("Бронь не найдена", 404);
    if (!canMoveBooking(b.status, to)) throw new UserError(`Бронь уже в статусе «${BOOKING_STATUS_LABEL[b.status]}»`, 409);
    if (to === "confirmed") {
      await lockDay(tx, b.day);
      const s = await getSettings();
      if (peakLoad(await taken(tx, b.day, b.id), b.startMin, b.startMin + b.durationMin) + b.guests > s.seats) throw new UserError("Не хватает мест на это время", 409);
    }
    const [next] = await tx.update(bookings).set({ status: to }).where(eq(bookings.id, b.id)).returning();
    await enqueue(tx, bookingStatusMessage(next, actor), bookingKeyboard(next));
    return next;
  });
  flushSoon();
  return moved;
}

export const getPublicBooking = async (publicId: string) => (await db.select().from(bookings).where(eq(bookings.publicId, publicId)))[0] ?? null;
