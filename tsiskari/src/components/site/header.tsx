"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "@/components/brand";
import { IconBag, IconBook, IconCalendar, IconClose, IconMenu, IconPin } from "@/components/icons";
import { Sheet } from "@/components/sheet";
import { cart, cartCount, useCart } from "@/lib/cart";
import { plural } from "@/lib/format";

const NAV = [
  ["/menu", "Меню"],
  ["/delivery", "Доставка"],
  ["/booking", "Бронирование"],
  ["/gallery", "Галерея"],
  ["/contacts", "Контакты"],
] as const;

const Count = ({ n }: { n: number }) =>
  n > 0 && <span className="tnum absolute -top-1.5 -right-2 grid h-5 min-w-5 place-items-center rounded-full bg-gold px-1 text-xs font-semibold text-charcoal">{n}</span>;
const cartLabel = (n: number) => (n ? `Корзина, ${n} ${plural(n, "блюдо", "блюда", "блюд")}` : "Корзина пуста");

export function Header({ phone, phoneHref, demo }: { phone: string; phoneHref: string; demo: boolean }) {
  const path = usePathname();
  const { lines } = useCart();
  const n = cartCount(lines);
  const [menu, setMenu] = useState(false);
  const [solid, setSolid] = useState(false);
  useEffect(() => {
    const f = () => setSolid(scrollY > 40);
    f();
    addEventListener("scroll", f, { passive: true });
    return () => removeEventListener("scroll", f);
  }, []);
  useEffect(() => setMenu(false), [path]);
  const over = path === "/" && !solid;

  return (
    <>
      <header className={`fixed inset-x-0 top-0 z-40 transition-colors ${over ? "text-cream" : "border-b border-line bg-warm text-burgundy"}`}>
        <div className="shell flex h-18 items-center justify-between gap-6 lg:h-20">
          <Link href="/" aria-label="ЦИСКАРИ, на главную">
            <Logo />
          </Link>
          <nav aria-label="Основная навигация" className="hidden items-center gap-8 lg:flex">
            {NAV.map(([href, label]) => (
              <Link key={href} href={href} aria-current={path === href ? "page" : undefined} className="border-b border-transparent py-1 hover:border-gold aria-[current=page]:border-gold">
                {label}
              </Link>
            ))}
          </nav>
          <div className="flex items-center gap-5">
            {phoneHref && (
              <a href={phoneHref} className="tnum hidden whitespace-nowrap xl:block">
                {phone}
              </a>
            )}
            <button type="button" onClick={cart.open} aria-label={cartLabel(n)} className="relative hidden p-1 lg:block">
              <IconBag className="size-6.5" />
              <Count n={n} />
            </button>
            <button type="button" onClick={() => setMenu(true)} aria-label="Открыть меню сайта" className="-mr-2 grid size-11 place-items-center lg:hidden">
              <IconMenu className="size-7" />
            </button>
          </div>
        </div>
      </header>

      <Sheet open={menu} onClose={() => setMenu(false)} label="Меню сайта" kind="full" className="bg-burgundy text-cream">
        <div className="shell flex h-full flex-col overflow-y-auto pb-8">
          <div className="flex h-18 shrink-0 items-center justify-between">
            <Logo />
            <button type="button" onClick={() => setMenu(false)} aria-label="Закрыть меню" className="-mr-2 grid size-11 place-items-center">
              <IconClose className="size-7" />
            </button>
          </div>
          <nav aria-label="Мобильная навигация" className="grid gap-1 py-6">
            {[["/", "Главная"], ...NAV].map(([href, label]) => (
              <Link key={href} href={href} onClick={() => setMenu(false)} aria-current={path === href ? "page" : undefined} className="font-display block py-2.5 text-3xl leading-none aria-[current=page]:text-gold">
                  {label}
              </Link>
            ))}
          </nav>
          <div className="mt-auto shrink-0 border-t border-cream/20 pt-5">
            {phoneHref ? <a href={phoneHref} className="tnum text-xl">{phone}</a> : <p className="text-cream/80">Телефон уточняется {demo && <span className="demo">DEMO</span>}</p>}
          </div>
        </div>
      </Sheet>
    </>
  );
}

/** Нижняя панель на телефоне: главные действия под большим пальцем. */
export function MobileBar() {
  const path = usePathname();
  const { lines } = useCart();
  const n = cartCount(lines);
  if (path === "/checkout") return null;
  const item = "flex flex-1 flex-col items-center justify-center gap-0.5 text-xs aria-[current=page]:text-gold";
  return (
    <nav aria-label="Быстрые действия" className="fixed inset-x-0 bottom-0 z-40 flex h-[calc(4rem+env(safe-area-inset-bottom))] bg-burgundy pb-[env(safe-area-inset-bottom)] text-cream lg:hidden">
      <Link href="/menu" aria-current={path === "/menu" ? "page" : undefined} className={item}>
        <IconBook />
        Меню
      </Link>
      <Link href="/booking" aria-current={path === "/booking" ? "page" : undefined} className={item}>
        <IconCalendar />
        Столик
      </Link>
      <Link href="/contacts" aria-current={path === "/contacts" ? "page" : undefined} className={item}>
        <IconPin />
        Контакты
      </Link>
      <button type="button" onClick={cart.open} aria-label={cartLabel(n)} className={item}>
        <span className="relative">
          <IconBag />
          <Count n={n} />
        </span>
        Корзина
      </button>
    </nav>
  );
}
