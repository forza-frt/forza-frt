"use client";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Consent, Field, focusFirstError, Honeypot, PhoneInput } from "@/components/form";
import { ApiError, post, uuid } from "@/lib/api";
import { cart, useCart } from "@/lib/cart";
import { PAYMENT_LABEL, type OrderType, type Quote } from "@/lib/domain";
import { rub } from "@/lib/format";
import type { OrderSlots } from "@/lib/time";
import { Stepper } from "./stepper";

type Props = {
  slots: Record<OrderType, OrderSlots>;
  deliveryEnabled: boolean;
  pickupEnabled: boolean;
  deliveryArea: string;
  address: string;
  minOrder: number;
};
const EMPTY_ADDRESS = { street: "", house: "", building: "", entrance: "", floor: "", apartment: "", intercom: "" };

export function Checkout(p: Props) {
  const router = useRouter();
  const { lines, ready } = useCart();
  const form = useRef<HTMLFormElement>(null);
  const requestId = useRef("");
  const [slots, setSlots] = useState(p.slots);
  const [type, setType] = useState<OrderType>(p.deliveryEnabled ? "delivery" : "pickup");
  const [f, setF] = useState({ name: "", phone: "", comment: "", website: "", consent: false, paymentMethod: "cash" });
  const [address, setAddress] = useState(EMPTY_ADDRESS);
  const [when, setWhen] = useState<{ asap: boolean; day: string; time: string }>({ asap: p.slots[p.deliveryEnabled ? "delivery" : "pickup"].asap, day: "", time: "" });
  const [promoInput, setPromoInput] = useState("");
  const [promo, setPromo] = useState("");
  const [quote, setQuote] = useState<Quote | null>(null);
  const [quoteError, setQuoteError] = useState("");
  const [retry, setRetry] = useState(0);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [fail, setFail] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");

  const s = slots[type];
  const asap = when.asap && s.asap;
  const day = s.days.find((d) => d.day === when.day) ?? s.days[0];
  const time = day?.times.includes(when.time) ? when.time : day?.times[0];
  const put = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => {
    setF((x) => ({ ...x, [k]: v }));
    setErrors((e) => ({ ...e, [k]: "" }));
  };
  const key = lines.map((l) => `${l.id}x${l.quantity}`).join();

  // Сумму всегда считает сервер: клиент только показывает ответ.
  useEffect(() => {
    if (!ready || !lines.length || state === "done") return;
    const c = new AbortController();
    setQuoteError("");
    const t = setTimeout(() => {
      post<Quote>("/api/quote", { type, cart: lines.map((l) => ({ dishId: l.id, quantity: l.quantity })), promo: promo || undefined }, c.signal)
        .then((q) => {
          setQuote(q);
          cart.sync(q.lines, q.missing);
        })
        .catch((e) => c.signal.aborted || setQuoteError(e.message));
    }, 200);
    return () => {
      clearTimeout(t);
      c.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- key описывает состав корзины
  }, [key, type, promo, ready, retry]);

  const stale = !quote || quote.lines.map((l) => `${l.dishId}x${l.quantity}`).join() !== key || (type === "pickup" && quote.deliveryFee > 0);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (state !== "idle" || !quote || stale) return;
    setState("busy");
    setFail("");
    setErrors({});
    requestId.current ||= uuid();
    try {
      const res = await post<{ publicId: string }>("/api/orders", {
        requestId: requestId.current,
        type,
        cart: lines.map((l) => ({ dishId: l.id, quantity: l.quantity })),
        promo: quote.promo?.ok ? quote.promo.code : undefined,
        expectedTotal: quote.total,
        ...f,
        ...(type === "delivery" ? { address } : {}),
        desired: asap ? null : day && time ? { day: day.day, time } : null,
      });
      // Корзину очищаем только после подтверждения, что заказ записан в базу.
      setState("done");
      router.push(`/order/${res.publicId}`);
      cart.clear();
    } catch (err) {
      const a = err as ApiError;
      setFail(a.message);
      setErrors(a.fields ?? {});
      const data = a.data as { quote?: Quote; slots?: OrderSlots } | undefined;
      if (data?.quote) {
        setQuote(data.quote);
        cart.sync(data.quote.lines, data.quote.missing);
      }
      if (data?.slots) setSlots((x) => ({ ...x, [type]: data.slots! }));
      focusFirstError(form.current);
      setState("idle");
    }
  }

  if (!ready || state === "done") return <div className="shell min-h-[60vh] py-16" role="status">{state === "done" ? "Заказ принят, открываем его страницу…" : ""}</div>;
  if (!lines.length)
    return (
      <div className="shell min-h-[50vh] py-20">
        <p className="t-2 font-display text-burgundy">Корзина пуста</p>
        <p className="mt-3 text-muted">Добавьте блюда, и здесь появится оформление.</p>
        <Link href="/menu" className="btn btn-wine mt-8">Открыть меню</Link>
      </div>
    );

  const addr = (k: keyof typeof EMPTY_ADDRESS, label: string, className: string, extra: object = {}) => (
    <Field label={label} error={errors[`address.${k}`]} className={className}>
      <input
        className="field"
        value={address[k]}
        onChange={(e) => {
          setAddress((x) => ({ ...x, [k]: e.target.value }));
          setErrors((x) => ({ ...x, [`address.${k}`]: "" }));
        }}
        {...extra}
      />
    </Field>
  );
  const choice = "cursor-pointer border border-line bg-white p-4 transition-colors hover:border-wine has-checked:border-wine has-checked:shadow-[inset_0_0_0_1px_var(--color-wine)] has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-gold has-disabled:cursor-not-allowed has-disabled:opacity-50";
  const blocked = stale || !quote.lines.length || quote.shortBy > 0 || (!asap && !time);

  return (
    <form ref={form} onSubmit={submit} noValidate className="shell relative grid gap-12 py-10 lg:grid-cols-[1fr_26rem] lg:gap-16 lg:py-16">
      <Honeypot value={f.website} onChange={(v) => put("website", v)} />
      <div className="grid content-start gap-12">
        <fieldset>
          <legend className="t-3 font-display mb-4 text-burgundy">Как получите заказ</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            {(["delivery", "pickup"] as const).map((t) => (
              <label key={t} className={choice}>
                <input type="radio" name="type" className="sr-only" checked={type === t} disabled={t === "delivery" ? !p.deliveryEnabled : !p.pickupEnabled} onChange={() => { setType(t); setWhen((w) => ({ ...w, asap: slots[t].asap })); setFail(""); }} />
                <span className="block text-lg font-medium">{t === "delivery" ? "Доставка" : "Самовывоз"}</span>
                <span className="block text-[.9375rem] text-muted">{t === "delivery" ? `Привезёт курьер: ${p.deliveryArea}` : "Заберёте сами в кафе"}</span>
              </label>
            ))}
          </div>
          <AnimatePresence mode="wait" initial={false}>
            <motion.div key={type} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }} className="mt-6">
              {type === "delivery" ? (
                <div className="grid grid-cols-6 gap-4">
                  {addr("street", "Улица", "col-span-6 sm:col-span-4", { autoComplete: "address-line1" })}
                  {addr("house", "Дом", "col-span-3 sm:col-span-1")}
                  {addr("building", "Корпус", "col-span-3 sm:col-span-1")}
                  {addr("entrance", "Подъезд", "col-span-3", { inputMode: "numeric" })}
                  {addr("floor", "Этаж", "col-span-3 sm:col-span-1", { inputMode: "numeric" })}
                  {addr("apartment", "Кв.", "col-span-3 sm:col-span-1")}
                  {addr("intercom", "Домофон", "col-span-3 sm:col-span-1")}
                </div>
              ) : (
                <div className="border-l-2 border-gold bg-cream px-5 py-4">
                  <p className="font-medium">Вы забираете заказ сами, курьера не будет.</p>
                  <p className="mt-1 text-muted">{p.address || "Химки. Точный адрес кафе уточняется"}. Назовите на месте номер заказа.</p>
                </div>
              )}
            </motion.div>
          </AnimatePresence>
        </fieldset>

        <fieldset>
          <legend className="t-3 font-display mb-4 text-burgundy">{type === "delivery" ? "Когда привезти" : "Когда заберёте"}</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className={choice}>
              <input type="radio" name="when" className="sr-only" disabled={!s.asap} checked={asap} onChange={() => setWhen((w) => ({ ...w, asap: true }))} />
              <span className="block text-lg font-medium">Как можно скорее</span>
              <span className="block text-[.9375rem] text-muted">{s.asap ? `Примерно через ${s.asapMinutes} мин` : "Сейчас кухня закрыта"}</span>
            </label>
            <label className={choice}>
              <input type="radio" name="when" className="sr-only" disabled={!s.days.length} checked={!asap} onChange={() => setWhen((w) => ({ ...w, asap: false }))} />
              <span className="block text-lg font-medium">К определённому времени</span>
              <span className="block text-[.9375rem] text-muted">Выберите день и час</span>
            </label>
          </div>
          {!asap && day && (
            <div className="mt-4 grid grid-cols-2 gap-4">
              <Field label="День" error={errors["desired.day"]}>
                <select className="field" value={day.day} onChange={(e) => setWhen((w) => ({ ...w, day: e.target.value }))}>
                  {s.days.map((d) => <option key={d.day} value={d.day}>{d.label}</option>)}
                </select>
              </Field>
              <Field label="Время" error={errors["desired.time"]}>
                <select className="field tnum" value={time} onChange={(e) => setWhen((w) => ({ ...w, day: day.day, time: e.target.value }))}>
                  {day.times.map((t) => <option key={t}>{t}</option>)}
                </select>
              </Field>
            </div>
          )}
          {!asap && !day && <p className="mt-4 text-bad">На ближайшие дни свободного времени нет.</p>}
        </fieldset>

        <fieldset>
          <legend className="t-3 font-display mb-4 text-burgundy">Кому</legend>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Имя" error={errors.name}><input className="field" autoComplete="given-name" value={f.name} onChange={(e) => put("name", e.target.value)} /></Field>
            <Field label="Телефон" error={errors.phone}><PhoneInput value={f.phone} onChange={(v) => put("phone", v)} /></Field>
            <Field label="Комментарий к заказу" optional error={errors.comment} className="sm:col-span-2">
              <textarea className="field" rows={3} maxLength={600} placeholder="Аллергия, острота, как найти подъезд" value={f.comment} onChange={(e) => put("comment", e.target.value)} />
            </Field>
          </div>
        </fieldset>

        <fieldset>
          <legend className="t-3 font-display mb-4 text-burgundy">Оплата при получении</legend>
          <div className="flex flex-wrap gap-x-8 gap-y-3">
            {Object.entries(PAYMENT_LABEL).map(([k, label]) => (
              <label key={k} className="flex min-h-11 cursor-pointer items-center gap-3">
                <input type="radio" name="pay" className="size-5 accent-wine" checked={f.paymentMethod === k} onChange={() => put("paymentMethod", k)} />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
      </div>

      <aside aria-label="Ваш заказ" className="h-fit bg-cream p-6 lg:sticky lg:top-28 lg:p-8">
        <h2 className="text-4xl text-burgundy">Ваш заказ</h2>
        <ul className="mt-5">
          {lines.map((l) => (
            <li key={l.id} className="border-b border-line py-3">
              <div className="flex justify-between gap-4">
                <span className="leading-snug">{l.name}</span>
                <span className="tnum whitespace-nowrap">{rub(l.price * l.quantity)}</span>
              </div>
              <Stepper id={l.id} name={l.name} quantity={l.quantity} className="mt-2" />
            </li>
          ))}
        </ul>

        <div className="mt-5">
          <label htmlFor="promo" className="mb-1.5 block text-[.9375rem] font-medium">Промокод</label>
          <div className="flex gap-2">
            <input id="promo" className="field min-w-0 uppercase" value={promoInput} maxLength={40} autoComplete="off" onChange={(e) => setPromoInput(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); setPromo(promoInput.trim()); } }} />
            {promo ? (
              <button type="button" className="btn btn-line shrink-0 px-4! text-wine" onClick={() => { setPromo(""); setPromoInput(""); }}>Убрать</button>
            ) : (
              <button type="button" className="btn btn-line shrink-0 px-4! text-wine" disabled={!promoInput.trim()} onClick={() => setPromo(promoInput.trim())}>Применить</button>
            )}
          </div>
          {promo && quote?.promo && <p role="status" className={`mt-1.5 text-sm ${quote.promo.ok ? "text-ok" : "text-bad"}`}>{quote.promo.message}</p>}
        </div>

        {quote && (
          <dl className={`tnum mt-6 grid grid-cols-[1fr_auto] gap-y-2 transition-opacity ${stale ? "opacity-40" : ""}`}>
            <dt>Блюда</dt><dd className="text-right">{rub(quote.subtotal)}</dd>
            {quote.discount > 0 && <><dt>Скидка</dt><dd className="text-right">−{rub(quote.discount)}</dd></>}
            <dt>{type === "delivery" ? "Доставка" : "Самовывоз"}</dt><dd className="text-right">{quote.deliveryFee ? rub(quote.deliveryFee) : "бесплатно"}</dd>
            <dt className="mt-2 border-t border-burgundy/25 pt-3 text-xl font-semibold">Итого</dt><dd className="mt-2 border-t border-burgundy/25 pt-3 text-right text-xl font-semibold">{rub(quote.total)}</dd>
          </dl>
        )}
        {quote && quote.shortBy > 0 && <p role="status" className="mt-3 text-[.9375rem] text-bad">Доставка от {rub(p.minOrder)}. Добавьте ещё на {rub(quote.shortBy)} или выберите самовывоз.</p>}
        {quote && !quote.shortBy && quote.freeDeliveryLeft !== null && <p className="mt-3 text-[.9375rem] text-muted">Ещё {rub(quote.freeDeliveryLeft)}, и доставка бесплатно.</p>}
        {quoteError && <p role="alert" className="mt-3 text-bad">{quoteError} <button type="button" className="link" onClick={() => setRetry((n) => n + 1)}>Повторить</button></p>}

        <div className="mt-6"><Consent checked={f.consent} onChange={(v) => put("consent", v)} error={errors.consent} /></div>
        {fail && <p role="alert" className="mt-4 border-l-2 border-bad bg-bad/8 px-4 py-3 text-bad">{fail}</p>}
        <button className="btn btn-wine mt-5 w-full" disabled={state === "busy" || blocked}>{state === "busy" ? "Сохраняем заказ…" : type === "delivery" ? "Заказать доставку" : "Заказать самовывоз"}</button>
      </aside>
    </form>
  );
}
