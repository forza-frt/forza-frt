/** Борджгали — грузинский солнечный знак: семь крыльев вокруг центра. */
export function Borjgali({ className, arms = 7 }: { className?: string; arms?: number }) {
  return (
    <svg viewBox="-50 -50 100 100" className={className} fill="none" stroke="currentColor" strokeWidth="1.4" aria-hidden="true">
      {Array.from({ length: arms }, (_, i) => (
        <g key={i} transform={`rotate(${(360 / arms) * i})`}>
          <path d="M0-7C10-16 15-29 6-43c-3-4-9-4-11 0-1.5 3.5 1 7 4 6" />
          <path d="M4-11C11-18 16-27 13.5-37" />
          <path d="M-1-9C4-16 7-24 3.5-33" />
        </g>
      ))}
      <circle r="6.5" />
      <circle r="2.2" fill="currentColor" stroke="none" />
    </svg>
  );
}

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

/** Тонкая линия с ромбом — разделитель из грузинской вышивки. */
export function Rule({ className = "" }: { className?: string }) {
  return (
    <div className={`flex items-center gap-3 ${className}`} aria-hidden="true">
      <span className="h-px flex-1 bg-current opacity-40" />
      <svg viewBox="0 0 44 12" className="h-3 w-11" fill="none" stroke="currentColor">
        <path d="M22 1l5 5-5 5-5-5 5-5ZM8 3l3 3-3 3-3-3 3-3ZM36 3l3 3-3 3-3-3 3-3Z" />
      </svg>
      <span className="h-px flex-1 bg-current opacity-40" />
    </div>
  );
}
