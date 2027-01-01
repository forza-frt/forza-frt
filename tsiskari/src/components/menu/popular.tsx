"use client";
import Link from "next/link";
import { AddButton } from "@/components/cart/add-button";
import { Reveal, Title } from "@/components/motion";
import type { CatalogDish } from "@/lib/domain";
import { rub } from "@/lib/format";
import { Demo, DishCard } from "./dish-card";
import { DishImage } from "./dish-image";
import { useDishSheet } from "./dish-sheet";

/** Первое блюдо — крупно, остальные — сеткой рядом: витрина, а не ровный ряд карточек. */
export function Popular({ dishes }: { dishes: CatalogDish[] }) {
  const { open, sheet } = useDishSheet();
  const [lead, ...rest] = dishes;
  if (!lead) return null;
  return (
    <section aria-labelledby="popular" className="shell py-20 lg:py-32">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <Title text="Популярные блюда" className="t-2 max-w-[14ch] text-burgundy" />
        <Link href="/menu" className="link text-lg text-wine">Всё меню</Link>
      </div>
      <div id="popular" className="mt-10 grid gap-x-8 gap-y-10 lg:mt-14 lg:grid-cols-12">
        <Reveal className="lg:col-span-6">
          <article data-dish className="group relative lg:sticky lg:top-28">
            <DishImage src={lead.image} alt={lead.name} sizes="(min-width:1024px) 46vw, 92vw" className="arch aspect-[4/5]" imgClassName="transition-transform duration-[1400ms] ease-soft group-hover:scale-105" />
            <div className="mt-6 flex flex-wrap items-start justify-between gap-5">
              <div className="max-w-sm">
                <h3 className="text-4xl text-burgundy lg:text-5xl">
                  <button type="button" onClick={() => open(lead)} className="text-left after:absolute after:inset-0 after:content-['']">{lead.name}</button>
                </h3>
                <p className="mt-3 text-muted">{lead.description}</p>
              </div>
              <div className="relative z-10 flex w-full items-center justify-between gap-4 sm:w-40 sm:flex-col sm:items-stretch">
                <p className="tnum text-2xl font-semibold whitespace-nowrap">{rub(lead.price)} {lead.isDemo && <Demo />}</p>
                <AddButton dish={lead} className="w-40" />
              </div>
            </div>
          </article>
        </Reveal>
        <ul className="grid gap-x-6 gap-y-8 sm:grid-cols-2 lg:col-span-6 lg:gap-y-12 lg:pt-24">
          {rest.slice(0, 6).map((d, i) => (
            <Reveal as="li" key={d.id} delay={(i % 2) * 0.1}>
              <DishCard dish={d} onOpen={open} />
            </Reveal>
          ))}
        </ul>
      </div>
      {sheet}
    </section>
  );
}
