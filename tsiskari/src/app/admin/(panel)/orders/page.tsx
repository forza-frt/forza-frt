import { and, count, desc, eq, ilike, notInArray, or, sql, type SQL } from "drizzle-orm";
import type { Metadata } from "next";
import Link from "next/link";
import { OrderActions } from "@/components/admin/order-actions";
import { Empty, Filters, Head, OrderBadge } from "@/components/admin/parts";
import { formatAddress, ORDER_STATUS_LABEL, ORDER_STATUSES, ORDER_TYPE_LABEL, type OrderStatus } from "@/lib/domain";
import { prettyPhone, rub } from "@/lib/format";
import { dateTimeLabel } from "@/lib/time";
import { requireAdmin } from "@/server/auth";
import { db, orders } from "@/server/db";

export const metadata: Metadata = { title: "Заказы" };
const SIZE = 30;

export default async function OrdersPage({ searchParams }: { searchParams: Promise<{ status?: string; q?: string; page?: string }> }) {
  await requireAdmin();
  const p = await searchParams;
  const status = ORDER_STATUSES.includes(p.status as OrderStatus) ? (p.status as OrderStatus) : p.status === "all" ? "all" : null;
  const search = (p.q ?? "").trim().slice(0, 60);
  const page = Math.max(1, Math.trunc(Number(p.page)) || 1);
  const cond: (SQL | undefined)[] = [];
  if (search) {
    const digits = search.replace(/\D/g, "");
    cond.push(or(ilike(orders.name, `%${search.replace(/[\\%_]/g, "\\$&")}%`), digits.length >= 3 ? ilike(orders.phone, `%${digits.replace(/^8/, "7")}%`) : undefined, digits && digits.length < 9 ? eq(orders.number, Number(digits)) : undefined));
  } else if (!status) cond.push(notInArray(orders.status, ["done", "cancelled"]));
  else if (status !== "all") cond.push(eq(orders.status, status));
  const where = and(...cond);
  const [rows, [{ n }], counts] = await Promise.all([
    db.select().from(orders).where(where).orderBy(desc(orders.id)).limit(SIZE).offset((page - 1) * SIZE),
    db.select({ n: count() }).from(orders).where(where),
    db.select({ s: orders.status, n: sql<number>`count(*)`.mapWith(Number) }).from(orders).groupBy(orders.status),
  ]);
  const by = new Map(counts.map((c) => [c.s, c.n]));
  const pages = Math.ceil(n / SIZE);
  const link = (x: number) => `/admin/orders?${new URLSearchParams({ ...(p.status && { status: p.status }), ...(search && { q: search }), page: String(x) })}`;
  return (
    <>
      <Head title="Заказы">
        <form className="w-full sm:w-72"><input type="search" name="q" defaultValue={search} placeholder="Номер, имя или телефон" aria-label="Поиск заказа" className="field min-h-11! py-2!" /></form>
      </Head>
      <Filters items={[{ href: "/admin/orders", label: "В работе", on: !status && !search }, ...ORDER_STATUSES.map((s) => ({ href: `/admin/orders?status=${s}`, label: ORDER_STATUS_LABEL[s], on: status === s && !search, n: ["done", "cancelled"].includes(s) ? 0 : by.get(s) })), { href: "/admin/orders?status=all", label: "Все", on: status === "all" && !search }]} />
      <div className="mt-5 grid gap-3">
        {rows.length === 0 && <Empty>{search ? "Ничего не нашлось. Проверьте номер или телефон." : "Здесь пусто. Новые заказы появятся сами, обновлять страницу не нужно."}</Empty>}
        {rows.map((o) => (
          <article key={o.id} className={`grid gap-x-8 gap-y-3 border bg-white p-5 xl:grid-cols-[12rem_1fr_auto] xl:items-center ${o.status === "new" ? "border-wine" : "border-line"}`}>
            <div>
              <Link href={`/admin/orders/${o.id}`} className="tnum text-xl font-semibold hover:text-wine">№{o.number}</Link>
              <p className="mt-0.5 text-sm text-muted">{dateTimeLabel(o.createdAt)}</p>
              <div className="mt-2"><OrderBadge s={o.status} /></div>
            </div>
            <div className="min-w-0">
              <p><b className="font-medium">{ORDER_TYPE_LABEL[o.type]}</b>, {o.desiredAt ? dateTimeLabel(o.desiredAt) : "как можно скорее"}, <span className="tnum font-medium">{rub(o.total)}</span></p>
              <p>{o.name}, <a className="link tnum" href={`tel:${o.phone}`}>{prettyPhone(o.phone)}</a></p>
              {o.address && <p className="text-muted">{formatAddress(o.address)}</p>}
              {o.comment && <p className="text-muted [overflow-wrap:anywhere]">«{o.comment}»</p>}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <OrderActions id={o.id} type={o.type} status={o.status} />
              <Link href={`/admin/orders/${o.id}`} className="link">Состав</Link>
            </div>
          </article>
        ))}
      </div>
      {pages > 1 && <nav aria-label="Страницы" className="tnum mt-6 flex items-center gap-5">{page > 1 && <Link className="link" href={link(page - 1)}>Новее</Link>}<span>{page} из {pages}</span>{page < pages && <Link className="link" href={link(page + 1)}>Раньше</Link>}</nav>}
    </>
  );
}
