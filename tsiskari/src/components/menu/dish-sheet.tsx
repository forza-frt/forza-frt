"use client";
import { useState } from "react";
import { AddButton } from "@/components/cart/add-button";
import { IconClose } from "@/components/icons";
import { Sheet } from "@/components/sheet";
import type { CatalogDish } from "@/lib/domain";
import { rub } from "@/lib/format";
import { Demo } from "./dish-card";
import { DishImage } from "./dish-image";

export function useDishSheet() {
  const [dish, setDish] = useState<CatalogDish | null>(null);
  const close = () => setDish(null);
  const sheet = (
    <Sheet open={!!dish} onClose={close} label={dish?.name ?? ""} className="bg-warm">
      {dish && (
        <div data-dish className="grid md:grid-cols-2">
          <DishImage src={dish.image} alt={dish.name} sizes="(min-width:768px) 460px, 100vw" className="aspect-[4/3] md:aspect-auto md:min-h-[30rem]" />
          <div className="flex flex-col p-6 md:p-9">
            <h2 className="pr-10 text-4xl text-burgundy md:text-5xl">{dish.name}</h2>
            <p className="mt-4">{dish.description}</p>
            {dish.composition && (
              <p className="mt-4 text-[.9375rem] text-muted">
                <span className="font-medium text-charcoal">Состав: </span>
                {dish.composition}
              </p>
            )}
            {dish.isDemo && (
              <p className="mt-4 text-sm text-muted">
                <Demo /> Пример: цену, вес и состав подтвердит кафе. Об аллергии предупредите в комментарии к заказу.
              </p>
            )}
            <div className="mt-auto flex items-center justify-between gap-4 pt-8">
              <p className="leading-tight">
                <span className="tnum text-2xl font-semibold whitespace-nowrap">{rub(dish.price)}</span>
                <span className="block text-sm text-muted">{dish.portion}</span>
              </p>
              <AddButton dish={dish} className="w-40" />
            </div>
          </div>
          <button type="button" onClick={close} aria-label="Закрыть" className="absolute top-3 right-3 grid size-11 place-items-center rounded-full bg-warm text-burgundy">
            <IconClose />
          </button>
        </div>
      )}
    </Sheet>
  );
  return { open: setDish, sheet };
}
