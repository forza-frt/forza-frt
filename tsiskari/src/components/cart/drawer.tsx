"use client";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect } from "react";
import { IconClose } from "@/components/icons";
import { DishImage } from "@/components/menu/dish-image";
import { Sheet } from "@/components/sheet";
import { post } from "@/lib/api";
import { cart, cartSum, useCart } from "@/lib/cart";
import type { Quote } from "@/lib/domain";
import { rub } from "@/lib/format";
import { Stepper } from "./stepper";

type Terms = { minOrder: number; deliveryEnabled: boolean; freeDeliveryFrom: number | null };

export function CartDrawer({ terms }: { terms: Terms }) {
  const { lines, open } = useCart();
  const path = usePathname();
  useEffect(() => cart.close(), [path]);

  // При открытии сверяем цены и наличие с сервером.
  useEffect(() => {
    if (!open || !lines.length) return;
    const c = new AbortController();
    post<Quote>("/api/quote", { type: "pickup", cart: lines.map((l) => ({ dishId: l.id, quantity: l.quantity })) }, c.signal)
      .then((q) => cart.sync(q.lines, q.missing))
      .catch(() => {});
    return () => c.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- только в момент открытия
  }, [open]);

  const sum = cartSum(lines);
  const short = terms.deliveryEnabled ? Math.max(0, terms.minOrder - sum) : 0;
  return (
    <Sheet open={open} onClose={cart.close} label="Корзина" kind="right" className="flex flex-col bg-warm">
      <div className="flex items-center justify-between border-b border-line px-6 py-4">
        <h2 className="text-4xl text-burgundy">Корзина</h2>
        <button type="button" onClick={cart.close} aria-label="Закрыть корзину" className="-mr-2 grid size-11 place-items-center">
          <IconClose />
        </button>
      </div>
      {lines.length === 0 ? (
        <div className="m-auto max-w-xs px-6 text-center">
          <p className="font-display text-3xl text-burgundy">Стол пока пуст</p>
          <p className="mt-3 text-muted">Начните с хинкали или горячего хачапури.</p>
          <Link href="/menu" onClick={cart.close} className="btn btn-wine mt-7">Открыть меню</Link>
        </div>
      ) : (
        <>
          <ul className="flex-1 overflow-y-auto overscroll-contain px-6">
            <AnimatePresence initial={false}>
              {lines.map((l) => (
                <motion.li key={l.id} layout exit={{ opacity: 0, x: 60 }} transition={{ duration: 0.3 }} className="flex gap-4 border-b border-line py-5">
                  <DishImage src={l.image} alt="" sizes="88px" className="size-22 shrink-0" />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <p className="leading-snug font-medium">{l.name}</p>
                      <button type="button" onClick={() => cart.setQty(l.id, 0)} aria-label={`Удалить «${l.name}»`} className="-mt-2.5 -mr-3 grid size-11 shrink-0 place-items-center text-muted hover:text-bad">
                        <IconClose className="size-4.5" />
                      </button>
                    </div>
                    <div className="mt-1 flex items-center justify-between gap-3">
                      <Stepper id={l.id} name={l.name} quantity={l.quantity} />
                      <span className="tnum font-medium">{rub(l.price * l.quantity)}</span>
                    </div>
                  </div>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
          <div className="border-t border-line bg-cream px-6 pt-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))]">
            <div className="flex items-baseline justify-between text-xl font-medium">
              <span>Блюда</span>
              <span className="tnum">{rub(sum)}</span>
            </div>
            <p className="mt-1 text-sm text-muted">
              {short > 0 ? `До доставки не хватает ${rub(short)}. Самовывоз доступен с любой суммы.` : "Стоимость доставки посчитаем при оформлении."}
            </p>
            <Link href="/checkout" onClick={cart.close} className="btn btn-wine mt-4 w-full">Оформить заказ</Link>
          </div>
        </>
      )}
    </Sheet>
  );
}
