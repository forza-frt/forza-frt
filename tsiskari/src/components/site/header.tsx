"use client";
import { AnimatePresence, motion, useMotionValueEvent, useScroll } from "motion/react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "@/components/brand";
import { IconBag, IconBook, IconCalendar, IconClose, IconMenu, IconPin } from "@/components/icons";
import { SOFT } from "@/components/motion";
import { Sheet } from "@/components/sheet";
import { cart, cartCount, cartSum, useCart } from "@/lib/cart";
import { plural, rub } from "@/lib/format";

const NAV = [
  ["/menu", "Меню"],
  ["/delivery", "Доставка"],
  ["/booking", "Бронирование"],
  ["/gallery", "Галерея"],
  ["/contacts", "Контакты"],
] as const;

function Count({ n }: { n: number }) {
  return (
    <AnimatePresence mode="popLayout">
      {n > 0 && (
        <motion.span key={n} initial={{ scale: 0.3, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.3, opacity: 0 }} transition={{ type: "spring", stiffness: 480, damping: 22 }} className="tnum absolute -top-1.5 -right-2 grid h-5 min-w-5 place-items-center rounded-full bg-gold px-1 text-xs font-semibold text-charcoal">
          {n}
        </motion.span>
      )}
    </AnimatePresence>
  );
}
const cartLabel = (n: number) => (n ? `Корзина, ${n} ${plural(n, "блюдо", "блюда", "блюд")}` : "Корзина пуста");

export function Header({ phone, phoneHref, demo }: { phone: string; phoneHref: string; demo: boolean }) {
  const path = usePathname();
  const { lines } = useCart();
  const n = cartCount(lines);
  const [menu, setMenu] = useState(false);
  const [solid, setSolid] = useState(false);
  const [hidden, setHidden] = useState(false);
  const { scrollY } = useScroll();
  useMotionValueEvent(scrollY, "change", (y) => {
    const prev = scrollY.getPrevious() ?? 0;
    setSolid(y > 40);
    setHidden(y > 500 && y > prev);
  });
  useEffect(() => setMenu(false), [path]);
  const over = path === "/" && !solid;

  return (
    <>
      <motion.header
        animate={{ y: hidden ? "-100%" : 0 }}
        transition={{ duration: 0.45, ease: SOFT }}
        onFocusCapture={() => setHidden(false)}
        className={`fixed inset-x-0 top-0 z-40 transition-colors duration-500 ${over ? "text-cream" : "border-b border-line bg-warm text-burgundy"}`}
      >
        <div className="shell flex h-18 items-center justify-between gap-6 lg:h-20">
          <Link href="/" aria-label="ЦИСКАРИ, на главную">
            <Logo />
          </Link>
          <nav aria-label="Основная навигация" className="hidden items-center gap-8 lg:flex">
            {NAV.map(([href, label]) => (
              <Link key={href} href={href} aria-current={path === href ? "page" : undefined} className="group relative py-2 text-base">
                {label}
                <span className={`absolute inset-x-0 bottom-1 h-px origin-left bg-gold transition-transform duration-500 ease-soft group-hover:scale-x-100 ${path === href ? "" : "scale-x-0"}`} />
              </Link>
            ))}
          </nav>
          <div className="flex items-center gap-5">
            {phoneHref && (
              <a href={phoneHref} className="tnum hidden whitespace-nowrap xl:block">
                {phone}
              </a>
            )}
            <button type="button" data-cart-target onClick={cart.open} aria-label={cartLabel(n)} className="relative hidden p-1 lg:block">
              <IconBag className="size-6.5" />
              <Count n={n} />
            </button>
            <button type="button" onClick={() => setMenu(true)} aria-label="Открыть меню сайта" className="-mr-2 grid size-11 place-items-center lg:hidden">
              <IconMenu className="size-7" />
            </button>
          </div>
        </div>
      </motion.header>

      {/* Шапка спрятана при прокрутке вниз, но корзина должна оставаться под рукой. */}
      <AnimatePresence>
        {hidden && n > 0 && path !== "/checkout" && (
          <motion.button
            type="button"
            data-cart-target
            onClick={cart.open}
            aria-label={cartLabel(n)}
            initial={{ opacity: 0, y: 30 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 30 }}
            transition={{ duration: 0.35, ease: SOFT }}
            className="tnum fixed right-8 bottom-8 z-40 hidden h-14 items-center gap-3 bg-burgundy px-6 font-medium text-cream hover:bg-wine lg:flex"
          >
            <IconBag />
            {rub(cartSum(lines))}
          </motion.button>
        )}
      </AnimatePresence>

      <Sheet open={menu} onClose={() => setMenu(false)} label="Меню сайта" kind="full" className="bg-burgundy text-cream">
        <div className="shell flex h-full flex-col overflow-y-auto pb-8">
          <div className="flex h-18 shrink-0 items-center justify-between">
            <Logo />
            <button type="button" onClick={() => setMenu(false)} aria-label="Закрыть меню" className="-mr-2 grid size-11 place-items-center">
              <IconClose className="size-7" />
            </button>
          </div>
          <motion.nav aria-label="Мобильная навигация" className="my-auto grid gap-1 py-8" initial="off" animate="on" transition={{ staggerChildren: 0.06, delayChildren: 0.12 }}>
            {[["/", "Главная"], ...NAV].map(([href, label]) => (
              <motion.div key={href} variants={{ off: { opacity: 0, x: -28 }, on: { opacity: 1, x: 0 } }} transition={{ duration: 0.6, ease: SOFT }}>
                <Link href={href} onClick={() => setMenu(false)} aria-current={path === href ? "page" : undefined} className="font-display block py-2 text-[2.5rem] leading-none aria-[current=page]:text-gold">
                  {label}
                </Link>
              </motion.div>
            ))}
          </motion.nav>
          <div className="shrink-0 border-t border-cream/20 pt-5">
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
        <span data-cart-target className="relative">
          <IconBag />
          <Count n={n} />
        </span>
        Корзина
      </button>
    </nav>
  );
}
