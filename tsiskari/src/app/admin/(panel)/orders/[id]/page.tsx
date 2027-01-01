import { asc, eq } from "drizzle-orm";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { OrderActions } from "@/components/admin/order-actions";
import { Head, OrderBadge, Panel } from "@/components/admin/parts";
import { formatAddress, ORDER_STATUS_LABEL, ORDER_TYPE_LABEL, PAYMENT_LABEL } from "@/lib/domain";
import { prettyPhone, rub } from "@/lib/format";
import { dateTimeLabel } from "@/lib/time";
import { requireAdmin } from "@/server/auth";
import { db, orderEvents, orderItems, orders } from "@/server/db";

export const metadata: Metadata = { title: "Заказ" };

export default async function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  await requireAdmin();
  const id = Number((await params).id);
  const [o] = Number.isSafeInteger(id) && id > 0 && id < 2 ** 31 ? await db.select().from(orders).where(eq(orders.id, id)) : [];
  if (!o) notFound();
  const [items, events] = await Promise.all([
    db.select().from(orderItems).where(eq(orderItems.orderId, id)).orderBy(asc(orderItems.id)),
    db.select().from(orderEvents).where(eq(orderEvents.orderId, id)).orderBy(asc(orderEvents.id)),
  ]);
  const dt = "text-muted";
  return (
    <>
      <p className="mb-3"><Link href="/admin/orders" className="link">Все заказы</Link></p>
      <Head title={`Заказ №${o.number}`}><OrderBadge s={o.status} /></Head>
      <div className="mb-3 flex flex-wrap items-center gap-3"><OrderActions id={o.id} type={o.type} status={o.status} full /></div>
      <div className="grid gap-3 xl:grid-cols-[1.3fr_1fr]">
        <Panel title="Состав">
          <ul className="tnum">
            {items.map((i) => <li key={i.id} className="flex justify-between gap-5 border-b border-line py-2.5"><span>{i.name} <b className="font-semibold">× {i.quantity}</b></span><span className="whitespace-nowrap">{rub(i.price * i.quantity)}</span></li>)}
            {o.discount > 0 && <li className="flex justify-between py-2"><span>Скидка {o.promoCode}</span><span>−{rub(o.discount)}</span></li>}
            {o.type === "delivery" && <li className="flex justify-between py-2"><span>Доставка</span><span>{o.deliveryFee ? rub(o.deliveryFee) : "бесплатно"}</span></li>}
            <li className="flex justify-between border-t border-burgundy pt-3 text-xl font-semibold"><span>Итого</span><span>{rub(o.total)}</span></li>
          </ul>
        </Panel>
        <div className="grid content-start gap-3">
          <Panel title="Клиент">
            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 [overflow-wrap:anywhere]">
              <dt className={dt}>Имя</dt><dd>{o.name}</dd>
              <dt className={dt}>Телефон</dt><dd><a className="link tnum" href={`tel:${o.phone}`}>{prettyPhone(o.phone)}</a></dd>
              <dt className={dt}>Тип</dt><dd>{ORDER_TYPE_LABEL[o.type]}{o.type === "pickup" && ", клиент заберёт сам"}</dd>
              {o.address && <><dt className={dt}>Адрес</dt><dd>{formatAddress(o.address)}</dd></>}
              <dt className={dt}>Когда</dt><dd>{o.desiredAt ? dateTimeLabel(o.desiredAt) : "как можно скорее"}</dd>
              <dt className={dt}>Оплата</dt><dd>{PAYMENT_LABEL[o.paymentMethod]}, {o.paymentStatus === "paid" ? "оплачен" : "не оплачен"}</dd>
              {o.comment && <><dt className={dt}>Комментарий</dt><dd>{o.comment}</dd></>}
            </dl>
          </Panel>
          <Panel title="История">
            <ol>{events.map((e) => <li key={e.id} className="flex justify-between gap-4 border-b border-line py-2 last:border-0"><span>{ORDER_STATUS_LABEL[e.status]}<span className="block text-sm text-muted">{e.actor}</span></span><span className="tnum text-sm text-muted">{dateTimeLabel(e.createdAt)}</span></li>)}</ol>
          </Panel>
        </div>
      </div>
    </>
  );
}
