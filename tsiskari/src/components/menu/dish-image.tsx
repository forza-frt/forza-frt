import Image from "next/image";
import { Mark } from "@/components/brand";

/** Если фото ещё не загружено, показываем аккуратную арку, а не битую картинку. */
export function DishImage({ src, alt, sizes, className = "", imgClassName = "", priority }: { src: string | null; alt: string; sizes: string; className?: string; imgClassName?: string; priority?: boolean }) {
  return (
    <div className={`relative overflow-hidden bg-cream ${className}`}>
      {src ? <Image src={src} alt={alt} fill sizes={sizes} preload={priority} className={`object-cover ${imgClassName}`} /> : <Mark className="absolute inset-0 m-auto h-1/3 w-auto text-gold" />}
    </div>
  );
}
