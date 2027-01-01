"use client";
import { AnimatePresence, motion, useIsPresent, type TargetAndTransition } from "motion/react";
import { useEffect, useRef, type ReactNode } from "react";
import { SOFT } from "./motion";

const FROM: Record<Kind, TargetAndTransition> = {
  right: { x: "100%" },
  center: { opacity: 0, y: 40, scale: 0.97 },
  full: { opacity: 0 },
};
type Kind = "right" | "center" | "full";
const SHAPE: Record<Kind, string> = {
  right: "ml-auto h-full w-full max-w-md",
  center: "m-auto max-h-[92dvh] w-[min(58rem,calc(100vw-1.5rem))] overflow-y-auto",
  full: "h-full w-full",
};

type Props = { open: boolean; onClose: () => void; label: string; kind?: Kind; className?: string; children: ReactNode };

/** Модальное окно на нативном <dialog>: фокус и клавиатура работают сами, Motion отвечает только за движение. */
export function Sheet(p: Props) {
  return <AnimatePresence>{p.open && <Panel {...p} />}</AnimatePresence>;
}

function Panel({ onClose, label, kind = "center", className = "", children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const present = useIsPresent();
  useEffect(() => {
    const d = ref.current!;
    if (!present) {
      // Окно уже уезжает: страница под ним снова доступна, остаётся только картинка.
      d.setAttribute("open", "");
      d.inert = true;
      return;
    }
    d.inert = false;
    if (!d.matches(":modal")) {
      d.removeAttribute("open");
      d.showModal();
    }
    const root = document.documentElement;
    const prev = root.style.cssText;
    const gap = window.innerWidth - root.clientWidth;
    root.style.overflow = "hidden";
    if (gap) root.style.paddingRight = `${gap}px`;
    return () => {
      root.style.cssText = prev;
      if (d.open) d.close();
    };
  }, [present]);
  return (
    <motion.dialog
      ref={ref}
      aria-label={label}
      className="fixed inset-0 z-50 m-0 flex h-dvh max-h-none w-screen max-w-none overflow-hidden bg-transparent p-0 text-charcoal outline-none backdrop:bg-transparent"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      initial={{ backgroundColor: "rgba(36,18,22,0)" }}
      animate={{ backgroundColor: "rgba(36,18,22,.62)" }}
      exit={{ backgroundColor: "rgba(36,18,22,0)" }}
      transition={{ duration: 0.35 }}
      style={{ pointerEvents: present ? "auto" : "none" }}
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <motion.div className={`${SHAPE[kind]} ${className}`} initial={FROM[kind]} animate={{ x: 0, y: 0, opacity: 1, scale: 1 }} exit={FROM[kind]} transition={{ duration: 0.5, ease: SOFT }}>
        {children}
      </motion.div>
    </motion.dialog>
  );
}
