"use client";
import { MotionConfig } from "motion/react";
import type { ReactNode } from "react";

/** Общий темп движения: только окна, корзина и галерея. При «уменьшить движение» в системе отключается. */
export const SOFT = [0.22, 1, 0.36, 1] as const;
export const MotionRoot = ({ children }: { children: ReactNode }) => <MotionConfig reducedMotion="user" transition={{ duration: 0.25, ease: SOFT }}>{children}</MotionConfig>;
