import { and, asc, desc, eq, gte, inArray, lt, type SQL } from "drizzle-orm";
import type { Metadata } from "next";
import { BookingActions } from "@/components/admin/booking-actions";
import { BookingBadge, Empty, Filters, Head } from "@/components/admin/parts";
import { guestsLabel, prettyPhone } from "@/lib/format";
import { dayLabel, mskNow, peakLoad, toTime } from "@/lib/time";
import { requireAdmin } from "@/server/auth";
import { bookings, db } from "@/server/db";
import { getSettings } from "@/server/settings";

export const metadata: Metadata = { title: "Брони" };
const VIEWS = { new: "Новые", ahead: "Предстоящие", past: "Прошедшие", off: "Отклонённые и отменённые" };

export default async function BookingsPage({ searchParams }: { searchParams: Promise<{ view?: string }> }) {
  await requireAdmin();
  const v = (await searchParams).view ?? "";
  const view = v in VIEWS ? (v as keyof typeof VIEWS) : "ahead";
  const today = mskNow(new Date()).day;
  const where: Record<keyof typeof VIEWS, SQL | undefined> = {
    new: eq(bookings.status, "new"),
    ahead: and(gte(bookings.day, today), inArray(bookings.status, ["new", "confirmed"])),
    past: and(lt(bookings.day, today), inArray(bookings.status, ["new", "confirmed"])),
    off: inArray(bookings.status, ["declined", "cancelled"]),
  };
  const order = view === "past" || view === "off" ? [desc(bookings.day), desc(bookings.startMin)] : [asc(bookings.day), asc(bookings.startMin)];
  const [rows, s] = await Promise.all([db.select().from(bookings).where(where[view]).orderBy(...order).limit(200), getSettings()]);
  const days = [...new Set(rows.map((r) => r.day))];
  return (
    <>
      <Head title="Брони" />
      <Filters items={Object.entries(VIEWS).map(([k, label]) => ({ href: `/admin/bookings?view=${k}`, label, on: k === view }))} />
      {!rows.length && <div className="mt-5"><Empty>Здесь пусто. Новые заявки появятся сами.</Empty></div>}
      {days.map((day) => {
        const list = rows.filter((r) => r.day === day);
        return (
          <section key={day} className="mt-7">
            <h2 className="mb-3 flex flex-wrap items-baseline gap-x-4 text-2xl text-burgundy">
              {dayLabel(day, today)}
              {view === "ahead" && <span className="font-sans text-[.9375rem] text-muted">в пике занято {peakLoad(list, 0, 1440)} из {s.seats} мест</span>}
            </h2>
            <div className="grid gap-3">
              {list.map((b) => (
                <article key={b.id} className={`grid gap-x-8 gap-y-3 border bg-white p-5 xl:grid-cols-[9rem_1fr_auto] xl:items-center ${b.status === "new" ? "border-wine" : "border-line"}`}>
                  <div>
                    <p className="tnum text-xl font-semibold">{toTime(b.startMin)}</p>
                    <p>{guestsLabel(b.guests)}</p>
                  </div>
                  <div className="min-w-0 [overflow-wrap:anywhere]">
                    <p className="flex flex-wrap items-center gap-x-3 gap-y-1">№{b.id}, {b.name} <BookingBadge s={b.status} /></p>
                    <p><a className="link tnum" href={`tel:${b.phone}`}>{prettyPhone(b.phone)}</a></p>
                    {b.wishes && <p className="text-muted">Пожелания: {b.wishes}</p>}
                    {b.comment && <p className="text-muted">Комментарий: {b.comment}</p>}
                  </div>
                  <div className="flex flex-wrap items-center gap-3"><BookingActions id={b.id} status={b.status} /></div>
                </article>
              ))}
            </div>
          </section>
        );
      })}
    </>
  );
}
