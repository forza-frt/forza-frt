"use client";
import { motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import Image from "next/image";
import Link from "next/link";
import { useRef } from "react";

/** «Врата неба»: фото раскрывается из арки на весь экран. Появление на CSS, чтобы не ждать загрузки скриптов. */
export function Hero({ delivery }: { delivery: boolean }) {
  const ref = useRef<HTMLElement>(null);
  const reduce = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end start"] });
  const y = useTransform(scrollYProgress, [0, 1], ["0%", reduce ? "0%" : "18%"]);
  return (
    <section ref={ref} className="relative flex h-svh min-h-[38rem] flex-col justify-end overflow-hidden bg-burgundy text-cream">
      <div className="hero-gate absolute inset-0 overflow-hidden">
        <motion.div className="absolute inset-0" style={{ y }}>
          <Image src="/photos/hero.jpg" alt="Стол с грузинскими блюдами" fill preload sizes="100vw" className="hero-zoom object-cover max-sm:object-[21%_50%]" />
        </motion.div>
        <div className="absolute inset-0 bg-linear-to-t from-burgundy-deep from-5% via-burgundy-deep/55 via-45% to-burgundy-deep/30" />
      </div>
      <div className="shell relative pb-24 lg:pb-14">
        <h1 className="t-hero overflow-hidden pt-[.1em] pb-[.06em]" aria-label="ЦИСКАРИ">
          {[..."ЦИСКАРИ"].map((c, i) => (
            <span key={i} aria-hidden="true" className="hero-letter inline-block" style={{ animationDelay: `${0.55 + i * 0.06}s` }}>{c}</span>
          ))}
        </h1>
        <div className="hero-rise mt-5 grid gap-7 lg:mt-8 lg:grid-cols-[1fr_auto] lg:items-end">
          <div>
            <p className="font-display text-3xl leading-tight lg:text-[2.75rem]">Вкус Грузии. <span className="block">Тепло гостеприимства.</span></p>
            <p className="mt-3 max-w-lg text-cream/90">Место, где традиции грузинской кухни встречаются с настоящим гостеприимством.</p>
          </div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-3">
            <Link href="/menu" className="btn btn-cream max-sm:w-full">Посмотреть меню</Link>
            <Link href="/booking" className="btn btn-ghost max-sm:w-full">Забронировать столик</Link>
            {delivery && <Link href="/delivery" className="link mx-3 py-2">Заказать доставку</Link>}
          </div>
        </div>
      </div>
    </section>
  );
}
