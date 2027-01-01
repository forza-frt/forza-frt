"use client";
import { AnimatePresence, motion } from "motion/react";
import Image from "next/image";
import { useEffect, useState } from "react";
import { IconClose, IconLeft, IconRight } from "@/components/icons";
import { SOFT } from "@/components/motion";
import { Sheet } from "@/components/sheet";
import { GALLERY_CATEGORIES, GALLERY_LABEL, type GalleryCategory } from "@/lib/domain";

export type Photo = { id: number; image: string; width: number; height: number; title: string; category: GalleryCategory; isStock: boolean };

/** Раскладка по столбцам: каждое фото идёт в самый короткий, порядок сохраняется. */
function columns(photos: Photo[], n: number) {
  const cols = Array.from({ length: n }, () => ({ h: 0, items: [] as { p: Photo; i: number }[] }));
  photos.forEach((p, i) => {
    const c = cols.reduce((a, b) => (b.h < a.h - 0.01 ? b : a));
    c.items.push({ p, i });
    c.h += p.height / p.width;
  });
  return cols.map((c) => c.items);
}

export function Gallery({ photos }: { photos: Photo[] }) {
  const [cat, setCat] = useState<GalleryCategory | null>(null);
  const [at, setAt] = useState<number | null>(null);
  const [n, setN] = useState(3);
  useEffect(() => {
    const f = () => setN(innerWidth < 640 ? 2 : 3);
    f();
    addEventListener("resize", f);
    return () => removeEventListener("resize", f);
  }, []);
  const shown = photos.filter((p) => !cat || p.category === cat);
  const cats = GALLERY_CATEGORIES.filter((c) => photos.some((p) => p.category === c));

  return (
    <>
      <div role="group" aria-label="Категории фотографий" className="no-bar -mx-5 mb-8 flex gap-6 overflow-x-auto px-5 lg:mb-12">
        {[null, ...cats].map((c) => (
          <button key={c ?? "all"} type="button" aria-pressed={cat === c} onClick={() => setCat(c)} className={`relative min-h-11 shrink-0 text-lg whitespace-nowrap ${cat === c ? "text-wine" : "text-muted hover:text-charcoal"}`}>
            {c ? GALLERY_LABEL[c] : "Все"}
            {cat === c && <motion.span layoutId="gcat" className="absolute inset-x-0 bottom-1 h-0.5 bg-gold" transition={{ duration: 0.45, ease: SOFT }} />}
          </button>
        ))}
      </div>
      <div className="flex gap-3 lg:gap-6">
        {columns(shown, n).map((col, ci) => (
          <div key={ci} className="flex min-w-0 flex-1 flex-col gap-3 lg:gap-6">
            <AnimatePresence mode="popLayout">
              {col.map(({ p, i }) => (
                <motion.button
                  key={p.id}
                  type="button"
                  data-reveal
                  onClick={() => setAt(i)}
                  aria-label={`Увеличить: ${p.title || GALLERY_LABEL[p.category]}`}
                  initial={{ opacity: 0, y: 30 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, margin: "0px 0px -4% 0px" }}
                  exit={{ opacity: 0 }}
                  transition={{ duration: 0.7, ease: SOFT, delay: ci * 0.07 }}
                  className="group relative block w-full cursor-zoom-in overflow-hidden bg-cream"
                  style={{ aspectRatio: `${p.width}/${p.height}` }}
                >
                  <Image src={p.image} alt={p.title} fill sizes="(min-width:640px) 31vw, 46vw" className="object-cover transition-transform duration-[1200ms] ease-soft group-hover:scale-105" />
                </motion.button>
              ))}
            </AnimatePresence>
          </div>
        ))}
      </div>
      <Lightbox photos={shown} at={at} onMove={setAt} />
    </>
  );
}

function Lightbox({ photos, at, onMove }: { photos: Photo[]; at: number | null; onMove: (i: number | null) => void }) {
  const [dir, setDir] = useState(1);
  const go = (d: number) => {
    if (at === null) return;
    setDir(d);
    onMove((at + d + photos.length) % photos.length);
  };
  useEffect(() => {
    if (at === null) return;
    const f = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") go(1);
      if (e.key === "ArrowLeft") go(-1);
    };
    addEventListener("keydown", f);
    return () => removeEventListener("keydown", f);
  });
  const p = at === null ? null : photos[at];
  const nav = "grid size-12 shrink-0 place-items-center rounded-full border border-cream/40 text-cream transition-colors hover:bg-cream hover:text-burgundy";
  return (
    <Sheet open={!!p} onClose={() => onMove(null)} label="Просмотр фотографий" kind="full" className="bg-burgundy-deep text-cream">
      {p && at !== null && (
        <div className="flex h-full flex-col">
          <div className="flex items-center justify-between px-5 py-3">
            <p className="tnum" aria-live="polite">{at + 1} из {photos.length}</p>
            <button type="button" onClick={() => onMove(null)} aria-label="Закрыть" className="-mr-2 grid size-11 place-items-center"><IconClose /></button>
          </div>
          <div className="relative min-h-0 flex-1 touch-pan-y overflow-hidden">
            <AnimatePresence initial={false} custom={dir}>
              <motion.div
                key={p.id}
                custom={dir}
                variants={{ in: (d: number) => ({ opacity: 0, x: d * 80, scale: 0.97 }), on: { opacity: 1, x: 0, scale: 1 }, out: (d: number) => ({ opacity: 0, x: d * -80 }) }}
                initial="in"
                animate="on"
                exit="out"
                transition={{ duration: 0.45, ease: SOFT }}
                drag="x"
                dragConstraints={{ left: 0, right: 0 }}
                dragElastic={0.35}
                onDragEnd={(_, i) => Math.abs(i.offset.x) > 60 && go(i.offset.x < 0 ? 1 : -1)}
                className="absolute inset-0 mx-4 lg:mx-24"
              >
                {/* Снизу уже загруженная миниатюра, чтобы кадр не был пустым, пока грузится большое фото. */}
                <Image src={p.image} alt="" fill sizes="(min-width:640px) 31vw, 46vw" draggable={false} className="object-contain" />
                <Image src={p.image} alt={p.title} fill loading="eager" sizes="100vw" draggable={false} className="object-contain" />
              </motion.div>
            </AnimatePresence>
          </div>
          <div className="flex items-center justify-between gap-4 px-5 py-4">
            <button type="button" className={nav} onClick={() => go(-1)} aria-label="Предыдущее фото"><IconLeft /></button>
            <p className="text-center">{p.title}{p.isStock && <span className="block text-sm text-cream/75">Временное фото, снято не в кафе</span>}</p>
            <button type="button" className={nav} onClick={() => go(1)} aria-label="Следующее фото"><IconRight /></button>
          </div>
        </div>
      )}
    </Sheet>
  );
}
