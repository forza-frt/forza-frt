"use client";
import Link from "next/link";
import { useState, useTransition } from "react";
import { DishImage } from "@/components/menu/dish-image";
import { deleteCategoryAction, quickDishAction, saveCategoryAction } from "@/server/admin-actions";
import { ActionButton, ActionForm, Check, Label } from "./ui";

type Cat = { id: number; name: string; sort: number; hidden: boolean };
type Dish = { id: number; name: string; price: number; image: string | null; portion: string; hidden: boolean; popular: boolean; isDemo: boolean };

export function CategoryRow({ c, empty }: { c: Cat; empty: boolean }) {
  const [edit, setEdit] = useState(false);
  return (
    <>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 className={`text-3xl ${c.hidden ? "text-muted" : "text-burgundy"}`}>{c.name}{c.hidden && " (скрыта)"}</h2>
        <button type="button" className="link" aria-expanded={edit} onClick={() => setEdit(!edit)}>{edit ? "Свернуть" : "Изменить категорию"}</button>
      </div>
      {edit && (
        <ActionForm action={saveCategoryAction.bind(null, c.id)} className="mt-4 grid items-end gap-4 border-y border-line py-5 sm:grid-cols-[1fr_7rem_auto]" extra={empty && <ActionButton variant="text" confirm="Удалить категорию?" action={() => deleteCategoryAction(c.id)}>Удалить</ActionButton>}>
          <Label text="Название"><input name="name" className="field" defaultValue={c.name} /></Label>
          <Label text="Порядок"><input name="sort" type="number" min={0} className="field" defaultValue={c.sort} /></Label>
          <Check name="visible" label="Показывать на сайте" defaultChecked={!c.hidden} />
        </ActionForm>
      )}
    </>
  );
}
export const NewCategory = () => (
  <ActionForm action={saveCategoryAction.bind(null, null)} submit="Добавить" reset className="grid max-w-xl gap-4">
    <Label text="Название"><input name="name" className="field" placeholder="Например, Завтраки" /></Label>
  </ActionForm>
);

/** Цена, видимость и «популярное» меняются прямо в списке. */
export function DishRow({ d }: { d: Dish }) {
  const [price, setPrice] = useState(String(d.price));
  const [note, setNote] = useState("");
  const [busy, start] = useTransition();
  const save = (patch: Parameters<typeof quickDishAction>[1]) =>
    start(async () => {
      const r = await quickDishAction(d.id, patch);
      setNote(r.error ?? "Сохранено");
    });
  const commit = () => {
    if (price.trim() && Number(price) !== d.price) save({ price: Number(price) });
  };
  return (
    <li className={`grid grid-cols-[3.5rem_1fr] items-center gap-x-4 gap-y-2 border-b border-line py-3 md:grid-cols-[3.5rem_1fr_8rem_auto] ${d.hidden ? "bg-line/20" : ""}`}>
      <DishImage src={d.image} alt="" sizes="56px" className="size-14" />
      <div>
        <Link href={`/admin/menu/${d.id}`} className="font-medium hover:text-wine">{d.name}</Link> {d.isDemo && <span className="demo">DEMO</span>}
        <p className="text-sm text-muted">{d.portion}{d.hidden && " · скрыто"}<span role="status" className="ml-2 text-wine">{note}</span></p>
      </div>
      <label className="relative col-start-2 md:col-start-auto">
        <span className="sr-only">Цена: {d.name}</span>
        <input className="field tnum min-h-11! py-2! pr-9! text-right" inputMode="numeric" value={price} disabled={busy} onChange={(e) => { setPrice(e.target.value.replace(/\D/g, "")); setNote(""); }} onBlur={commit} onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />
        <span className="pointer-events-none absolute top-1/2 right-3.5 -translate-y-1/2 text-muted">₽</span>
      </label>
      <div className="col-start-2 flex flex-wrap gap-x-5 md:col-start-auto">
        <label className="flex min-h-11 items-center gap-2 whitespace-nowrap"><input type="checkbox" className="size-5 accent-wine" checked={!d.hidden} disabled={busy} onChange={(e) => save({ hidden: !e.target.checked })} />В меню</label>
        <label className="flex min-h-11 items-center gap-2 whitespace-nowrap"><input type="checkbox" className="size-5 accent-wine" checked={d.popular} disabled={busy} onChange={(e) => save({ popular: e.target.checked })} />Популярное</label>
      </div>
    </li>
  );
}
