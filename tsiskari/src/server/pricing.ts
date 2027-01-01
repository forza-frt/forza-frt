import type { OrderType, Quote, SiteSettings } from "@/lib/domain";

export type PricedDish = { id: number; name: string; price: number; image: string | null; isDemo: boolean };
export type Promo = {
  code: string;
  kind: "percent" | "fixed";
  value: number;
  minSubtotal: number;
  usageLimit: number | null;
  usedCount: number;
  expiresOn: string | null;
  active: boolean;
};

type Terms = Pick<SiteSettings, "minOrder" | "deliveryFee" | "freeDeliveryFrom">;

/** Единственное место, где считаются деньги. Цены приходят из базы, а не от клиента. */
export function calculate(
  cart: { dishId: number; quantity: number }[],
  menu: PricedDish[],
  type: OrderType,
  terms: Terms,
  promoInput: { code: string; promo: Promo | null; today: string } | null,
): Quote {
  const byId = new Map(menu.map((d) => [d.id, d]));
  const lines: Quote["lines"] = [];
  const missing: number[] = [];
  for (const c of cart) {
    const d = byId.get(c.dishId);
    if (d) lines.push({ dishId: d.id, name: d.name, price: d.price, quantity: c.quantity, image: d.image, isDemo: d.isDemo });
    else missing.push(c.dishId);
  }
  const subtotal = lines.reduce((s, l) => s + l.price * l.quantity, 0);

  let discount = 0;
  let promo: Quote["promo"] = null;
  if (promoInput) {
    const p = promoInput.promo;
    const fail = (message: string) => ({ code: promoInput.code, ok: false, message });
    if (!p || !p.active) promo = fail("Такого промокода нет");
    else if (p.expiresOn && p.expiresOn < promoInput.today) promo = fail("Срок действия промокода истёк");
    else if (p.usageLimit !== null && p.usedCount >= p.usageLimit) promo = fail("Промокод уже использован максимальное число раз");
    else if (subtotal < p.minSubtotal) promo = fail(`Промокод действует от ${p.minSubtotal} ₽`);
    else {
      discount = Math.min(subtotal, p.kind === "percent" ? Math.floor((subtotal * p.value) / 100) : p.value);
      promo = { code: p.code, ok: true, message: p.kind === "percent" ? `Скидка ${p.value}%` : `Скидка ${p.value} ₽` };
    }
  }

  const goods = subtotal - discount;
  const delivery = type === "delivery";
  const free = terms.freeDeliveryFrom !== null && goods >= terms.freeDeliveryFrom;
  const deliveryFee = delivery && lines.length && !free ? terms.deliveryFee : 0;
  return {
    lines,
    missing,
    subtotal,
    discount,
    deliveryFee,
    total: goods + deliveryFee,
    promo,
    // Минимум сверяем с суммой до скидки: промокод не должен мешать оформить заказ.
    shortBy: delivery ? Math.max(0, terms.minOrder - subtotal) : 0,
    freeDeliveryLeft: delivery && terms.freeDeliveryFrom !== null && !free ? terms.freeDeliveryFrom - goods : null,
  };
}
