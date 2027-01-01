import { guestsLabel } from "@/lib/format";

/** Обычная GET-форма: ведёт на полную страницу брони с уже заполненными датой, временем и гостями. */
export function QuickBooking({ today, maxDay, maxGuests, times }: { today: string; maxDay: string; maxGuests: number; times: string[] }) {
  const label = "mb-1.5 block text-[.9375rem] text-cream/85";
  return (
    <form action="/booking" className="grid gap-4 sm:grid-cols-3">
      <label>
        <span className={label}>Дата</span>
        <input type="date" name="day" defaultValue={today} min={today} max={maxDay} required className="field" />
      </label>
      <label>
        <span className={label}>Время</span>
        <select name="time" className="field" defaultValue="19:00">{times.map((t) => <option key={t}>{t}</option>)}</select>
      </label>
      <label>
        <span className={label}>Гостей</span>
        <select name="guests" className="field" defaultValue="2">
          {Array.from({ length: maxGuests }, (_, i) => <option key={i} value={i + 1}>{guestsLabel(i + 1)}</option>)}
        </select>
      </label>
      <button className="btn btn-cream mt-2 sm:col-span-3 sm:justify-self-start">Выбрать столик</button>
    </form>
  );
}
