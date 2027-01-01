"use client";
import Link from "next/link";
import type { CatalogDish } from "@/lib/domain";
import { DishCard } from "./dish-card";
import { useDishSheet } from "./dish-sheet";

export function Popular({ dishes }: { dishes: CatalogDish[] }) {
  const { open, sheet } = useDishSheet();
  if (!dishes.length) return null;
  return (
    <section aria-labelledby="popular" className="shell py-14 lg:py-20">
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h2 id="popular" className="t-2 text-burgundy">Популярные блюда</h2>
        <Link href="/menu" className="link text-wine">Всё меню</Link>
      </div>
      <ul className="mt-7 grid gap-x-6 gap-y-8 sm:grid-cols-2 lg:mt-9 lg:grid-cols-3 lg:gap-y-10">
        {dishes.slice(0, 6).map((d) => <li key={d.id}><DishCard dish={d} onOpen={open} /></li>)}
      </ul>
      {sheet}
    </section>
  );
}
