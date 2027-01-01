import type { ReactNode } from "react";
import { BOOKING_STATUS_LABEL, ORDER_STATUS_LABEL, type BookingStatus, type OrderStatus } from "@/lib/domain";

const TONE: Record<OrderStatus | BookingStatus, string> = {
  new: "bg-wine text-warm",
  accepted: "bg-gold/25 text-charcoal",
  cooking: "bg-gold/25 text-charcoal",
  ready: "bg-gold text-charcoal",
  courier: "bg-gold text-charcoal",
  done: "bg-ok/15 text-ok",
  confirmed: "bg-ok/15 text-ok",
  cancelled: "bg-line/60 text-muted",
  declined: "bg-line/60 text-muted",
};
const badge = "inline-block rounded-sm px-2 py-0.5 text-sm font-medium whitespace-nowrap";
export const OrderBadge = ({ s }: { s: OrderStatus }) => <span className={`${badge} ${TONE[s]}`}>{ORDER_STATUS_LABEL[s]}</span>;
export const BookingBadge = ({ s }: { s: BookingStatus }) => <span className={`${badge} ${TONE[s]}`}>{BOOKING_STATUS_LABEL[s]}</span>;

export const Head = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="mb-7 flex flex-wrap items-center justify-between gap-x-8 gap-y-4">
    <h1 className="text-4xl text-burgundy lg:text-5xl">{title}</h1>
    {children}
  </div>
);
export const Panel = ({ title, children, className = "" }: { title?: string; children: ReactNode; className?: string }) => (
  <section className={`border border-line bg-white p-5 lg:p-7 ${className}`}>
    {title && <h2 className="mb-5 text-2xl text-burgundy">{title}</h2>}
    {children}
  </section>
);
export const Empty = ({ children }: { children: ReactNode }) => <p className="border border-line bg-white px-6 py-12 text-center text-muted">{children}</p>;
export const Filters = ({ items }: { items: { href: string; label: string; on: boolean; n?: number }[] }) => (
  <nav aria-label="Фильтр" className="no-bar -mx-5 flex gap-5 overflow-x-auto px-5">
    {items.map((i) => (
      <a key={i.label} href={i.href} aria-current={i.on ? "true" : undefined} className="tnum inline-flex min-h-11 items-center border-b-2 border-transparent whitespace-nowrap text-muted hover:text-charcoal aria-[current=true]:border-gold aria-[current=true]:text-wine">
        {i.label}{i.n ? ` ${i.n}` : ""}
      </a>
    ))}
  </nav>
);
