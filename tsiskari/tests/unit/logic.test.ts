import { describe, expect, it } from "vitest";
import { canMoveBooking, canMoveOrder, DEFAULT_SETTINGS, nextStatus } from "@/lib/domain";
import { maskPhone, normalizePhone, plural, prettyPhone } from "@/lib/format";
import { bookingSlots, hoursSummary, minutesLeft, orderSlots, peakLoad } from "@/lib/time";
import { calculate, type Promo } from "@/server/pricing";
import { orderKeyboard, orderMessage } from "@/server/telegram/messages";

const menu = [
  { id: 1, name: "Хинкали", price: 500, image: null, isDemo: false },
  { id: 2, name: "Хачапури", price: 600, image: null, isDemo: false },
];
const terms = { minOrder: 1500, deliveryFee: 250, freeDeliveryFrom: 3500 };
const promo: Promo = { code: "TEN", kind: "percent", value: 10, minSubtotal: 1000, usageLimit: null, usedCount: 0, expiresOn: null, active: true };
const use = (p: Promo | null, code = "TEN") => ({ code, promo: p, today: "2027-01-10" });

describe("расчёт суммы", () => {
  it("берёт цены из меню и добавляет доставку", () => {
    const q = calculate([{ dishId: 1, quantity: 2 }, { dishId: 2, quantity: 1 }], menu, "delivery", terms, null);
    expect(q).toMatchObject({ subtotal: 1600, deliveryFee: 250, total: 1850, shortBy: 0, freeDeliveryLeft: 1900 });
  });
  it("самовывоз без доставки и минимума", () => {
    expect(calculate([{ dishId: 1, quantity: 1 }], menu, "pickup", terms, null)).toMatchObject({ total: 500, deliveryFee: 0, shortBy: 0 });
  });
  it("сообщает о нехватке до минимума и об исчезнувших блюдах", () => {
    expect(calculate([{ dishId: 1, quantity: 1 }, { dishId: 9, quantity: 1 }], menu, "delivery", terms, null)).toMatchObject({ shortBy: 1000, missing: [9] });
  });
  it("бесплатная доставка от порога", () => {
    expect(calculate([{ dishId: 1, quantity: 7 }], menu, "delivery", terms, null)).toMatchObject({ deliveryFee: 0, total: 3500, freeDeliveryLeft: null });
  });
  it("промокод: скидка, сроки, лимиты", () => {
    const cart = [{ dishId: 1, quantity: 4 }];
    expect(calculate(cart, menu, "pickup", terms, use(promo))).toMatchObject({ discount: 200, total: 1800, promo: { ok: true } });
    expect(calculate(cart, menu, "pickup", terms, use({ ...promo, kind: "fixed", value: 99999 })).total).toBe(0);
    for (const bad of [null, { ...promo, active: false }, { ...promo, expiresOn: "2027-01-09" }, { ...promo, usageLimit: 3, usedCount: 3 }, { ...promo, minSubtotal: 5000 }])
      expect(calculate(cart, menu, "pickup", terms, use(bad))).toMatchObject({ discount: 0, promo: { ok: false } });
  });
});

describe("время работы по Москве", () => {
  const day = (open: string, close: string) => Array.from({ length: 7 }, () => ({ open, close }));
  it("открыто и закрыто", () => {
    expect(minutesLeft(day("11:00", "23:00"), new Date("2027-01-04T19:30:00Z"))).toBe(30); // 22:30 МСК
    expect(minutesLeft(day("11:00", "23:00"), new Date("2027-01-04T07:59:00Z"))).toBe(0); // 10:59
  });
  it("работает после полуночи", () => {
    expect(minutesLeft(day("12:00", "02:00"), new Date("2027-01-04T22:30:00Z"))).toBe(30); // 01:30
  });
  it("слоты заказа учитывают готовку и дорогу", () => {
    const s = { ...DEFAULT_SETTINGS, prepMinutes: 40, deliveryMinutes: 40 };
    const r = orderSlots(s, "delivery", new Date("2027-01-04T10:00:00Z")); // 13:00
    expect(r.asap).toBe(true);
    expect(r.days[0].times[0]).toBe("14:30");
    expect(r.days[1].times[0]).toBe("12:30");
    const night = orderSlots(s, "pickup", new Date("2027-01-04T20:30:00Z")); // 23:30
    expect(night.asap).toBe(false);
    expect(night.days[0].day).toBe("2027-01-05");
  });
  it("сводка часов", () => {
    expect(hoursSummary(day("11:00", "23:00"))).toEqual([{ days: "Ежедневно", time: "11:00–23:00" }]);
    const h = [null, ...day("11:00", "22:00").slice(1)];
    expect(hoursSummary(h)).toEqual([{ days: "Пн", time: "выходной" }, { days: "Вт–Вс", time: "11:00–22:00" }]);
  });
});

