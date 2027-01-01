"use client";
import { motion } from "motion/react";
import { useEffect } from "react";
import { SOFT } from "@/components/motion";

// Первая загрузка идёт без затемнения, чтобы не задерживать показ; переходы внутри сайта — плавные.
let visited = false;

export default function Template({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    visited = true;
  }, []);
  return (
    <motion.div initial={visited ? { opacity: 0 } : false} animate={{ opacity: 1 }} transition={{ duration: 0.55, ease: SOFT }}>
      {children}
    </motion.div>
  );
}
