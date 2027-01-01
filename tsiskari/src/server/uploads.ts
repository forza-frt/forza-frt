import "server-only";
import { randomUUID } from "node:crypto";
import { mkdir, unlink, writeFile } from "node:fs/promises";
import path from "node:path";
import sharp, { type OutputInfo } from "sharp";
import { UserError } from "./errors";

export const uploadDir = () => path.resolve(/* turbopackIgnore: true */ process.env.UPLOAD_DIR || "./uploads");

/** Файл всегда пересобирается sharp: на диск попадает чистый WebP без EXIF и чужого содержимого. */
export async function saveImage(file: File) {
  if (file.size > 10 * 1024 * 1024) throw new UserError("Фото больше 10 МБ");
  let out: { data: Buffer; info: OutputInfo };
  try {
    out = await sharp(Buffer.from(await file.arrayBuffer()), { limitInputPixels: 80_000_000 })
      .rotate()
      .resize(2200, 2200, { fit: "inside", withoutEnlargement: true })
      .webp({ quality: 84 })
      .toBuffer({ resolveWithObject: true });
  } catch {
    throw new UserError("Не удалось прочитать фото. Подойдут JPG, PNG, WebP или AVIF.");
  }
  const name = `${randomUUID()}.webp`;
  await mkdir(uploadDir(), { recursive: true });
  await writeFile(path.join(uploadDir(), name), out.data);
  return { url: `/media/${name}`, width: out.info.width, height: out.info.height };
}

export async function removeImage(url: string | null) {
  const name = url?.match(/^\/media\/([\w-]+\.webp)$/)?.[1];
  if (name) await unlink(path.join(uploadDir(), name)).catch(() => {});
}
