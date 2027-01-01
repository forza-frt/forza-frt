import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { z } from "zod";
import { Mark } from "@/components/brand";
import { LiveStatus } from "@/components/site/live-status";
import type { BookingStatus } from "@/lib/domain";
import { guestsLabel, prettyPhone } from "@/lib/format";
import { dayLabel, toTime } from "@/lib/time";
import { getPublicBooking } from "@/server/bookings";
import { getSettings } from "@/server/settings";

export const metadata: Metadata = { title: "Ваша бронь", robots: { index: false } };

const TEXT: Record<BookingStatus, [string, string]> = {
  new: ["Заявка отправлена", "Администратор проверит зал и подтвердит бронь. Статус обновится на этой странице, сохраните ссылку."],
  confirmed: ["Ждём вас", "Бронь подтверждена. Если планы изменятся, отмените её здесь, чтобы стол достался другим гостям."],
  declined: ["Не получится принять", "На это время мы не сможем вас посадить. Попробуйте другое время или позвоните нам."],
  cancelled: ["Бронь отменена", "Будем рады видеть вас в другой день."],
};

export default async function BookingStatusPage({ params }: { params: Promise<{ id: string }> }) {
  const id = z.uuid().safeParse((await params).id);
  const b = id.success ? await getPublicBooking(id.data) : null;
  if (!b) notFound();
  const s = await getSettings();
  const [title, text] = TEXT[b.status];
  return (
    <div className="shell pt-32 pb-20 lg:pt-44 lg:pb-32">
      <Mark className="h-20 w-auto text-gold" />
      <h1 className="t-1 mt-8 text-burgundy">{title}</h1>
      <p className="mt-5 max-w-xl text-lg" role="status">{text}</p>
      <dl className="mt-10 grid max-w-xl grid-cols-[auto_1fr] gap-x-10 gap-y-3 border-y border-line py-6">
        <dt className="text-muted">Бронь</dt><dd className="tnum">№{b.id}</dd>
        <dt className="text-muted">Когда</dt><dd className="tnum font-medium">{dayLabel(b.day)}, {toTime(b.startMin)}</dd>
        <dt className="text-muted">Гостей</dt><dd>{guestsLabel(b.guests)}</dd>
        <dt className="text-muted">Имя</dt><dd>{b.name}</dd>
        {s.phone && <><dt className="text-muted">Телефон кафе</dt><dd><a className="link tnum" href={`tel:${s.phone}`}>{prettyPhone(s.phone)}</a></dd></>}
      </dl>
      <LiveStatus url={`/api/bookings/${b.publicId}`} status={b.status} final={b.status === "declined" || b.status === "cancelled"} canCancel={b.status === "new" || b.status === "confirmed"} what="бронь" />
    </div>
  );
}
