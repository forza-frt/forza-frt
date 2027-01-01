"use client";
import { motion, MotionConfig, useReducedMotion, useScroll, useTransform } from "motion/react";
import { useRef, type ReactNode } from "react";

export const SOFT = [0.22, 1, 0.36, 1] as const;

export const MotionRoot = ({ children }: { children: ReactNode }) => <MotionConfig reducedMotion="user" transition={{ duration: 0.7, ease: SOFT }}>{children}</MotionConfig>;

/** Плавное появление при прокрутке, один раз. */
export function Reveal({ children, delay = 0, y = 28, className, as = "div" }: { children: ReactNode; delay?: number; y?: number; className?: string; as?: "div" | "li" | "section" }) {
  const C = motion[as];
  return (
    <C data-reveal className={className} initial={{ opacity: 0, y }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "0px 0px -8% 0px" }} transition={{ duration: 0.9, delay, ease: SOFT }}>
      {children}
    </C>
  );
}

/** Заголовок поднимается из-под линии слово за словом. */
export function Title({ text, as = "h2", className = "", delay = 0 }: { text: string; as?: "h1" | "h2"; className?: string; delay?: number }) {
  const C = motion[as];
  return (
    <C className={className} initial="off" whileInView="on" viewport={{ once: true, margin: "0px 0px -8% 0px" }} transition={{ staggerChildren: 0.07, delayChildren: delay }}>
      {text.split(" ").map((w, i) => (
        <span key={i}>
          {i > 0 && " "}
          <span className="inline-block overflow-hidden pb-[.16em] -mb-[.16em] align-bottom">
            <motion.span data-reveal className="inline-block" variants={{ off: { y: "105%" }, on: { y: 0 } }} transition={{ duration: 0.95, ease: SOFT }}>
              {w}
            </motion.span>
          </span>
        </span>
      ))}
    </C>
  );
}

/** Фото внутри рамки движется медленнее страницы. */
export function Parallax({ children, className = "", amount = 9 }: { children: ReactNode; className?: string; amount?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "end start"] });
  const y = useTransform(scrollYProgress, [0, 1], [`-${amount}%`, `${amount}%`]);
  return (
    <div ref={ref} className={`relative overflow-hidden ${className}`}>
      <motion.div className="absolute inset-x-0" style={{ y: reduce ? 0 : y, top: `-${amount * 1.3}%`, bottom: `-${amount * 1.3}%` }}>
        {children}
      </motion.div>
    </div>
  );
}
