import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { Parallax, Reveal } from "@/components/motion";
import { PageHead } from "@/components/site/page-head";
import { rub } from "@/lib/format";
import { hoursSummary } from "@/lib/time";
import { getSettings } from "@/server/settings";

export const metadata: Metadata = { title: "Доставка и самовывоз", description: "Доставка грузинской кухни по Химкам и самовывоз из кафе ЦИСКАРИ: условия, стоимость и время.", alternates: { canonical: "/delivery" } };

export default async function DeliveryPage() {
  const s = await getSettings();
  const delivery: [string, string][] = [
    ["Куда везём", s.deliveryArea],
    ["Минимальный заказ", rub(s.minOrder)],
    ["Стоимость", s.deliveryFee ? rub(s.deliveryFee) : "бесплатно"],
    ...(s.freeDeliveryFrom !== null ? [["Бесплатно", `от ${rub(s.freeDeliveryFrom)}`] as [string, string]] : []),
    ["Время", `примерно ${s.prepMinutes + s.deliveryMinutes} минут`],
  ];
  const pickup: [string, string][] = [
    ["Где забрать", s.address || "адрес уточняется"],
    ["Минимальный заказ", "нет"],
    ["Время", `примерно ${s.prepMinutes} минут`],
  ];
  const block = (title: string, text: string, rows: [string, string][], on: boolean) => (
    <Reveal>
      <h2 className="t-2 text-burgundy">{title}</h2>
      {on ? (
        <>
          <p className="mt-3 max-w-md">{text}</p>
          <dl className="mt-6">
            {rows.map(([k, v]) => (
              <div key={k} className="flex justify-between gap-6 border-b border-line py-3.5">
                <dt className="text-muted">{k}</dt>
                <dd className="tnum text-right font-medium">{v}</dd>
              </div>
            ))}
          </dl>
        </>
      ) : <p className="mt-3">Сейчас не работает.</p>}
    </Reveal>
  );
  return (
    <>
      <PageHead title="Доставка и самовывоз">
        <p>Принимаем заказы на сайте в часы работы. {hoursSummary(s.hours).map((h) => `${h.days} ${h.time}`).join(", ")}. {s.demoMode && <span className="demo">DEMO</span>}</p>
        <Link href="/menu" className="btn btn-wine mt-7">Выбрать блюда</Link>
      </PageHead>
      <div className="shell grid gap-14 py-14 lg:grid-cols-12 lg:gap-16 lg:py-24">
        <div className="grid content-start gap-16 lg:col-span-7">
          {block("Доставка", "Упакуем горячее отдельно от холодного и привезём к двери. Оплата курьеру.", delivery, s.deliveryEnabled)}
          {block("Самовывоз", "Вы забираете заказ сами: выберите время, приходите и назовите номер заказа.", pickup, s.pickupEnabled)}
          <p className="text-muted">Пока статус заказа «Новый», его можно отменить на странице заказа. Позже — по телефону.</p>
        </div>
        <Parallax className="arch aspect-[3/4] lg:col-span-5" amount={6}>
          <Image src="/photos/delivery.jpg" alt="Хачапури с сыром" fill sizes="(min-width:1024px) 38vw, 92vw" className="object-cover" />
        </Parallax>
      </div>
    </>
  );
}
