import type { Metadata } from "next";
import { MenuBrowser } from "@/components/menu/menu-browser";
import { PageHead } from "@/components/site/page-head";
import { getCatalog } from "@/server/catalog";

export const metadata: Metadata = { title: "Меню", description: "Меню грузинского кафе ЦИСКАРИ в Химках: хинкали, хачапури, супы, блюда на мангале, десерты. Доставка и самовывоз.", alternates: { canonical: "/menu" } };

export default async function MenuPage({ searchParams }: { searchParams: Promise<{ c?: string }> }) {
  const [{ categories, dishes }, { c }] = await Promise.all([getCatalog(), searchParams]);
  return (
    <>
      <PageHead title="Меню">
        {dishes.some((d) => d.isDemo) && <p><span className="demo">DEMO</span> Это пример меню. Настоящие блюда, вес и цены кафе внесёт перед открытием сайта.</p>}
      </PageHead>
      <MenuBrowser categories={categories} dishes={dishes} initial={categories.some((x) => x.slug === c) ? c! : null} />
    </>
  );
}
