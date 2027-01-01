import { headers } from "next/headers";
import Link from "next/link";
import { QuickBooking } from "@/components/booking/quick-booking";
import { Popular } from "@/components/menu/popular";
import { Hero } from "@/components/site/hero";
import { prettyPhone } from "@/lib/format";
import { addDays, hoursSummary, mskNow, toTime, windowOf } from "@/lib/time";
import { restaurantJsonLd } from "@/server/jsonld";
import { getCatalog } from "@/server/catalog";
import { getSettings } from "@/server/settings";

export default async function Home() {
  const [s, catalog, h] = await Promise.all([getSettings(), getCatalog(), headers()]);
  const today = mskNow(new Date()).day;
  const popular = catalog.dishes.filter((d) => d.popular);
  const windows = s.hours.map(windowOf).filter((w) => w !== null);
  const open = Math.min(...windows.map((w) => w.open));
  const last = Math.min(Math.max(...windows.map((w) => w.close)) - s.lastBookingBeforeClose, 1439);
  const times: string[] = [];
  for (let m = open; m <= last; m += s.bookingStep) times.push(toTime(m));

  return (
    <>
      <script type="application/ld+json" nonce={h.get("x-nonce") ?? undefined} dangerouslySetInnerHTML={{ __html: restaurantJsonLd(s) }} />
      <Hero delivery={s.deliveryEnabled || s.pickupEnabled} />

      <Popular dishes={popular} />

      {s.bookingEnabled && (
        <section className="bg-burgundy text-cream">
          <div className="shell grid items-end gap-7 py-12 lg:grid-cols-2 lg:gap-16 lg:py-16">
            <div>
              <h2 className="t-2">Забронировать столик</h2>
              <p className="mt-3 max-w-md text-cream/85">Выберите день, время и число гостей. Администратор проверит зал и подтвердит бронь.</p>
            </div>
            <QuickBooking today={today} maxDay={addDays(today, s.bookingDaysAhead)} maxGuests={s.maxGuests} times={times} />
          </div>
        </section>
      )}

      <section className="shell py-14 lg:py-20">
        <div className="flex flex-wrap items-baseline justify-between gap-4">
          <h2 className="t-2 text-burgundy">Как нас найти</h2>
          <Link href="/contacts" className="link text-wine">Контакты и карта</Link>
        </div>
        <dl className="mt-7 grid gap-6 sm:grid-cols-3">
          <div><dt className="text-muted">Адрес</dt><dd className="mt-1 text-lg">{s.address ? `Химки, ${s.address}` : "Химки, точный адрес уточняется"}</dd></div>
          <div><dt className="text-muted">Телефон</dt><dd className="mt-1 text-lg">{s.phone ? <a className="link tnum" href={`tel:${s.phone}`}>{prettyPhone(s.phone)}</a> : "Уточняется"}</dd></div>
          <div><dt className="text-muted">Часы работы {s.demoMode && <span className="demo">DEMO</span>}</dt>{hoursSummary(s.hours).map((x) => <dd key={x.days} className="tnum mt-1 text-lg">{x.days} {x.time}</dd>)}</div>
        </dl>
      </section>
    </>
  );
}
