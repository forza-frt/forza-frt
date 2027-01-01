import Link from "next/link";
import { Borjgali, Mark } from "@/components/brand";
import type { SiteSettings } from "@/lib/domain";
import { prettyPhone } from "@/lib/format";
import { hoursSummary } from "@/lib/time";

const LINKS = [
  ["/menu", "Меню"],
  ["/delivery", "Доставка и самовывоз"],
  ["/booking", "Бронирование"],
  ["/gallery", "Галерея"],
  ["/contacts", "Контакты"],
];
export const socials = (s: SiteSettings) =>
  ([["Telegram", s.telegramUrl], ["ВКонтакте", s.vkUrl], ["WhatsApp", s.whatsappUrl], ["Instagram*", s.instagramUrl]] as const).filter(([, url]) => url);

export function Footer({ s }: { s: SiteSettings }) {
  const links = socials(s);
  return (
    <footer className="relative overflow-hidden bg-burgundy-deep pb-24 text-cream lg:pb-0">
      <Borjgali className="spin-slow absolute -right-40 -bottom-40 size-[34rem] text-gold opacity-15" />
      <div className="shell relative grid gap-12 py-16 md:grid-cols-[1.4fr_1fr_1fr] lg:py-24">
        <div>
          <Mark className="h-14 w-auto text-gold" />
          <p className="font-display mt-6 text-5xl">ЦИСКАРИ</p>
          <p className="mt-3 max-w-xs text-cream/80">Грузинская кухня в Химках. Зал, доставка и самовывоз.</p>
        </div>
        <nav aria-label="Навигация в подвале">
          <ul className="grid gap-1">
            {LINKS.map(([href, label]) => (
              <li key={href}>
                <Link href={href} className="inline-block py-1.5 hover:text-gold">{label}</Link>
              </li>
            ))}
          </ul>
        </nav>
        <address className="grid content-start gap-4 not-italic">
          <p>{s.phone ? <a className="tnum text-xl hover:text-gold" href={`tel:${s.phone}`}>{prettyPhone(s.phone)}</a> : "Телефон уточняется"}</p>
          <p>{s.address || "Химки, Московская область. Точный адрес уточняется"}</p>
          <p className="tnum">
            {hoursSummary(s.hours).map((h) => (
              <span key={h.days} className="block">{h.days} {h.time}</span>
            ))}
            {s.demoMode && <span className="demo mt-1">DEMO</span>}
          </p>
          {links.length > 0 && (
            <ul className="flex flex-wrap gap-x-5 gap-y-1">
              {links.map(([name, url]) => (
                <li key={name}><a href={url} target="_blank" rel="noopener noreferrer" className="link">{name}</a></li>
              ))}
            </ul>
          )}
        </address>
      </div>
      <div className="shell relative flex flex-wrap justify-between gap-x-8 gap-y-2 border-t border-cream/15 py-6 text-sm text-cream/75">
        <p>© {new Date().getFullYear()} ЦИСКАРИ{s.legalName && `, ${s.legalName}`}{s.legalInn && `, ИНН ${s.legalInn}`}</p>
        <Link href="/privacy" className="link">Политика обработки персональных данных</Link>
        <Link href="/photo-credits" className="link">Авторы фотографий</Link>
        {s.instagramUrl && <p className="basis-full">* Принадлежит компании Meta, признанной экстремистской и запрещённой в России.</p>}
      </div>
    </footer>
  );
}
