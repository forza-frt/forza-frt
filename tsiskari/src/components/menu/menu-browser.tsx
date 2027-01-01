"use client";
import { AnimatePresence, motion } from "motion/react";
import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { IconClose, IconSearch } from "@/components/icons";
import { SOFT } from "@/components/motion";
import type { CatalogCategory, CatalogDish } from "@/lib/domain";
import { plural } from "@/lib/format";
import { DishCard } from "./dish-card";
import { useDishSheet } from "./dish-sheet";

const norm = (s: string) => s.toLowerCase().replace(/ё/g, "е");

export function MenuBrowser({ categories, dishes, initial }: { categories: CatalogCategory[]; dishes: CatalogDish[]; initial: string | null }) {
  const [active, setActive] = useState(initial);
  const [query, setQuery] = useState("");
  const q = norm(useDeferredValue(query).trim());
  const { open, sheet } = useDishSheet();
  const top = useRef<HTMLDivElement>(null);
  const chips = useRef<HTMLDivElement>(null);

  const groups = useMemo(() => {
    const words = q.split(/\s+/).filter(Boolean);
    const hit = (d: CatalogDish) => {
      const hay = norm(`${d.name} ${d.description} ${d.composition}`);
      return words.every((w) => hay.includes(w));
    };
    return categories
      // Поиск идёт по всему меню, даже если выбрана категория.
      .filter((c) => q || !active || c.slug === active)
      .map((c) => ({ ...c, items: dishes.filter((d) => d.categoryId === c.id && hit(d)) }))
      .filter((c) => c.items.length);
  }, [categories, dishes, active, q]);
  const found = groups.reduce((s, g) => s + g.items.length, 0);

  useEffect(() => {
    const box = chips.current;
    const el = box?.querySelector<HTMLElement>("[aria-pressed=true]");
    if (box && el) box.scrollTo({ left: el.offsetLeft - box.clientWidth / 2 + el.clientWidth / 2, behavior: "smooth" });
  }, [active]);

  const pick = (slug: string | null) => {
    setActive(slug);
    setQuery("");
    history.replaceState(null, "", slug ? `/menu?c=${slug}` : "/menu");
    const y = (top.current?.getBoundingClientRect().top ?? 0) + scrollY;
    if (scrollY > y) window.scrollTo({ top: y });
  };

  return (
    <>
      <div ref={top} />
      <div className="sticky top-0 z-30 border-b border-line bg-warm">
        <div className="shell flex flex-col gap-x-8 gap-y-1 py-2 lg:flex-row lg:items-center">
          <div ref={chips} role="group" aria-label="Категории меню" className="no-bar relative -mx-5 flex gap-6 overflow-x-auto px-5 lg:mx-0 lg:min-w-0 lg:flex-1 lg:px-0">
            {[{ slug: null, name: "Всё меню" }, ...categories].map((c) => {
              const on = !q && active === c.slug;
              return (
                <button key={c.slug ?? "all"} type="button" aria-pressed={on} onClick={() => pick(c.slug)} className={`relative min-h-11 shrink-0 whitespace-nowrap transition-colors ${on ? "text-wine" : "text-muted hover:text-charcoal"}`}>
                  {c.name}
                  {on && <motion.span layoutId="chip" className="absolute inset-x-0 bottom-1 h-0.5 bg-gold" transition={{ duration: 0.45, ease: SOFT }} />}
                </button>
              );
            })}
          </div>
          <div className="relative shrink-0 lg:w-64">
            <IconSearch className="pointer-events-none absolute top-1/2 left-0 size-5 -translate-y-1/2 text-wine" />
            <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Найти блюдо" aria-label="Поиск по меню" className="h-11 w-full border-b border-line bg-transparent pr-11 pl-8 outline-none placeholder:text-muted focus:border-wine [&::-webkit-search-cancel-button]:hidden" />
            {query && (
              <button type="button" onClick={() => setQuery("")} aria-label="Очистить поиск" className="absolute top-0 right-0 grid size-11 place-items-center text-muted">
                <IconClose className="size-4.5" />
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="shell min-h-[60vh] py-10 lg:py-16">
        <p className="sr-only" role="status">{q ? `Найдено: ${found} ${plural(found, "блюдо", "блюда", "блюд")}` : ""}</p>
        {groups.map((g) => (
          <section key={g.id} aria-labelledby={`c-${g.slug}`} className="mb-14 last:mb-0 lg:mb-20">
            <h2 id={`c-${g.slug}`} className="t-2 mb-6 text-burgundy lg:mb-8">{g.name}</h2>
            <ul className="grid gap-x-6 gap-y-6 sm:grid-cols-2 sm:gap-y-10 lg:grid-cols-3 xl:grid-cols-4">
              <AnimatePresence mode="popLayout">
                {g.items.map((d, i) => (
                  <motion.li key={d.id} layout="position" initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.96 }} transition={{ duration: 0.5, delay: Math.min(i, 6) * 0.04, ease: SOFT }} className="border-b border-line pb-6 sm:border-0 sm:pb-0">
                    <DishCard dish={d} onOpen={open} />
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
          </section>
        ))}
        {!found && (
          <div className="py-16 text-center">
            <p className="font-display text-4xl text-burgundy">{q ? "Такого блюда не нашлось" : "Меню обновляется"}</p>
            <p className="mt-3 text-muted">{q ? "Попробуйте другое слово, например «сыр» или «баранина»." : "Загляните чуть позже или позвоните нам."}</p>
            {q && <button type="button" className="btn btn-line mt-7 text-wine" onClick={() => pick(null)}>Показать всё меню</button>}
          </div>
        )}
      </div>
      {sheet}
    </>
  );
}
