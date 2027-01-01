import type { ReactNode } from "react";
import { Borjgali } from "@/components/brand";
import { Title } from "@/components/motion";

export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="relative overflow-hidden bg-cream pt-18 lg:pt-20">
      <Borjgali className="spin-slow absolute -top-24 -right-24 size-80 text-gold opacity-40 lg:size-[30rem]" />
      <div className="shell relative pt-12 pb-10 lg:pt-20 lg:pb-14">
        <Title as="h1" text={title} className="t-1 max-w-[12ch] text-burgundy" />
        {children && <div className="mt-6 max-w-2xl text-lg">{children}</div>}
      </div>
    </div>
  );
}
