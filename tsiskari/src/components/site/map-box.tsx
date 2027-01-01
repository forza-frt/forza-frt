"use client";
import { useState } from "react";
import { Mark } from "@/components/brand";

/** Карта грузится по нажатию: не тормозит страницу и не передаёт данные Яндексу без спроса. */
export function MapBox({ address, lat, lon }: { address: string; lat: number | null; lon: number | null }) {
  const [on, setOn] = useState(false);
  const point = lat !== null && lon !== null;
  const q = encodeURIComponent(address ? `Химки, ${address}` : "Химки, Московская область");
  const src = point ? `https://yandex.ru/map-widget/v1/?ll=${lon},${lat}&z=16&pt=${lon},${lat},pm2rdm` : `https://yandex.ru/map-widget/v1/?text=${q}&z=${address ? 16 : 12}`;
  const href = point ? `https://yandex.ru/maps/?pt=${lon},${lat}&z=16&l=map` : `https://yandex.ru/maps/?text=${q}`;
  return (
    <div className="relative min-h-[26rem] overflow-hidden bg-burgundy text-cream">
      {on ? (
        <iframe src={src} title="Карта проезда" className="absolute inset-0 size-full border-0" loading="lazy" />
      ) : (
        <div className="absolute inset-0 grid place-content-center justify-items-center gap-6 p-8 text-center">
          <Mark className="h-24 w-auto text-gold" />
          <p className="max-w-xs">{address ? "Покажем дорогу до кафе на Яндекс Картах." : "Точка кафе появится, когда владелец подтвердит адрес. Пока можно посмотреть карту Химок."}</p>
          <button type="button" className="btn btn-cream" onClick={() => setOn(true)}>Показать карту</button>
          <a className="link" href={href} target="_blank" rel="noopener noreferrer">Открыть в Яндекс Картах</a>
        </div>
      )}
    </div>
  );
}
