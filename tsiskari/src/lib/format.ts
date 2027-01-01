const nf = new Intl.NumberFormat("ru-RU");
export const rub = (n: number) => `${nf.format(n)}\u00a0₽`;

export function plural(n: number, one: string, few: string, many: string) {
  const a = Math.abs(n) % 100;
  const b = a % 10;
  if (a > 10 && a < 20) return many;
  if (b === 1) return one;
  if (b > 1 && b < 5) return few;
  return many;
}
export const guestsLabel = (n: number) => `${n} ${plural(n, "гость", "гостя", "гостей")}`;

/** Приводит российский номер к +7XXXXXXXXXX; null — если это не он. */
export function normalizePhone(raw: string): string | null {
  let d = raw.replace(/\D/g, "");
  if (d.length === 11 && (d[0] === "8" || d[0] === "7")) d = d.slice(1);
  return d.length === 10 && /^[3-9]/.test(d) ? `+7${d}` : null;
}
export function prettyPhone(p: string) {
  const m = p.match(/^\+7(\d{3})(\d{3})(\d{2})(\d{2})$/);
  return m ? `+7 (${m[1]}) ${m[2]}-${m[3]}-${m[4]}` : p;
}
/** Маска ввода: +7 (999) 123-45-67 */
export function maskPhone(raw: string) {
  let d = raw.replace(/\D/g, "");
  if (!d) return "";
  if (d[0] === "8" || d[0] === "7") d = d.slice(1);
  d = d.slice(0, 10);
  let out = "+7";
  if (d) out += ` (${d.slice(0, 3)}`;
  if (d.length > 3) out += `) ${d.slice(3, 6)}`;
  if (d.length > 6) out += `-${d.slice(6, 8)}`;
  if (d.length > 8) out += `-${d.slice(8, 10)}`;
  return out;
}
