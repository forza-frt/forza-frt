"use client";
import { IconMinus, IconPlus } from "@/components/icons";
import { cart, MAX_QTY } from "@/lib/cart";

export function Stepper({ id, name, quantity, className = "" }: { id: number; name: string; quantity: number; className?: string }) {
  const btn = "grid size-11 place-items-center text-wine transition-colors hover:bg-cream";
  return (
    <div className={`inline-flex items-center border border-wine/40 bg-white ${className}`} role="group" aria-label={`Количество: ${name}`}>
      <button type="button" className={btn} onClick={() => cart.setQty(id, quantity - 1)} aria-label={quantity === 1 ? `Убрать «${name}»` : "Меньше"}>
        <IconMinus className="size-4.5" />
      </button>
      <output className="tnum min-w-8 flex-1 text-center font-medium">{quantity}</output>
      <button type="button" className={btn} onClick={() => cart.setQty(id, quantity + 1)} disabled={quantity >= MAX_QTY} aria-label="Больше">
        <IconPlus className="size-4.5" />
      </button>
    </div>
  );
}
