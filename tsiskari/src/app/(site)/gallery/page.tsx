import type { Metadata } from "next";
import { Gallery } from "@/components/site/gallery";
import { PageHead } from "@/components/site/page-head";
import { getGallery } from "@/server/catalog";

export const metadata: Metadata = { title: "Галерея", description: "Интерьер, блюда и атмосфера грузинского кафе ЦИСКАРИ в Химках.", alternates: { canonical: "/gallery" } };

export default async function GalleryPage() {
  const photos = await getGallery();
  return (
    <>
      <PageHead title="Галерея">{photos.some((p) => p.isStock) && <p>Сейчас здесь временные фотографии грузинской кухни и интерьеров. Снимки самого кафе появятся после съёмки.</p>}</PageHead>
      <div className="shell py-10 lg:py-16">{photos.length ? <Gallery photos={photos} /> : <p className="py-16 text-lg">Фотографии скоро появятся.</p>}</div>
    </>
  );
}
