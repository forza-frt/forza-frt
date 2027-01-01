"use client";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Consent, Field, focusFirstError, Honeypot, PhoneInput } from "@/components/form";
import { ApiError, post, uuid } from "@/lib/api";
import { guestsLabel } from "@/lib/format";

type Slot = { time: string; free: boolean };
type Props = { today: string; maxDay: string; maxGuests: number; initial: { day: string; time: string; guests: number } };

export function BookingForm({ today, maxDay, maxGuests, initial }: Props) {
  const router = useRouter();
  const form = useRef<HTMLFormElement>(null);
  const requestId = useRef("");
  const [f, setF] = useState({ name: "", phone: "", comment: "", wishes: "", website: "", consent: false, ...initial });
  const [slots, setSlots] = useState<Slot[] | null>(null);
  const [slotError, setSlotError] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [fail, setFail] = useState("");
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const put = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => {
    setF((p) => ({ ...p, [k]: v }));
    setErrors((e) => ({ ...e, [k]: "" }));
  };

  useEffect(() => {
    const c = new AbortController();
    setSlots(null);
    setSlotError(false);
    fetch(`/api/slots?day=${f.day}&guests=${f.guests}`, { signal: c.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(({ slots }: { slots: Slot[] }) => {
        setSlots(slots);
        setF((p) => (slots.some((s) => s.time === p.time && s.free) ? p : { ...p, time: "" }));
      })
      .catch(() => c.signal.aborted || setSlotError(true));
    return () => c.abort();
  }, [f.day, f.guests, reload]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setFail("");
    setErrors({});
    requestId.current ||= uuid();
    try {
      const { publicId } = await post<{ publicId: string }>("/api/bookings", { ...f, requestId: requestId.current });
      router.push(`/booking/${publicId}`);
    } catch (err) {
      const a = err as ApiError;
      setFail(a.message);
      setErrors(a.fields ?? {});
      if (a.status === 409) setReload((n) => n + 1);
      focusFirstError(form.current);
      setBusy(false);
    }
  }

  return (
    <form ref={form} onSubmit={submit} noValidate className="relative grid gap-7">
      <Honeypot value={f.website} onChange={(v) => put("website", v)} />
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Дата" error={errors.day}>
          <input type="date" className="field" value={f.day} min={today} max={maxDay} onChange={(e) => e.target.value && put("day", e.target.value)} />
        </Field>
        <Field label="Гостей" error={errors.guests}>
          <select className="field" value={f.guests} onChange={(e) => put("guests", Number(e.target.value))}>
            {Array.from({ length: maxGuests }, (_, i) => (
              <option key={i} value={i + 1}>{guestsLabel(i + 1)}</option>
            ))}
          </select>
        </Field>
      </div>

      <fieldset>
        <legend className="mb-2 text-[.9375rem] font-medium">Время</legend>
        <div aria-live="polite" className="min-h-24">
          {slotError ? (
            <p>Не удалось загрузить время. <button type="button" className="link text-wine" onClick={() => setReload((n) => n + 1)}>Повторить</button></p>
          ) : !slots ? (
            <div className="grid grid-cols-4 gap-2 sm:grid-cols-6" aria-label="Загружаем свободное время">
              {Array.from({ length: 12 }, (_, i) => <span key={i} className="h-11 animate-pulse bg-line/60" />)}
            </div>
          ) : !slots.some((s) => s.free) ? (
            <p>На этот день свободного времени нет. Попробуйте другую дату или меньше гостей.</p>
          ) : (
            <div className="grid grid-cols-4 gap-2 sm:grid-cols-6">
              {slots.map((s) => (
                <label key={s.time} className={`tnum grid h-11 place-items-center border transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-gold ${s.free ? "cursor-pointer border-line bg-white hover:border-wine has-checked:border-wine has-checked:bg-wine has-checked:text-warm" : "border-transparent bg-line/40 text-muted line-through"}`}>
                  <input type="radio" name="time" value={s.time} disabled={!s.free} checked={f.time === s.time} onChange={() => put("time", s.time)} aria-invalid={!!errors.time} className="sr-only" />
                  {s.time}
                </label>
              ))}
            </div>
          )}
        </div>
        {errors.time && <p className="mt-1.5 text-sm text-bad">{errors.time}</p>}
      </fieldset>

      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Имя" error={errors.name}>
          <input className="field" autoComplete="given-name" value={f.name} onChange={(e) => put("name", e.target.value)} />
        </Field>
        <Field label="Телефон" error={errors.phone}>
          <PhoneInput value={f.phone} onChange={(v) => put("phone", v)} />
        </Field>
        <Field label="Особые пожелания" optional hint="Детский стул, стол у окна, день рождения" error={errors.wishes} className="sm:col-span-2">
          <input className="field" maxLength={600} value={f.wishes} onChange={(e) => put("wishes", e.target.value)} />
        </Field>
        <Field label="Комментарий" optional error={errors.comment} className="sm:col-span-2">
          <textarea className="field" rows={3} maxLength={600} value={f.comment} onChange={(e) => put("comment", e.target.value)} />
        </Field>
      </div>

      <Consent checked={f.consent} onChange={(v) => put("consent", v)} error={errors.consent} />
      {fail && <p role="alert" className="border-l-2 border-bad bg-bad/8 px-4 py-3 text-bad">{fail}</p>}
      <div>
        <button className="btn btn-wine w-full sm:w-auto" disabled={busy}>{busy ? "Отправляем…" : "Отправить заявку"}</button>
        <p className="mt-3 text-sm text-muted">Бронь начнёт действовать, когда администратор её подтвердит.</p>
      </div>
    </form>
  );
}
