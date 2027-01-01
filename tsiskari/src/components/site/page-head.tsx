import type { ReactNode } from "react";

export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="pt-18 lg:pt-20">
      <div className="shell pt-10 lg:pt-14">
        <h1 className="t-1 text-burgundy">{title}</h1>
        {children && <div className="mt-4 max-w-2xl">{children}</div>}
      </div>
    </div>
  );
}
