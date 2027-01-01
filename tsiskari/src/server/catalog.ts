import "server-only";
import { and, asc, eq } from "drizzle-orm";
import { cache } from "react";
import type { CatalogCategory, CatalogDish } from "@/lib/domain";
import { categories, db, dishes, gallery } from "./db";

const publicDish = {
  id: dishes.id,
  categoryId: dishes.categoryId,
  name: dishes.name,
  description: dishes.description,
  composition: dishes.composition,
  portion: dishes.portion,
  price: dishes.price,
  image: dishes.image,
  popular: dishes.popular,
  isDemo: dishes.isDemo,
};

/** Только то, что видно гостям: скрытые блюда и категории сюда не попадают. */
export const getCatalog = cache(async (): Promise<{ categories: CatalogCategory[]; dishes: CatalogDish[] }> => {
  const [cats, items] = await Promise.all([
    db.select({ id: categories.id, slug: categories.slug, name: categories.name }).from(categories).where(eq(categories.hidden, false)).orderBy(asc(categories.sort), asc(categories.id)),
    db
      .select(publicDish)
      .from(dishes)
      .innerJoin(categories, eq(categories.id, dishes.categoryId))
      .where(and(eq(dishes.hidden, false), eq(categories.hidden, false)))
      .orderBy(asc(categories.sort), asc(dishes.sort), asc(dishes.id)),
  ]);
  const used = new Set(items.map((d) => d.categoryId));
  return { categories: cats.filter((c) => used.has(c.id)), dishes: items };
});

export const getGallery = cache(() => db.select().from(gallery).orderBy(asc(gallery.sort), asc(gallery.id)));
