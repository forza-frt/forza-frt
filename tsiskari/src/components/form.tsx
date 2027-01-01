"use client";
import { useId, type ReactElement, type ReactNode, cloneElement } from "react";
import { maskPhone } from "@/lib/format";

/** Подпись, поле, подсказка и ошибка, связанные для экранных дикторов. */
export function Field({ label, error, hint, optional, className = "", children }: { label: string; error?: string; hint?: ReactNode; optional?: boolean; className?: string; children: ReactElement<Record<string, unknown>> }) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-[.9375rem] font-medium">
        {label} {optional && <span className="font-normal opacity-70">(необязательно)</span>}
      </label>
      {cloneElement(children, { id, "aria-invalid": error ? true : undefined, "aria-describedby": error || hint ? `${id}-d` : undefined })}
      {(error || hint) && <p id={`${id}-d`} className={`mt-1.5 text-sm ${error ? "form-error text-bad" : "opacity-75"}`}>{error || hint}</p>}
    </div>
  );
}

export const PhoneInput = ({ value, onChange, ...p }: { value: string; onChange: (v: string) => void }) => (
  <input
    {...p}
    className="field tnum"
    type="tel"
    inputMode="tel"
    autoComplete="tel"
    placeholder="+7 (999) 123-45-67"
    value={value}
    onChange={(e) => {
      const v = e.target.value;
      // При стирании маска не должна возвращать удалённый символ.
      onChange(v.length < value.length ? v : maskPhone(v));
    }}
    onBlur={() => onChange(maskPhone(value))}
  />
);

/** Поле-ловушка: люди его не видят, простые боты заполняют. */
export const Honeypot = ({ value, onChange }: { value: string; onChange: (v: string) => void }) => (
  <div aria-hidden="true" className="absolute -left-[9999px] h-0 overflow-hidden">
    <label>
      Не заполняйте это поле
      <input tabIndex={-1} autoComplete="off" name="website" value={value} onChange={(e) => onChange(e.target.value)} />
    </label>
  </div>
);

export function Consent({ checked, onChange, error }: { checked: boolean; onChange: (v: boolean) => void; error?: string }) {
  return (
    <div>
      <label className="flex cursor-pointer items-start gap-3 text-[.9375rem]">
        <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} aria-invalid={!!error} className="mt-0.5 size-5 shrink-0 accent-wine" />
        <span>
          Согласен на обработку персональных данных по{" "}
          <a href="/privacy" target="_blank" className="link">политике кафе</a>
        </span>
      </label>
      {error && <p className="form-error mt-1.5 text-sm text-bad">{error}</p>}
    </div>
  );
}

/** После ошибки ведём к первому проблемному полю. */
export const focusFirstError = (form: HTMLElement | null) => requestAnimationFrame(() => form?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus());
