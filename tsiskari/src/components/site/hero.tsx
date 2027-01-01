import Image from "next/image";
import Link from "next/link";

export function Hero({ delivery }: { delivery: boolean }) {
  return (
    <section className="relative flex h-[calc(100svh-4rem)] min-h-[32rem] flex-col justify-end bg-burgundy text-cream lg:h-[80svh]">
      <Image src="/photos/hero.jpg" alt="Стол с грузинскими блюдами" fill preload sizes="100vw" className="object-cover max-sm:object-[21%_50%]" />
      <div className="absolute inset-0 bg-linear-to-t from-burgundy-deep/95 via-burgundy-deep/55 to-burgundy-deep/40" />
      <div className="shell relative pb-10 lg:pb-16">
        <h1 className="t-hero">ЦИСКАРИ</h1>
        <p className="font-display mt-3 text-2xl lg:text-3xl">Вкус Грузии. <span className="max-sm:block">Тепло гостеприимства.</span></p>
        <p className="mt-2 max-w-lg text-cream/90">Место, где традиции грузинской кухни встречаются с настоящим гостеприимством.</p>
        <div className="mt-7 flex flex-wrap items-center gap-3">
          <Link href="/menu" className="btn btn-cream max-sm:w-full">Посмотреть меню</Link>
          <Link href="/booking" className="btn btn-ghost max-sm:w-full">Забронировать столик</Link>
          {delivery && <Link href="/delivery" className="link py-2 max-sm:mx-auto sm:mx-3">Заказать доставку</Link>}
        </div>
      </div>
    </section>
  );
}
