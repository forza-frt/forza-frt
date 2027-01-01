"use client";
import { useState } from "react";
import { rub } from "@/lib/format";

type Point = { label: string; short: string; revenue: number; orders: number };

function nice(max: number) {
  const p = 10 ** Math.floor(Math.log10(Math.max(max, 1)));
  return [1, 2, 2.5, 5, 10].map((k) => k * p).find((v) => v >= max)!;
}

/** Один ряд — один цвет, ось от нуля; точные значения по наведению, с клавиатуры и в таблице. */
export function RevenueChart({ data }: { data: Point[] }) {
  const [at, setAt] = useState<number | null>(null);
  const max = Math.max(...data.map((d) => d.revenue));
  if (!max) return <p className="text-muted">За этот период выполненных заказов нет. Выручка появится, когда заказ получит статус «Выполнен».</p>;
  const top = nice(max);
  const dense = data.length > 14;
  return (
    <div>
      <div className="relative ml-16 h-52" onMouseLeave={() => setAt(null)}>
        {[0, 0.5, 1].map((k) => (
          <div key={k} className="absolute inset-x-0 border-t border-line/70" style={{ bottom: `${k * 100}%` }}>
            <span className="tnum absolute right-full mr-3 -translate-y-1/2 text-sm whitespace-nowrap text-muted">{rub(top * k)}</span>
          </div>
        ))}
        <div className="absolute inset-0 flex">
          {data.map((d, i) => (
            <button key={d.label} type="button" aria-label={`${d.label}: ${rub(d.revenue)}, заказов ${d.orders}`} onMouseEnter={() => setAt(i)} onFocus={() => setAt(i)} onBlur={() => setAt(null)} className="relative h-full min-w-0 flex-1 cursor-default px-px">
              <span className={`absolute bottom-0 left-1/2 w-[calc(100%-2px)] max-w-6 -translate-x-1/2 rounded-t-[4px] transition-colors ${at === i ? "bg-burgundy" : "bg-wine"}`} style={{ height: `${(d.revenue / top) * 100}%` }} />
            </button>
          ))}
        </div>
        {at !== null && (
          <div className="pointer-events-none absolute top-0 z-10 bg-burgundy-deep px-3 py-2 text-sm whitespace-nowrap text-cream" style={{ left: `${((at + 0.5) / data.length) * 100}%`, transform: `translateX(${at < data.length / 2 ? "12px" : "calc(-100% - 12px)"})` }}>
            <b className="tnum block text-base">{rub(data[at].revenue)}</b>
            {data[at].label}, заказов {data[at].orders}
          </div>
        )}
      </div>
      <div className="tnum mt-2 ml-16 flex text-center text-sm text-muted" aria-hidden="true">
        {data.map((d, i) => <span key={d.label} className="min-w-0 flex-1">{!dense || i % 5 === 0 ? d.short : ""}</span>)}
      </div>
      <details className="mt-4 text-[.9375rem]">
        <summary className="text-wine">Показать таблицей</summary>
        <table className="tnum mt-3 w-full max-w-md text-left">
          <thead className="text-muted"><tr><th className="py-1 font-normal">День</th><th className="font-normal">Заказы</th><th className="text-right font-normal">Выручка</th></tr></thead>
          <tbody>{data.map((d) => <tr key={d.label} className="border-t border-line"><td className="py-1">{d.label}</td><td>{d.orders}</td><td className="text-right">{rub(d.revenue)}</td></tr>)}</tbody>
        </table>
      </details>
    </div>
  );
}
