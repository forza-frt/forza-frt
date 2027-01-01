"use client";
import { cart, useCart } from "@/lib/cart";
import type { CatalogDish } from "@/lib/domain";
import { Stepper } from "./stepper";

export function AddButton({ dish, className = "" }: { dish: CatalogDish; className?: string }) {
  const { lines } = useCart();
  const quantity = lines.find((l) => l.id === dish.id)?.quantity ?? 0;
  return (
    <div className={className}>
      {quantity ? (
        <Stepper id={dish.id} name={dish.name} quantity={quantity} className="w-full" />
      ) : (
        <button type="button" className="btn btn-line w-full px-5! text-wine" aria-label={`Добавить «${dish.name}» в корзину`} onClick={() => cart.add(dish)}>Добавить</button>
      )}
    </div>
  );
}
