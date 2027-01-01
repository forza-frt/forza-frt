"use client";
import { AddButton } from "@/components/cart/add-button";
import type { CatalogDish } from "@/lib/domain";
import { rub } from "@/lib/format";
import { DishImage } from "./dish-image";

export const Demo = () => <span className="demo align-middle">DEMO</span>;

/** На телефоне — строка с фото слева, с планшета — вертикальная карточка. */
export function DishCard({ dish, onOpen }: { dish: CatalogDish; onOpen: (d: CatalogDish) => void }) {
  return (
    <article data-dish className="group relative grid h-full grid-cols-[7.5rem_1fr] gap-x-4 sm:grid-cols-1 sm:grid-rows-[auto_1fr]">
      <DishImage
        src={dish.image}
        alt={dish.name}
        sizes="(min-width:1280px) 300px, (min-width:1024px) 31vw, (min-width:640px) 46vw, 120px"
        className="h-full min-h-36 sm:aspect-[5/4] sm:h-auto"
        imgClassName="transition-transform duration-1000 ease-soft group-hover:scale-[1.06]"
      />
      <div className="flex flex-col sm:pt-4">
        <h3 className="t-3 text-burgundy">
          <button type="button" onClick={() => onOpen(dish)} className="text-left after:absolute after:inset-0 after:content-['']">
            {dish.name}
          </button>
        </h3>
        <p className="mt-1.5 line-clamp-2 text-[.9375rem] leading-snug text-muted sm:line-clamp-3">{dish.description}</p>
        <div className="relative z-10 mt-auto flex flex-wrap items-center justify-between gap-x-3 gap-y-2 pt-3 sm:pt-4">
          <p className="leading-tight">
            <span className="tnum text-lg font-semibold whitespace-nowrap">{rub(dish.price)}</span>
            <span className="block text-sm text-muted">
              {dish.portion} {dish.isDemo && <Demo />}
            </span>
          </p>
          <AddButton dish={dish} className="w-34" />
        </div>
      </div>
    </article>
  );
}
