import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { z } from "zod";
import { LiveStatus } from "@/components/site/live-status";
import { formatAddress, isFinal, ORDER_FLOW, ORDER_STATUS_LABEL, PAYMENT_LABEL } from "@/lib/domain";
import { prettyPhone, rub } from "@/lib/format";
import { dateTimeLabel } from "@/lib/time";
import { getPublicOrder } from "@/server/orders";
import { getSettings } from "@/server/settings";

export const metadata: Metadata = { title: "Ваш заказ", robots: { index: false } };

export default async function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  const id = z.uuid().safeParse((await params).id);
  const o = id.success ? await getPublicOrder(id.data) : null;
  if (!o) notFound();
  const s = await getSettings();
  const flow = ORDER_FLOW[o.type];
  const at = flow.indexOf(o.status);
  const title = o.status === "cancelled" ? "Заказ отменён" : o.status === "done" ? "Приятного аппетита" : o.status === "new" ? "Спасибо, заказ принят" : ORDER_STATUS_LABEL[o.status];
  return (
    <div className="shell pt-28 pb-20 lg:pt-40 lg:pb-32">
      <p className="tnum text-xl">Заказ №{o.number}</p>
      <h1 className="t-1 mt-2 text-burgundy">{title}</h1>
      {o.status === "new" && <p className="mt-4 max-w-xl text-lg">Заказ сохранён и передан в кафе. Мы позвоним, если понадобится что‑то уточнить. Статус обновляется на этой странице.</p>}
      {o.status !== "cancelled" && (
        <ol className="mt-10 grid gap-y-3 md:grid-flow-col md:auto-cols-fr" aria-label="Ход заказа">
          {flow.map((st, i) => (
            <li key={st} aria-current={i === at ? "step" : undefined} className={`flex items-center gap-3 md:block md:border-t-2 md:pt-3 ${i <= at ? "md:border-wine" : "text-muted md:border-line"}`}>
              <span className={`size-2.5 rounded-full md:hidden ${i <= at ? "bg-wine" : "bg-line"}`} />
              <span className={i === at ? "font-semibold text-wine" : ""}>{ORDER_STATUS_LABEL[st]}</span>
            </li>
          ))}
        </ol>
      )}
      <div className="mt-12 grid gap-12 lg:grid-cols-2 lg:gap-20">
        <section>
          <h2 className="text-4xl text-burgundy">Состав</h2>
          <ul className="tnum mt-4">
            {o.items.map((i) => (
              <li key={i.id} className="flex justify-between gap-6 border-b border-line py-3">
                <span>{i.name} × {i.quantity}</span>
                <span className="whitespace-nowrap">{rub(i.price * i.quantity)}</span>
              </li>
            ))}
            {o.discount > 0 && <li className="flex justify-between py-3"><span>Скидка {o.promoCode}</span><span>−{rub(o.discount)}</span></li>}
            {o.type === "delivery" && <li className="flex justify-between py-3"><span>Доставка</span><span>{o.deliveryFee ? rub(o.deliveryFee) : "бесплатно"}</span></li>}
            <li className="flex justify-between border-t border-burgundy py-4 text-xl font-semibold"><span>Итого</span><span>{rub(o.total)}</span></li>
          </ul>
        </section>
        <section>
          <h2 className="text-4xl text-burgundy">{o.type === "pickup" ? "Самовывоз" : "Доставка"}</h2>
          <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-8 gap-y-3">
            <dt className="text-muted">{o.type === "pickup" ? "Забрать" : "Куда"}</dt>
            <dd>{o.address ? formatAddress(o.address) : s.address || "Химки, адрес кафе уточняется"}{o.type === "pickup" && <span className="block text-muted">Вы забираете заказ сами.</span>}</dd>
            <dt className="text-muted">Когда</dt><dd>{o.desiredAt ? dateTimeLabel(o.desiredAt) : "как можно скорее"}</dd>
            <dt className="text-muted">Оплата</dt><dd>{PAYMENT_LABEL[o.paymentMethod]}</dd>
            {s.phone && <><dt className="text-muted">Телефон кафе</dt><dd><a className="link tnum" href={`tel:${s.phone}`}>{prettyPhone(s.phone)}</a></dd></>}
          </dl>
          <LiveStatus url={`/api/orders/${o.publicId}`} status={o.status} final={isFinal(o.status)} canCancel={o.status === "new"} what="заказ" />
          {isFinal(o.status) && <Link href="/menu" className="btn btn-wine mt-8">Вернуться в меню</Link>}
        </section>
      </div>
    </div>
  );
}
