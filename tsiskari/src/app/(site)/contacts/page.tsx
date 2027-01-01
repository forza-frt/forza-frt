import type { Metadata } from "next";
import Link from "next/link";
import { socials } from "@/components/site/footer";
import { MapBox } from "@/components/site/map-box";
import { PageHead } from "@/components/site/page-head";
import { prettyPhone } from "@/lib/format";
import { hoursSummary, minutesLeft } from "@/lib/time";
import { getSettings } from "@/server/settings";

export const metadata: Metadata = { title: "Контакты", description: "Как найти грузинское кафе ЦИСКАРИ в Химках: адрес, телефон и часы работы.", alternates: { canonical: "/contacts" } };

export default async function ContactsPage() {
  const s = await getSettings();
  const links = socials(s);
  const open = minutesLeft(s.hours, new Date()) > 0;
  const demo = s.demoMode && <span className="demo">DEMO</span>;
  const dt = "text-muted";
  return (
    <>
      <PageHead title="Контакты" />
      <div className="shell grid gap-12 py-12 lg:grid-cols-2 lg:gap-20 lg:py-20">
        <div>
          <dl className="grid gap-7 text-lg">
            <div><dt className={dt}>Адрес</dt><dd className="font-display text-3xl">{s.address || "Химки, Московская область"}</dd>{!s.address && <dd className="mt-1 text-base">Точный адрес уточняется. {demo}</dd>}</div>
            <div><dt className={dt}>Телефон</dt><dd className="font-display text-3xl">{s.phone ? <a className="tnum" href={`tel:${s.phone}`}>{prettyPhone(s.phone)}</a> : <>Уточняется</>}</dd></div>
            <div>
              <dt className={dt}>Часы работы {demo}</dt>
              {hoursSummary(s.hours).map((h) => <dd key={h.days} className="tnum">{h.days} {h.time}</dd>)}
              <dd className={open ? "text-ok" : "text-muted"}>{open ? "Сейчас открыто" : "Сейчас закрыто"}</dd>
            </div>
            {links.length > 0 && <div><dt className={dt}>Мы в сети</dt>{links.map(([n, u]) => <dd key={n}><a className="link" href={u} target="_blank" rel="noopener noreferrer">{n}</a></dd>)}</div>}
          </dl>
          <Link href="/booking" className="btn btn-wine mt-10">Забронировать столик</Link>
        </div>
        <MapBox address={s.address} lat={s.latitude} lon={s.longitude} />
      </div>
    </>
  );
}
