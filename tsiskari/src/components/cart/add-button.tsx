"use client";
import { AnimatePresence, motion } from "motion/react";
import { useRef } from "react";
import { cart, useCart } from "@/lib/cart";
import type { CatalogDish } from "@/lib/domain";
import { Stepper } from "./stepper";

/** Фото блюда летит по дуге в корзину. */
function fly(from: HTMLElement | null) {
  if (!from || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const target = [...document.querySelectorAll<HTMLElement>("[data-cart-target]")].find((e) => {
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.bottom > 0 && r.top < innerHeight;
  });
  const img = from.closest("[data-dish]")?.querySelector("img");
  if (!target || !img) return;
  const a = img.getBoundingClientRect();
  const b = target.getBoundingClientRect();
  const ghost = img.cloneNode() as HTMLImageElement;
  ghost.removeAttribute("id");
  ghost.style.cssText = `position:fixed;left:${a.left}px;top:${a.top}px;width:${a.width}px;height:${a.height}px;object-fit:cover;z-index:60;pointer-events:none;border-radius:2px`;
  (from.closest("dialog") ?? document.body).append(ghost);
  const dx = b.left + b.width / 2 - a.left - a.width / 2;
  const dy = b.top + b.height / 2 - a.top - a.height / 2;
  const s = 28 / Math.max(a.width, a.height);
  ghost
    .animate(
      [
        { transform: "none", opacity: 1 },
        { transform: `translate(${dx * 0.35}px, ${dy * 0.5 - 60}px) scale(.42)`, opacity: 0.95, borderRadius: "50%", offset: 0.55 },
        { transform: `translate(${dx}px, ${dy}px) scale(${s})`, opacity: 0.3, borderRadius: "50%" },
      ],
      { duration: 750, easing: "cubic-bezier(.5,0,.3,1)" },
    )
    .finished.finally(() => ghost.remove());
}

export function AddButton({ dish, className = "" }: { dish: CatalogDish; className?: string }) {
  const { lines } = useCart();
  const ref = useRef<HTMLDivElement>(null);
  const quantity = lines.find((l) => l.id === dish.id)?.quantity ?? 0;
  return (
    <div ref={ref} className={className}>
      <AnimatePresence mode="wait" initial={false}>
        {quantity ? (
          <motion.div key="q" initial={{ opacity: 0, scale: 0.92 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
            <Stepper id={dish.id} name={dish.name} quantity={quantity} className="w-full" />
          </motion.div>
        ) : (
          <motion.button
            key="a"
            type="button"
            className="btn btn-line w-full px-5! text-wine"
            exit={{ opacity: 0 }}
            transition={{ duration: 0.12 }}
            aria-label={`Добавить «${dish.name}» в корзину`}
            onClick={() => {
              fly(ref.current);
              cart.add(dish);
            }}
          >
            Добавить
          </motion.button>
        )}
      </AnimatePresence>
    </div>
  );
}
