import { z } from "zod";
import { isDay } from "@/lib/time";
import { normalizePhone } from "@/lib/format";

const text = (max: number) => z.string().trim().max(max, `Не длиннее ${max} символов`);
const required = (max: number, msg: string) => text(max).min(1, msg);

const name = text(80).min(2, "Укажите имя");
const phone = z
  .string()
  .max(40)
  .transform((v, ctx) => {
    const p = normalizePhone(v);
    if (!p) ctx.addIssue({ code: "custom", message: "Укажите номер в формате +7 999 123-45-67" });
    return p ?? "";
  });
const consent = z.literal(true, "Без согласия мы не можем принять заявку");
const day = z.string().refine(isDay, "Выберите дату");
const time = z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/, "Выберите время");

const cart = z
  .array(z.object({ dishId: z.number().int().positive(), quantity: z.number().int().min(1).max(50) }))
  .min(1, "Корзина пуста")
  .max(60)
  .refine((c) => new Set(c.map((l) => l.dishId)).size === c.length, "Позиции повторяются");
const promo = text(40).transform((v) => v.toUpperCase());

export const quoteSchema = z.object({ type: z.enum(["delivery", "pickup"]), cart, promo: promo.optional() });

export const addressSchema = z.object({
  street: required(120, "Укажите улицу"),
  house: required(20, "Укажите дом"),
  building: text(20),
  entrance: text(10),
  floor: text(10),
  apartment: text(20),
  intercom: text(20),
});

const common = {
  requestId: z.uuid(),
  cart,
  promo: promo.optional(),
  /** Сумма, которую клиент видел на экране. */
  expectedTotal: z.number().int().nonnegative(),
  name,
  phone,
  comment: text(600),
  desired: z.object({ day, time }).nullable(),
  paymentMethod: z.enum(["cash", "card"]),
  consent,
};
export const orderSchema = z.discriminatedUnion("type", [
  z.object({ type: z.literal("delivery"), address: addressSchema, ...common }),
  z.object({ type: z.literal("pickup"), ...common }),
]);
export type OrderInput = z.output<typeof orderSchema>;

export const bookingSchema = z.object({
  requestId: z.uuid(),
  name,
  phone,
  day,
  time,
  guests: z.number().int().min(1, "Укажите число гостей").max(200),
  comment: text(600),
  wishes: text(600),
  consent,
});
export type BookingInput = z.output<typeof bookingSchema>;
