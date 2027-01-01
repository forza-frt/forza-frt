import { count, eq } from "drizzle-orm";
import type { Metadata } from "next";
import { AdminNav } from "@/components/admin/nav";
import { AutoRefresh, NewAlert } from "@/components/admin/ui";
import { requireAdmin } from "@/server/auth";
import { bookings, db, orders } from "@/server/db";
import { flushSoon } from "@/server/telegram/outbox";

export const metadata: Metadata = { title: { default: "Панель", template: "%s — панель ЦИСКАРИ" }, robots: { index: false, follow: false } };

export default async function PanelLayout({ children }: { children: React.ReactNode }) {
  const admin = await requireAdmin();
  const [[o], [b]] = await Promise.all([
    db.select({ n: count() }).from(orders).where(eq(orders.status, "new")),
    db.select({ n: count() }).from(bookings).where(eq(bookings.status, "new")),
  ]);
  // Открытая панель обновляется каждые 20 секунд и заодно досылает застрявшие уведомления.
  flushSoon();
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[16rem_1fr]">
      <AdminNav orders={o.n} bookings={b.n} login={admin.login} />
      <main className="min-w-0 px-5 py-7 lg:px-10 lg:py-10">{children}</main>
      <AutoRefresh />
      <NewAlert orders={o.n} bookings={b.n} />
    </div>
  );
}
