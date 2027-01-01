"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import { Logo } from "@/components/brand";
import { IconBag, IconBook, IconCalendar, IconChart, IconGear, IconImage, IconOut, IconTag } from "@/components/icons";
import { logoutAction } from "@/server/admin-actions";

const NAV = [
  ["/admin", "Сводка", IconChart],
  ["/admin/orders", "Заказы", IconBag],
  ["/admin/bookings", "Брони", IconCalendar],
  ["/admin/menu", "Меню", IconBook],
  ["/admin/promos", "Промокоды", IconTag],
  ["/admin/gallery", "Галерея", IconImage],
  ["/admin/settings", "Настройки", IconGear],
] as const;

export function AdminNav({ orders, bookings, login }: { orders: number; bookings: number; login: string }) {
  const path = usePathname();
  const nav = useRef<HTMLElement>(null);
  useEffect(() => {
    const on = nav.current?.querySelector<HTMLElement>("[aria-current]");
    if (on) nav.current!.scrollLeft = on.offsetLeft - (innerWidth - on.offsetWidth) / 2;
  }, [path]);
  const badge: Record<string, number> = { "/admin/orders": orders, "/admin/bookings": bookings };
  return (
    <div className="bg-burgundy text-cream lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col">
      <div className="flex items-center justify-between px-5 py-3 lg:block lg:px-7 lg:py-8">
        <Link href="/" aria-label="Открыть сайт"><Logo /></Link>
        <form action={logoutAction} className="lg:hidden">
          <button className="grid size-11 place-items-center" aria-label="Выйти"><IconOut /></button>
        </form>
      </div>
      <nav ref={nav} aria-label="Разделы панели" className="no-bar flex overflow-x-auto px-3 pb-2 lg:block lg:flex-1 lg:px-4">
        {NAV.map(([href, label, Icon]) => {
          const on = href === "/admin" ? path === href : path.startsWith(href);
          return (
            <Link key={href} href={href} aria-current={on ? "page" : undefined} className={`flex min-h-11 shrink-0 items-center gap-2.5 px-3 whitespace-nowrap transition-colors lg:gap-3.5 ${on ? "bg-cream text-burgundy" : "hover:bg-cream/10"}`}>
              <Icon className="size-5" />
              {label}
              {badge[href] > 0 && <span className="tnum ml-auto grid h-5 min-w-5 place-items-center rounded-full bg-gold px-1.5 text-xs font-semibold text-charcoal">{badge[href]}</span>}
            </Link>
          );
        })}
      </nav>
      <form action={logoutAction} className="hidden border-t border-cream/15 px-7 py-5 lg:block">
        <p className="text-sm text-cream/75">{login}</p>
        <button className="link mt-1">Выйти</button>
      </form>
    </div>
  );
}