describe("места в зале", () => {
  const taken = [{ startMin: 1080, durationMin: 120, guests: 30 }, { startMin: 1200, durationMin: 120, guests: 30 }];
  it("соседние брони не складываются, пересекающиеся складываются", () => {
    expect(peakLoad(taken, 1080, 1320)).toBe(30);
    expect(peakLoad([...taken, { startMin: 1140, durationMin: 120, guests: 10 }], 1080, 1320)).toBe(40);
  });
  it("занятое время недоступно, прошедшее скрыто", () => {
    const s = { ...DEFAULT_SETTINGS, seats: 40 };
    const slots = bookingSlots(s, "2027-01-04", 12, taken, new Date("2027-01-04T12:00:00Z")); // 15:00
    expect(slots[0].time).toBe("15:30");
    expect(slots.find((x) => x.time === "18:00")?.free).toBe(false);
    expect(slots.find((x) => x.time === "16:00")?.free).toBe(true);
    expect(bookingSlots(s, "2027-01-03", 2, [], new Date("2027-01-04T12:00:00Z"))).toEqual([]);
  });
});

describe("телефон и статусы", () => {
  it("номер приводится к одному виду", () => {
    for (const p of ["8 999 123 45 67", "+7 (999) 123-45-67", "9991234567"]) expect(normalizePhone(p)).toBe("+79991234567");
    for (const p of ["123", "+1 202 555 0100 22", ""]) expect(normalizePhone(p)).toBeNull();
    expect(prettyPhone("+79991234567")).toBe("+7 (999) 123-45-67");
    expect(maskPhone("89991234567")).toBe("+7 (999) 123-45-67");
    expect([1, 3, 11, 22].map((n) => plural(n, "a", "b", "c"))).toEqual(["a", "b", "c", "b"]);
  });
  it("самовывоз не передаётся курьеру, закрытый заказ не меняется", () => {
    expect(canMoveOrder("pickup", "ready", "courier")).toBe(false);
    expect(canMoveOrder("delivery", "done", "cancelled")).toBe(false);
    expect(nextStatus("pickup", "ready")).toBe("done");
    expect(canMoveBooking("declined", "confirmed")).toBe(false);
  });
});

describe("Telegram", () => {
  const order = { number: 1042, type: "delivery", status: "new", name: "<b>Иван</b> & Co", phone: "+79991234567", address: { street: "Ленина", house: "1", building: "", entrance: "2", floor: "", apartment: "5", intercom: "" }, desiredAt: null, discount: 0, deliveryFee: 250, total: 1250, paymentMethod: "cash", comment: "" } as unknown as Parameters<typeof orderMessage>[0];
  it("экранирует ввод клиента и показывает всё нужное", () => {
    const t = orderMessage(order, [{ name: "Хинкали", quantity: 2, price: 500 }]);
    expect(t).toContain("НОВЫЙ ЗАКАЗ №1042");
    expect(t).toContain("&lt;b&gt;Иван&lt;/b&gt; &amp; Co");
    expect(t).toContain("Ленина, д. 1, подъезд 2, кв. 5");
  });
  it("данные кнопок влезают в лимит 64 байта", () => {
    for (const row of orderKeyboard({ number: 99999999, type: "delivery", status: "accepted" })) for (const b of row) expect(new TextEncoder().encode(b.callback_data).length).toBeLessThanOrEqual(64);
  });
});
