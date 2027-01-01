/** Знак: арка-врата, в которой встаёт солнце. «Цискари» по-грузински — рассвет. */
export function Mark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 48" className={className} fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
      <path d="M2 47V20a18 18 0 0 1 36 0v27" />
      <path d="M12 38a8 8 0 0 1 16 0" fill="currentColor" stroke="none" />
      <path d="M20 25v-8m-8.5 10.7L7.2 21m21.3 6.7L32.8 21M8 35.5l-3-1.7m27 1.7 3-1.7M6 42.5h28M11 47h18" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-3 ${className}`}>
      <Mark className="h-9 w-auto" />
      <span className="font-display text-[1.7rem] leading-none tracking-wide">ЦИСКАРИ</span>
    </span>
  );
}
