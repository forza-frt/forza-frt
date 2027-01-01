import "server-only";
import { randomUUID } from "node:crypto";
import { eq } from "drizzle-orm";
import sharp, { type OutputInfo } from "sharp";
import { db, files } from "./db";
import { UserError } from "./errors";

/** Файл всегда пересобирается sharp: сохраняется чистый WebP без EXIF и чужого содержимого. */
export async function saveImage(file: File) {
  if (file.size > 10 * 1024 * 1024) throw new UserError("Фото больше 10 МБ");
  let out: { data: Buffer; info: OutputInfo };
  try {
    out = await sharp(Buffer.from(await file.arrayBuffer()), { limitInputPixels: 80_000_000 })
      .rotate()
      .resize(2200, 2200, { fit: "inside", withoutEnlargement: true })
      .webp({ quality: 82 })
      .toBuffer({ resolveWithObject: true });
  } catch {
    throw new UserError("Не удалось прочитать фото. Подойдут JPG, PNG, WebP или AVIF.");
  }
  const name = `${randomUUID()}.webp`;
  await db.insert(files).values({ name, data: out.data });
  return { url: `/media/${name}`, width: out.info.width, height: out.info.height };
}

export async function removeImage(url: string | null) {
  const name = url?.match(/^\/media\/([\w-]+\.webp)$/)?.[1];
  if (name) await db.delete(files).where(eq(files.name, name));
}
