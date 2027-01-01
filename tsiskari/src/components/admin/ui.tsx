"use client";
import { useRouter } from "next/navigation";
import { startTransition, useActionState, useEffect, useRef, useState, useTransition, type ReactNode } from "react";
import type { ActionState } from "@/server/admin-actions";
import { eachPhoto, withPhoto } from "./upload";

const Message = ({ s }: { s: ActionState }) => (
  <span role="status" key={s.at} className={`text-[.9375rem] ${s.error ? "text-bad" : "text-ok"}`}>{s.error ?? s.ok}</span>
);

/** Форма с серверным действием: показывает ход сохранения и результат, не сбрасывает введённое при ошибке. photo и photos — поля с файлами. */
export function ActionForm({ action, children, submit = "Сохранить", reset, className = "grid gap-5", extra, photo, photos }: { photo?: string; photos?: string; action: (s: ActionState, f: FormData) => Promise<ActionState>; children: ReactNode; submit?: string; reset?: boolean; className?: string; extra?: ReactNode }) {
  const [state, run, busy] = useActionState(photo ? withPhoto(photo, action) : photos ? eachPhoto(photos, action) : action, {});
  const ref = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (reset && state.ok) ref.current?.reset();
  }, [state, reset]);
  return (
    <form
      ref={ref}
      className={className}
      onSubmit={(e) => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        startTransition(() => run(data));
      }}
    >
      {children}
      <div className="col-span-full flex flex-wrap items-center gap-x-5 gap-y-3">
        <button className="btn btn-wine min-h-11! px-5! py-2!" disabled={busy}>{busy ? "Сохраняем…" : submit}</button>
        {extra}
        <Message s={state} />
      </div>
    </form>
  );
}

/** Кнопка действия; confirm — второй шаг для необратимых операций. */
export function ActionButton({ action, children, confirm, variant = "line", className = "" }: { action: () => Promise<ActionState>; children: ReactNode; confirm?: string; variant?: "wine" | "line" | "text"; className?: string }) {
  const [busy, start] = useTransition();
  const [ask, setAsk] = useState(false);
  const [state, setState] = useState<ActionState>({});
  const go = () =>
    start(async () => {
      const r = await action();
      setAsk(false);
      setState(r ?? {});
    });
  const look = { wine: "btn btn-wine min-h-11! px-5! py-2!", line: "btn btn-line min-h-11! px-5! py-2! text-wine", text: "link min-h-11 text-bad" }[variant];
  return (
    <span className={`inline-flex flex-wrap items-center gap-3 ${className}`}>
      {ask ? (
        <>
          <span className="text-[.9375rem]">{confirm}</span>
          <button type="button" className="btn btn-wine min-h-11! px-4! py-2!" disabled={busy} onClick={go}>{busy ? "…" : "Да"}</button>
          <button type="button" className="btn btn-line min-h-11! px-4! py-2! text-wine" onClick={() => setAsk(false)}>Нет</button>
        </>
      ) : (
        <button type="button" className={look} disabled={busy} onClick={() => (confirm ? setAsk(true) : go())}>{children}</button>
      )}
      <Message s={state} />
    </span>
  );
}

/** Обновляет страницу раз в 20 секунд, чтобы новые заказы появлялись сами. */
export function AutoRefresh() {
  const router = useRouter();
  useEffect(() => {
    const t = setInterval(() => !document.hidden && router.refresh(), 20_000);
    return () => clearInterval(t);
  }, [router]);
  return null;
}

/** Звук и заголовок вкладки, когда приходит новое. */
export function NewAlert({ orders, bookings }: { orders: number; bookings: number }) {
  const n = orders + bookings;
  const prev = useRef(n);
  useEffect(() => {
    const base = document.title.replace(/^\(\d+\) /, "");
    document.title = n ? `(${n}) ${base}` : base;
    if (n > prev.current) {
      try {
        const ctx = new AudioContext();
        [660, 880].forEach((hz, i) => {
          const o = ctx.createOscillator();
          const g = ctx.createGain();
          o.frequency.value = hz;
          g.gain.setValueAtTime(0.15, ctx.currentTime + i * 0.18);
          g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.18 + 0.35);
          o.connect(g).connect(ctx.destination);
          o.start(ctx.currentTime + i * 0.18);
          o.stop(ctx.currentTime + i * 0.18 + 0.4);
        });
      } catch {
        /* браузер не разрешил звук */
      }
    }
    prev.current = n;
  });
  return null;
}

export const Label = ({ text, hint, children, className = "" }: { text: string; hint?: string; children: ReactNode; className?: string }) => (
  <label className={`block ${className}`}>
    <span className="mb-1 block text-[.9375rem] font-medium">{text}</span>
    {children}
    {hint && <span className="mt-1 block text-sm text-muted">{hint}</span>}
  </label>
);
export const Check = ({ name, label, defaultChecked }: { name: string; label: string; defaultChecked?: boolean }) => (
  <label className="flex min-h-11 cursor-pointer items-center gap-3">
    <input type="checkbox" name={name} defaultChecked={defaultChecked} className="size-5 accent-wine" />
    {label}
  </label>
);
