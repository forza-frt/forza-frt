"use client";
import { useSyncExternalStore } from "react";
import type { CatalogDish } from "./domain";

export type CartLine = { id: number; name: string; price: number; image: string | null; portion: string; quantity: number };
type State = { lines: CartLine[]; open: boolean; ready: boolean };

const KEY = "tsiskari-cart-v1";
const EMPTY: State = { lines: [], open: false, ready: false };
export const MAX_QTY = 50;
let state = EMPTY;
const subs = new Set<() => void>();

const valid = (l: unknown): l is CartLine => {
  const x = l as CartLine;
  return !!x && Number.isInteger(x.id) && typeof x.name === "string" && Number.isFinite(x.price) && Number.isInteger(x.quantity) && x.quantity > 0;
};
function read(): CartLine[] {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(raw) ? raw.filter(valid) : [];
  } catch {
    return [];
  }
}
function set(patch: Partial<State>) {
  state = { ...state, ...patch };
  if (patch.lines) {
    try {
      localStorage.setItem(KEY, JSON.stringify(state.lines));
    } catch {
      /* приватный режим: корзина живёт до закрытия вкладки */
    }
  }
  subs.forEach((f) => f());
}
function subscribe(f: () => void) {
  subs.add(f);
  if (!state.ready) queueMicrotask(() => !state.ready && set({ ready: true, lines: read() }));
  const onStorage = (e: StorageEvent) => {
    if (e.key !== KEY) return;
    state = { ...state, lines: read() };
    f();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    subs.delete(f);
    window.removeEventListener("storage", onStorage);
  };
}

export const useCart = () => useSyncExternalStore(subscribe, () => state, () => EMPTY);
export const cartCount = (lines: CartLine[]) => lines.reduce((s, l) => s + l.quantity, 0);
export const cartSum = (lines: CartLine[]) => lines.reduce((s, l) => s + l.quantity * l.price, 0);

export const cart = {
  add(d: Pick<CatalogDish, "id" | "name" | "price" | "image" | "portion">) {
    const has = state.lines.find((l) => l.id === d.id);
    if (has) return cart.setQty(d.id, has.quantity + 1);
    set({ lines: [...state.lines, { id: d.id, name: d.name, price: d.price, image: d.image, portion: d.portion, quantity: 1 }] });
  },
  setQty(id: number, quantity: number) {
    set({ lines: quantity < 1 ? state.lines.filter((l) => l.id !== id) : state.lines.map((l) => (l.id === id ? { ...l, quantity: Math.min(MAX_QTY, quantity) } : l)) });
  },
  /** Подтягивает актуальные цены и убирает то, что больше не продаётся. */
  sync(fresh: { dishId: number; name: string; price: number }[], missing: number[]) {
    const by = new Map(fresh.map((f) => [f.dishId, f]));
    const next = state.lines.filter((l) => !missing.includes(l.id)).map((l) => ({ ...l, ...(by.has(l.id) ? { name: by.get(l.id)!.name, price: by.get(l.id)!.price } : {}) }));
    if (JSON.stringify(next) !== JSON.stringify(state.lines)) set({ lines: next });
  },
  clear: () => set({ lines: [] }),
  open: () => set({ open: true }),
  close: () => set({ open: false }),
};
