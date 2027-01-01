import type { DayHours, SiteSettings } from "./domain";

/** Химки живут по Москве: UTC+3 круглый год. Часовой пояс сервера и клиента не важен. */
const MSK = 3 * 60 * 60_000;
const DAY = 24 * 60;
const pad = (n: number) => String(n).padStart(2, "0");

export type LocalNow = { day: string; minutes: number };
export function mskNow(now: Date): LocalNow {
  const d = new Date(now.getTime() + MSK);
  return { day: d.toISOString().slice(0, 10), minutes: d.getUTCHours() * 60 + d.getUTCMinutes() };
}
export const mskDate = (day: string, minutes: number) => new Date(Date.parse(`${day}T00:00:00Z`) - MSK + minutes * 60_000);
export function addDays(day: string, n: number) {
  return new Date(Date.parse(`${day}T00:00:00Z`) + n * 86_400_000).toISOString().slice(0, 10);
}
export const isDay = (s: string) => /^\d{4}-\d{2}-\d{2}$/.test(s) && !Number.isNaN(Date.parse(s)) && new Date(s).toISOString().startsWith(s);
/** 0 — понедельник. */
export const weekday = (day: string) => (new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7;
export const toMin = (hhmm: string) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));
export const toTime = (min: number) => `${pad(Math.floor(min / 60) % 24)}:${pad(min % 60)}`;

/** Окно работы в минутах; закрытие после полуночи даёт close > 1440. */
export function windowOf(h: DayHours): { open: number; close: number } | null {
  if (!h) return null;
  const open = toMin(h.open);
  let close = toMin(h.close);
  if (close <= open) close += DAY;
  return { open, close };
}

/** Сколько минут осталось до закрытия; 0 — сейчас закрыто. */
export function minutesLeft(hours: DayHours[], now: Date) {
  const { day, minutes } = mskNow(now);
  const today = windowOf(hours[weekday(day)]);
  if (today && minutes >= today.open && minutes < today.close) return today.close - minutes;
  const prev = windowOf(hours[weekday(addDays(day, -1))]);
  if (prev && minutes + DAY < prev.close) return prev.close - minutes - DAY;
  return 0;
}

const WD = ["вс", "пн", "вт", "ср", "чт", "пт", "сб"];
const MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];
export function dayLabel(day: string, today?: string) {
  const d = new Date(`${day}T00:00:00Z`);
  const base = `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`;
  if (today === day) return `Сегодня, ${base}`;
  if (today && addDays(today, 1) === day) return `Завтра, ${base}`;
  return `${WD[d.getUTCDay()]}, ${base}`;
}
export function dateTimeLabel(d: Date) {
  const { day, minutes } = mskNow(d);
  return `${dayLabel(day)}, ${toTime(minutes)}`;
}

export type OrderSlots = { asap: boolean; asapMinutes: number; days: { day: string; label: string; times: string[] }[] };
type OrderTiming = Pick<SiteSettings, "hours" | "prepMinutes" | "deliveryMinutes" | "orderDaysAhead">;

/** Когда можно получить заказ: в рабочие часы, не раньше времени готовки (и дороги). */
export function orderSlots(s: OrderTiming, type: "delivery" | "pickup", now: Date): OrderSlots {
  const lead = s.prepMinutes + (type === "delivery" ? s.deliveryMinutes : 0);
  const n = mskNow(now);
  const days: OrderSlots["days"] = [];
  for (let i = 0; i < Math.max(1, s.orderDaysAhead); i++) {
    const day = addDays(n.day, i);
    const w = windowOf(s.hours[weekday(day)]);
    if (!w) continue;
    const from = Math.max(w.open + lead, i === 0 ? n.minutes + lead : 0);
    const times: string[] = [];
    for (let m = Math.ceil(from / 30) * 30; m <= Math.min(w.close, DAY - 1); m += 30) times.push(toTime(m));
    if (times.length) days.push({ day, label: dayLabel(day, n.day), times });
  }
  return { asap: minutesLeft(s.hours, now) >= s.prepMinutes, asapMinutes: lead, days };
}

type BookingRules = Pick<SiteSettings, "hours" | "seats" | "bookingDuration" | "bookingStep" | "bookingDaysAhead" | "lastBookingBeforeClose" | "maxGuests">;
export type Taken = { startMin: number; durationMin: number; guests: number };

/** Пиковая загрузка зала на отрезке [from, to). */
export function peakLoad(taken: Taken[], from: number, to: number) {
  const over = taken.filter((b) => b.startMin < to && b.startMin + b.durationMin > from);
  const points = [from, ...over.map((b) => b.startMin).filter((m) => m > from)];
  return Math.max(0, ...points.map((p) => over.reduce((s, b) => s + (b.startMin <= p && b.startMin + b.durationMin > p ? b.guests : 0), 0)));
}

export function bookingSlots(s: BookingRules, day: string, guests: number, taken: Taken[], now: Date): { time: string; free: boolean }[] {
  const n = mskNow(now);
  if (day < n.day || day > addDays(n.day, s.bookingDaysAhead)) return [];
  const w = windowOf(s.hours[weekday(day)]);
  if (!w) return [];
  const last = Math.min(w.close - s.lastBookingBeforeClose, DAY - 1);
  const out: { time: string; free: boolean }[] = [];
  for (let m = w.open; m <= last; m += s.bookingStep) {
    if (day === n.day && m < n.minutes + 30) continue;
    out.push({ time: toTime(m), free: peakLoad(taken, m, m + s.bookingDuration) + guests <= s.seats });
  }
  return out;
}

const SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
/** «Пн–Чт 11:00–23:00» — соседние дни с одинаковыми часами склеены. */
export function hoursSummary(hours: DayHours[]) {
  const key = (h: DayHours) => (h ? `${h.open}–${h.close}` : "выходной");
  const out: { days: string; time: string }[] = [];
  for (let i = 0; i < 7; ) {
    let j = i;
    while (j < 6 && key(hours[j + 1]) === key(hours[i])) j++;
    out.push({ days: i === 0 && j === 6 ? "Ежедневно" : i === j ? SHORT[i] : `${SHORT[i]}–${SHORT[j]}`, time: key(hours[i]) });
    i = j + 1;
  }
  return out;
}
