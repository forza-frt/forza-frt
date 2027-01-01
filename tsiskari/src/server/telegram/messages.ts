import { BOOKING_STATUS_LABEL, formatAddress, nextStatus, ORDER_STATUS_LABEL, ORDER_TYPE_LABEL, PAYMENT_LABEL, type OrderStatus } from "@/lib/domain";
import { guestsLabel, prettyPhone, rub } from "@/lib/format";
import { dateTimeLabel, dayLabel, toTime } from "@/lib/time";
import type { bookings, orders } from "../db/schema";

type Order = typeof orders.$inferSelect;
type Booking = typeof bookings.$inferSelect;
export type Keyboard = { text: string; callback_data: string }[][];

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const join = (...lines: (string | false | null | undefined)[]) => lines.filter((l) => typeof l === "string").join("\n");

export function orderMessage(o: Order, items: { name: string; quantity: number; price: number }[]) {
  const shown = items.slice(0, 40);
  return join(
    `<b>НОВЫЙ ЗАКАЗ №${o.number}</b>`,
    "",
    `Тип: <b>${ORDER_TYPE_LABEL[o.type]}</b>`,
    `Время: <b>${o.desiredAt ? dateTimeLabel(o.desiredAt) : "как можно скорее"}</b>`,
    "",
    `Клиент: ${esc(o.name)}`,
    `Телефон: ${prettyPhone(o.phone)}`,
    o.address && `Адрес: ${esc(formatAddress(o.address))}`,
    "",
    "Состав заказа:",
    ...shown.map((i) => `• ${esc(i.name)} — ${i.quantity} шт. × ${rub(i.price)}`),
    items.length > shown.length && `…и ещё ${items.length - shown.length} поз. — смотрите в панели`,
    "",
    o.discount > 0 && `Скидка${o.promoCode ? ` (${esc(o.promoCode)})` : ""}: −${rub(o.discount)}`,
    o.type === "delivery" && `Доставка: ${o.deliveryFee ? rub(o.deliveryFee) : "бесплатно"}`,
    `<b>Итого: ${rub(o.total)}</b>`,
    `Оплата: ${PAYMENT_LABEL[o.paymentMethod] ?? o.paymentMethod}`,
    o.comment && `\nКомментарий: ${esc(o.comment)}`,
  );
}

export function orderStatusMessage(o: Order, from: OrderStatus, actor: string) {
  return o.status === "cancelled"
    ? join(`<b>ЗАКАЗ №${o.number} ОТМЕНЁН</b>`, `Отменил: ${esc(actor)}`, `Клиент: ${esc(o.name)}, ${prettyPhone(o.phone)}`, `Сумма: ${rub(o.total)}`)
    : join(`<b>Заказ №${o.number}: ${ORDER_STATUS_LABEL[o.status]}</b>`, `Было: ${ORDER_STATUS_LABEL[from]}. Изменил: ${esc(actor)}`);
}

/** В данных кнопки зашит статус, при котором она показана: устаревшая кнопка ничего не испортит. */
export function orderKeyboard(o: Pick<Order, "number" | "type" | "status">): Keyboard {
  const next = nextStatus(o.type, o.status);
  if (!next) return [];
  return [
    [{ text: `→ ${ORDER_STATUS_LABEL[next]}`, callback_data: `o:${o.number}:${o.status}:${next}` }],
    [{ text: "Отменить заказ", callback_data: `x:${o.number}:${o.status}` }],
  ];
}
export const cancelKeyboard = (number: number, status: string): Keyboard => [
  [
    { text: "Да, отменить", callback_data: `o:${number}:${status}:cancelled` },
    { text: "Не отменять", callback_data: `k:${number}:${status}` },
  ],
];

const when = (b: Booking) => `${dayLabel(b.day)}, ${toTime(b.startMin)}`;
export function bookingMessage(b: Booking) {
  return join(
    `<b>НОВАЯ БРОНЬ №${b.id}</b>`,
    "",
    `Когда: <b>${when(b)}</b>`,
    `Гостей: <b>${b.guests}</b>`,
    "",
    `Имя: ${esc(b.name)}`,
    `Телефон: ${prettyPhone(b.phone)}`,
    b.wishes && `Особые пожелания: ${esc(b.wishes)}`,
    b.comment && `Комментарий: ${esc(b.comment)}`,
    "",
    "Гость ждёт подтверждения.",
  );
}
export const bookingStatusMessage = (b: Booking, actor: string) =>
  join(`<b>Бронь №${b.id}: ${BOOKING_STATUS_LABEL[b.status]}</b>`, `${when(b)}, ${guestsLabel(b.guests)}`, `${esc(b.name)}, ${prettyPhone(b.phone)}`, `Изменил: ${esc(actor)}`);
export const bookingKeyboard = (b: Pick<Booking, "id" | "status">): Keyboard =>
  b.status === "new"
    ? [[{ text: "Подтвердить", callback_data: `b:${b.id}:confirmed` }, { text: "Отклонить", callback_data: `b:${b.id}:declined` }]]
    : [];
