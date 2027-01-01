import type { Metadata } from "next";
import Image from "next/image";
import { BookingForm } from "@/components/booking/booking-form";
import { Parallax } from "@/components/motion";
import { PageHead } from "@/components/site/page-head";
import { prettyPhone } from "@/lib/format";
import { addDays, isDay, mskNow } from "@/lib/time";
import { getSettings } from "@/server/settings";

export const metadata: Metadata = { title: "Забронировать столик", description: "Бронирование столика в грузинском кафе ЦИСКАРИ в Химках: выберите дату, время и число гостей.", alternates: { canonical: "/booking" } };

export default async function BookingPage({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const [s, q] = await Promise.all([getSettings(), searchParams]);
  const today = mskNow(new Date()).day;
  const maxDay = addDays(today, s.bookingDaysAhead);
  const day = q.day && isDay(q.day) && q.day >= today && q.day <= maxDay ? q.day : today;
  const guests = Math.min(s.maxGuests, Math.max(1, Math.trunc(Number(q.guests)) || 2));
  return (
    <>
      <PageHead title="Забронировать столик">
        <p>
          Для компании больше {s.maxGuests} гостей {s.phone ? <>позвоните: <a className="link tnum" href={`tel:${s.phone}`}>{prettyPhone(s.phone)}</a>.</> : "свяжитесь с нами по телефону."}
        </p>
      </PageHead>
      <div className="shell grid gap-14 py-12 lg:grid-cols-12 lg:gap-16 lg:py-20">
        <div className="lg:col-span-7">
          {s.bookingEnabled ? <BookingForm today={today} maxDay={maxDay} maxGuests={s.maxGuests} initial={{ day, guests, time: q.time ?? "" }} /> : <p className="text-lg">Онлайн-бронирование сейчас отключено. Позвоните нам, и мы подберём стол.</p>}
        </div>
        <Parallax className="arch hidden aspect-[3/4] h-fit lg:col-span-5 lg:block" amount={6}>
          <Image src="/photos/booking.jpg" alt="Накрытый стол в зале" fill sizes="38vw" className="object-cover" />
        </Parallax>
      </div>
    </>
  );
}
