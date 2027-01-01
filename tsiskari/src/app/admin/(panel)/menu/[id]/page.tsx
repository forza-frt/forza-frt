import { asc, eq } from "drizzle-orm";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Head, Panel } from "@/components/admin/parts";
import { PhotoInput } from "@/components/admin/photo-input";
import { ActionButton, ActionForm, Check, Label } from "@/components/admin/ui";
import { deleteDishAction, saveDishAction } from "@/server/admin-actions";
import { requireAdmin } from "@/server/auth";
import { categories, db, dishes } from "@/server/db";

export const metadata: Metadata = { title: "Блюдо" };

export default async function DishPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ c?: string }> }) {
  await requireAdmin();
  const [{ id }, { c }] = await Promise.all([params, searchParams]);
  const isNew = id === "new";
  const num = Number(id);
  const [d] = isNew || !Number.isSafeInteger(num) || num < 1 || num >= 2 ** 31 ? [] : await db.select().from(dishes).where(eq(dishes.id, num));
  if (!isNew && !d) notFound();
  const cats = await db.select().from(categories).orderBy(asc(categories.sort));
  return (
    <>
      <p className="mb-3"><Link href="/admin/menu" className="link">Всё меню</Link></p>
      <Head title={d?.name ?? "Новое блюдо"} />
      {!cats.length ? <p>Сначала добавьте категорию на странице меню.</p> : (
        <Panel>
          <ActionForm photo="photo" action={saveDishAction.bind(null, d?.id ?? null)} className="grid gap-5 lg:grid-cols-2" submit={isNew ? "Добавить блюдо" : "Сохранить"} extra={d && <ActionButton variant="text" confirm="Удалить блюдо навсегда?" action={deleteDishAction.bind(null, d.id)}>Удалить</ActionButton>}>
            <div className="grid content-start gap-5">
              <Label text="Название"><input name="name" className="field" defaultValue={d?.name} maxLength={120} /></Label>
              <div className="grid gap-5 sm:grid-cols-2">
                <Label text="Категория"><select name="categoryId" className="field" defaultValue={d?.categoryId ?? c}>{cats.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Label>
                <Label text="Вес или объём"><input name="portion" className="field" defaultValue={d?.portion} placeholder="250 г" /></Label>
                <Label text="Цена, ₽"><input name="price" type="number" min={0} className="field" defaultValue={d?.price} /></Label>
                <Label text="Порядок в категории"><input name="sort" type="number" min={0} className="field" defaultValue={d?.sort ?? 99} /></Label>
              </div>
              <Label text="Описание"><textarea name="description" rows={3} maxLength={600} className="field" defaultValue={d?.description} /></Label>
              <Label text="Состав" hint="Укажите аллергены: орехи, молоко, яйцо, глютен"><textarea name="composition" rows={2} maxLength={600} className="field" defaultValue={d?.composition} /></Label>
            </div>
            <div className="grid content-start gap-5">
              <PhotoInput current={d?.image ?? null} />
              <div>
                <Check name="visible" label="Показывать в меню" defaultChecked={!d?.hidden} />
                <Check name="popular" label="Популярное: показывать на главной" defaultChecked={d?.popular} />
                <Check name="isDemo" label="Демо: данные ещё не подтверждены" defaultChecked={d?.isDemo} />
              </div>
            </div>
          </ActionForm>
        </Panel>
      )}
    </>
  );
}
