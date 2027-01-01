"use client";
import { useEffect, useState } from "react";
import { DishImage } from "@/components/menu/dish-image";
import { Check } from "./ui";

export function PhotoInput({ current }: { current: string | null }) {
  const [preview, setPreview] = useState<string | null>(null);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);
  return (
    <div>
      {/* eslint-disable-next-line @next/next/no-img-element -- локальный предпросмотр до загрузки */}
      {preview ? <img src={preview} alt="Новое фото" className="aspect-[5/4] w-full object-cover" /> : <DishImage src={current} alt="Фото блюда" sizes="480px" className="aspect-[5/4]" />}
      <label className="mt-3 block">
        <span className="mb-1 block text-[.9375rem] font-medium">Фото</span>
        <input type="file" name="photo" accept="image/jpeg,image/png,image/webp,image/avif" className="field file:mr-4 file:border-0 file:bg-cream file:px-3 file:py-1" onChange={(e) => setPreview(e.target.files?.[0] ? URL.createObjectURL(e.target.files[0]) : null)} />
        <span className="mt-1 block text-sm text-muted">JPG, PNG или WebP до 10 МБ. Лучше горизонтальное, блюдо в центре.</span>
      </label>
      {current && !preview && <Check name="removePhoto" label="Убрать фото" />}
    </div>
  );
}
