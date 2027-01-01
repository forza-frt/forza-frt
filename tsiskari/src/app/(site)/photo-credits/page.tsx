import type { Metadata } from "next";
import { PageHead } from "@/components/site/page-head";
import credits from "@/lib/photo-credits.json";

export const metadata: Metadata = { title: "Авторы фотографий", robots: { index: false } };

export default function CreditsPage() {
  return (
    <>
      <PageHead title="Авторы фотографий">
        <p>До съёмки в кафе на сайте стоят снимки других авторов. Мы изменили их размер, кадрирование и цвет. Интерьеры, гости и часть напитков: фотографии с Unsplash по лицензии Unsplash.</p>
      </PageHead>
      <ul className="shell grid gap-x-10 py-12 md:grid-cols-2 lg:py-20">
        {credits.map((c) => (
          <li key={c.source} className="border-b border-line py-3 [overflow-wrap:anywhere]">
            <a href={c.source} target="_blank" rel="noopener noreferrer" className="link">{c.title}</a>
            <span className="block text-sm text-muted">{c.author}, {c.licenseUrl ? <a href={c.licenseUrl} target="_blank" rel="noopener noreferrer" className="link">{c.license}</a> : c.license}</span>
          </li>
        ))}
      </ul>
    </>
  );
}
