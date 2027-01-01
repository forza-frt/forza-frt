import type { ActionState } from "@/server/admin-actions";

type Action = (s: ActionState, f: FormData) => Promise<ActionState>;
const LIMIT = 4 * 1024 * 1024; // больше Vercel в одном запросе не принимает

/** Снимок с телефона уменьшаем до отправки: грузится быстрее и проходит по размеру. */
async function shrink(file: File) {
  if (file.size < 1024 * 1024) return file;
  try {
    const img = await createImageBitmap(file, { imageOrientation: "from-image" });
    const k = Math.min(1, 2200 / Math.max(img.width, img.height));
    const c = document.createElement("canvas");
    c.width = Math.round(img.width * k);
    c.height = Math.round(img.height * k);
    const ctx = c.getContext("2d")!;
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.drawImage(img, 0, 0, c.width, c.height);
    img.close();
    const blob = await new Promise<Blob | null>((ok) => c.toBlob(ok, "image/jpeg", 0.88));
    return blob && blob.size < file.size ? new File([blob], "photo.jpg", { type: "image/jpeg" }) : file;
  } catch {
    return file; // браузер не понял формат, решит сервер
  }
}
const tooBig = (f: File): ActionState => ({ error: `«${f.name}»: файл слишком большой, сохраните фото в JPG`, at: Date.now() });

/** Отправляет форму с одним фото в поле name. */
export const withPhoto = (name: string, action: Action): Action => async (s, f) => {
  const file = f.get(name);
  if (file instanceof File && file.size) {
    const small = await shrink(file);
    if (small.size > LIMIT) return tooBig(file);
    f.set(name, small);
  }
  return action(s, f);
};

/** Несколько фото отправляет по одному. При ошибке сообщает, сколько уже сохранено. */
export const eachPhoto = (name: string, action: Action): Action => async (s, f) => {
  const files = f.getAll(name).filter((x): x is File => x instanceof File && x.size > 0);
  if (files.length < 2) return withPhoto(name, action)(s, f);
  for (const [i, file] of files.entries()) {
    f.set(name, file);
    const r = await withPhoto(name, action)(s, f);
    if (r.error) return { ...r, error: `${r.error}. Добавлено фото: ${i}` };
  }
  return { ok: `Добавлено фото: ${files.length}`, at: Date.now() };
};
