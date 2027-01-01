import { headers } from "next/headers";
import Image from "next/image";
import Link from "next/link";
import { QuickBooking } from "@/components/booking/quick-booking";
import { Borjgali, Rule } from "@/components/brand";
import { Popular } from "@/components/menu/popular";
import { Parallax, Reveal, Title } from "@/components/motion";
import { Hero } from "@/components/site/hero";
import { addDays, mskNow, toTime, windowOf } from "@/lib/time";
import { restaurantJsonLd } from "@/server/jsonld";
import { getCatalog, getGallery } from "@/server/catalog";
import { getSettings } from "@/server/settings";

const WHY = [
  ["Настоящая грузинская кухня", "Хинкали, хачапури, мангал, соусы с грецким орехом, кинзой и хмели-сунели."],
  ["Свежеприготовленные блюда", "Готовим под заказ: хачапури приезжает к столу прямо из печи."],
  ["Доставка и самовывоз", "Закажите домой по Химкам или заберите сами ко времени, которое выберете."],
  ["Уютная атмосфера", "Место для семейного ужина, свидания и большого стола с друзьями."],
];

export default async function Home() {
  const [s, catalog, photos, h] = await Promise.all([getSettings(), getCatalog(), getGallery(), headers()]);
  const today = mskNow(new Date()).day;
  const popular = catalog.dishes.filter((d) => d.popular);
  const windows = s.hours.map(windowOf).filter((w) => w !== null);
  const open = Math.min(...windows.map((w) => w.open));
  const last = Math.min(Math.max(...windows.map((w) => w.close)) - s.lastBookingBeforeClose, 1439);
  const times: string[] = [];
  for (let m = open; m <= last; m += s.bookingStep) times.push(toTime(m));
  const shots = [...photos].sort((a, b) => Number(b.category !== "dishes") - Number(a.category !== "dishes")).slice(0, 5);

  return (
    <>
      <script type="application/ld+json" nonce={h.get("x-nonce") ?? undefined} dangerouslySetInnerHTML={{ __html: restaurantJsonLd(s) }} />
      <Hero delivery={s.deliveryEnabled || s.pickupEnabled} />

      <section className="shell grid gap-10 py-20 lg:grid-cols-12 lg:py-32">
        <Reveal className="lg:col-span-3">
          <p className="font-geo text-5xl text-gold-ink" lang="ka">ცისკარი</p>
        </Reveal>
        <div className="lg:col-span-9">
          <Title text="Цискари по-грузински — рассвет, дословно «врата неба»." className="t-2 max-w-[20ch] text-burgundy" />
          <Reveal delay={0.15}>
            <p className="mt-8 max-w-xl text-lg">В Грузии гостя ждут в любой час и сажают за стол раньше, чем спросят, надолго ли он. Мы держимся этого правила: горячий хлеб, щедрые порции и место для тех, кого вы приведёте с собой.</p>
          </Reveal>
        </div>
      </section>

      <div className="shell"><Rule className="text-gold" /></div>
      <Popular dishes={popular} />

      <section className="relative text-cream">
        <Parallax className="h-[88svh] min-h-[34rem]">
          <Image src="/photos/atmosphere.jpg" alt="Зал ресторана с тёплым светом" fill sizes="100vw" className="object-cover" />
          <div className="absolute inset-0 bg-linear-to-t from-burgundy-deep via-burgundy-deep/25 to-transparent" />
        </Parallax>
        <div className="shell absolute inset-x-0 bottom-0 pb-14 lg:pb-20">
          <Title text="Грузинское гостеприимство начинается здесь" className="t-1 max-w-[14ch]" />
        </div>
      </section>

      <section className="bg-burgundy-deep text-cream">
        <div className="shell grid gap-12 py-20 lg:grid-cols-12 lg:gap-16 lg:py-32">
          <Parallax className="arch aspect-[3/4] lg:col-span-5" amount={6}>
            <Image src="/photos/why.jpg" alt="Грузинские закуски на столе" fill sizes="(min-width:1024px) 40vw, 92vw" className="object-cover" />
          </Parallax>
          <ul className="self-center lg:col-span-7">
            {WHY.map(([title, text], i) => (
              <Reveal as="li" key={title} delay={i * 0.06} className="grid gap-x-8 gap-y-2 border-b border-cream/20 py-7 first:pt-0 md:grid-cols-2 lg:py-9">
                <h3 className="t-3">{title}</h3>
                <p className="text-cream/85">{text}</p>
              </Reveal>
            ))}
          </ul>
        </div>
      </section>

      {s.bookingEnabled && (
        <section className="relative overflow-hidden bg-burgundy text-cream">
          <Borjgali className="spin-slow absolute top-1/2 -left-64 size-[46rem] -translate-y-1/2 text-gold opacity-20" />
          <div className="shell relative grid items-end gap-10 py-20 lg:grid-cols-2 lg:gap-20 lg:py-28">
            <div>
              <Title text="Накроем стол к вашему приходу" className="t-2 max-w-[12ch]" />
              <Reveal><p className="mt-5 max-w-md text-cream/85">Выберите день, время и число гостей. Администратор проверит зал и подтвердит бронь.</p></Reveal>
            </div>
            <Reveal delay={0.1}><QuickBooking today={today} maxDay={addDays(today, s.bookingDaysAhead)} maxGuests={s.maxGuests} times={times} /></Reveal>
          </div>
        </section>
      )}

      {shots.length > 2 && (
        <section className="shell py-20 lg:py-32">
          <div className="flex flex-wrap items-end justify-between gap-6">
            <Title text="За нашим столом" className="t-2 text-burgundy" />
            <Link href="/gallery" className="link text-lg text-wine">Вся галерея</Link>
          </div>
          <div className="mt-10 grid grid-cols-2 gap-3 lg:mt-14 lg:grid-cols-12 lg:gap-6">
            {shots.map((p, i) => (
              <Reveal key={p.id} delay={(i % 3) * 0.08} className={["col-span-2 lg:col-span-7", "lg:col-span-5", "lg:col-span-4", "lg:col-span-4", "lg:col-span-4"][i]}>
                <Link href="/gallery" aria-label={`Галерея: ${p.title}`} className={`group relative block overflow-hidden bg-cream ${i < 2 ? "aspect-[4/3] lg:aspect-auto lg:h-[34rem]" : "aspect-square lg:aspect-[4/3]"} ${i === 1 ? "max-lg:aspect-square" : ""}`}>
                  <Image src={p.image} alt={p.title} fill sizes={i === 0 ? "(min-width:1024px) 56vw, 92vw" : "(min-width:1024px) 38vw, 46vw"} className="object-cover transition-transform duration-[1400ms] ease-soft group-hover:scale-105" />
                </Link>
              </Reveal>
            ))}
          </div>
          {photos.some((p) => p.isStock) && <p className="mt-5 text-sm text-muted">Фотографии временные: снимки кафе появятся после съёмки.</p>}
        </section>
      )}
    </>
  );
}
