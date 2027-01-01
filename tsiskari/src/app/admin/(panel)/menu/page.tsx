import { asc } from "drizzle-orm";
import type { Metadata } from "next";
import Link from "next/link";
import { CategoryRow, DishRow, NewCategory } from "@/components/admin/menu-parts";
import { Head, Panel } from "@/components/admin/parts";
import { ActionButton } from "@/components/admin/ui";
import { deleteDemoAction } from "@/server/admin-actions";
import { requireAdmin } from "@/server/auth";
import { categories, db, dishes } from "@/server/db";

export const metadata: Metadata = { title: "Меню" };

export default async function MenuAdmin() {
  await requireAdmin();
  const [cats, items] = await Promise.all([db.select().from(categories).orderBy(asc(categories.sort), asc(categories.id)), db.select().from(dishes).orderBy(asc(dishes.sort), asc(dishes.id))]);
  const demo = items.filter((d) => d.isDemo).length;
  return (
    <>
      <Head title="Меню"><Link href="/admin/menu/new" className="btn btn-wine min-h-11! px-5! py-2!">Добавить блюдо</Link></Head>
      {demo > 0 && (
        <div className="mb-5 flex flex-wrap items-center justify-between gap-4 border-l-2 border-gold bg-cream px-5 py-4">
          <p className="max-w-2xl">Демо-блюд: {demo}. Их цены и составы условные. Отредактируйте каждое и снимите отметку «Демо» или удалите все и заведите свои.</p>
          <ActionButton confirm="Удалить все демо-блюда?" action={deleteDemoAction}>Удалить демо</ActionButton>
        </div>
      )}
      <div className="grid gap-3">
        {cats.map((c) => {
          const list = items.filter((d) => d.categoryId === c.id);
          return (
            <Panel key={c.id}>
              <CategoryRow c={c} empty={!list.length} />
              <ul className="mt-3">{list.map((d) => <DishRow key={d.id} d={d} />)}</ul>
              <Link href={`/admin/menu/new?c=${c.id}`} className="link mt-3 inline-block text-wine">Добавить в «{c.name}»</Link>
            </Panel>
          );
        })}
        <Panel title="Новая категория"><NewCategory /></Panel>
      </div>
    </>
  );
}
