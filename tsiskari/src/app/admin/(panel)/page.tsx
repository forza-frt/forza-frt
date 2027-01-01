import { and, count, desc, eq, gte, inArray, ne, sql, sum } from "drizzle-orm";
import type { Metadata } from "next";
import Link from "next/link";
import { RevenueChart } from "@/components/admin/revenue-chart";
import { BookingBadge, Filters, Head, OrderBadge, Panel } from "@/components/admin/parts";
import { ORDER_TYPE_LABEL } from "@/lib/domain";
import { guestsLabel, rub } from "@/lib/format";
import { addDays, dateTimeLabel, dayLabel, mskDate, mskNow, toTime } from "@/lib/time";
import { requireAdmin } from "@/server/auth";
import { bookings, db, orderItems, orders } from "@/server/db";

export const metadata: Metadata = { title: "Сводка" };
const PERIODS = [[1, "Сегодня"], [7, "7 дней"], [30, "30 дней"]] as const;

export default async function Dashboard({ searchParams }: { searchParams: Promise<{ days?: string }> }) {
  await requireAdmin();
  const q = Number((await searchParams).days);
  const days = PERIODS.some(([d]) => d === q) ? q : 7;
  const today = mskNow(new Date()).day;
  const first = addDays(today, 1 - days);
  const since = gte(orders.createdAt, mskDate(first, 0));
  const day = sql<string>`to_char(${orders.createdAt} at time zone 'Europe/Moscow', 'YYYY-MM-DD')`;
  const done = sql`filter (where ${orders.status} = 'done')`;

  const [[t], byDay, [fresh], [bk], top, latest, upcoming] = await Promise.all([
    db.select({ all: count(), cancelled: sql<number>`count(*) filter (where ${orders.status} = 'cancelled')`.mapWith(Number), done: sql<number>`count(*) ${done}`.mapWith(Number), revenue: sql<number>`coalesce(sum(${orders.total}) ${done}, 0)`.mapWith(Number), delivery: sql<number>`count(*) filter (where ${orders.type} = 'delivery')`.mapWith(Number) }).from(orders).where(since),
    db.select({ day, revenue: sql<number>`coalesce(sum(${orders.total}) ${done}, 0)`.mapWith(Number), orders: count() }).from(orders).where(since).groupBy(day),
    db.select({ n: count() }).from(orders).where(eq(orders.status, "new")),
    db.select({ all: count(), fresh: sql<number>`count(*) filter (where ${bookings.status} = 'new')`.mapWith(Number), guests: sql<number>`coalesce(sum(${bookings.guests}) filter (where ${bookings.status} = 'confirmed'), 0)`.mapWith(Number) }).from(bookings).where(gte(bookings.day, today)),
    db.select({ name: orderItems.name, n: sum(orderItems.quantity).mapWith(Number) }).from(orderItems).innerJoin(orders, eq(orders.id, orderItems.orderId)).where(and(since, ne(orders.status, "cancelled"))).groupBy(orderItems.name).orderBy(desc(sum(orderItems.quantity))).limit(6),
    db.select().from(orders).orderBy(desc(orders.id)).limit(6),
    db.select().from(bookings).where(and(gte(bookings.day, today), inArray(bookings.status, ["new", "confirmed"]))).orderBy(bookings.day, bookings.startMin).limit(6),
  ]);
  const map = new Map(byDay.map((d) => [d.day, d]));
  const series = Array.from({ length: days }, (_, i) => {
    const d = addDays(first, i);
    return { label: dayLabel(d), short: String(Number(d.slice(8))), revenue: map.get(d)?.revenue ?? 0, orders: map.get(d)?.orders ?? 0 };
  });
  const stat = (label: string, value: string, note: string, href?: string) => {
    const body = (<><dt className="text-[.9375rem] text-muted">{label}</dt><dd className="mt-1 text-3xl font-semibold lg:text-[2.25rem] lg:leading-tight">{value}</dd><dd className="mt-1 text-sm text-muted">{note}</dd></>);
    return <div className="border border-line bg-white p-5">{href ? <Link href={href} className="block">{body}</Link> : body}</div>;
  };
  return (
    <>
      <Head title="Сводка"><Filters items={PERIODS.map(([d, label]) => ({ href: `/admin?days=${d}`, label, on: d === days }))} /></Head>
      <dl className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        {stat("Новые заказы", String(fresh.n), "ждут ответа сейчас", "/admin/orders?status=new")}
        {stat("Заказов за период", String(t.all), `доставка ${t.delivery}, самовывоз ${t.all - t.delivery}, отмен ${t.cancelled}`)}
        {stat("Выручка", rub(t.revenue), t.done ? `выполнено ${t.done}, средний чек ${rub(Math.round(t.revenue / t.done))}` : "считаем по выполненным заказам")}
        {stat("Брони впереди", String(bk.all), `новых ${bk.fresh}, подтверждено на ${guestsLabel(bk.guests)}`, "/admin/bookings")}
      </dl>
      {days > 1 && <Panel title="Выручка по дням" className="mt-3"><RevenueChart data={series} /></Panel>}
      <div className="mt-3 grid gap-3 xl:grid-cols-3">
        <Panel title="Последние заказы">
          {latest.length ? <ul>{latest.map((o) => (
            <li key={o.id} className="border-b border-line py-2.5 last:border-0"><Link href={`/admin/orders/${o.id}`} className="flex items-center justify-between gap-3"><span><span className="tnum font-medium">№{o.number}</span>, {ORDER_TYPE_LABEL[o.type].toLowerCase()}<span className="tnum block text-sm text-muted">{dateTimeLabel(o.createdAt)}, {rub(o.total)}</span></span><OrderBadge s={o.status} /></Link></li>
          ))}</ul> : <p className="text-muted">Заказов пока нет.</p>}
        </Panel>
        <Panel title="Ближайшие брони">
          {upcoming.length ? <ul>{upcoming.map((b) => (
            <li key={b.id} className="flex items-center justify-between gap-3 border-b border-line py-2.5 last:border-0"><span>{b.name}, {guestsLabel(b.guests)}<span className="tnum block text-sm text-muted">{dayLabel(b.day, today)}, {toTime(b.startMin)}</span></span><BookingBadge s={b.status} /></li>
          ))}</ul> : <p className="text-muted">Броней пока нет.</p>}
        </Panel>
        <Panel title="Чаще всего заказывают">
          {top.length ? <ol>{top.map((d) => (
            <li key={d.name} className="flex justify-between gap-4 border-b border-line py-2.5 last:border-0"><span>{d.name}</span><span className="tnum whitespace-nowrap">{d.n} шт.</span></li>
          ))}</ol> : <p className="text-muted">Появится после первых заказов.</p>}
        </Panel>
      </div>
    </>
  );
}
