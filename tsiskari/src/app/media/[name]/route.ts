import { readFile } from "node:fs/promises";
import path from "node:path";
import { uploadDir } from "@/server/uploads";

export async function GET(_: Request, { params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  // Имена выдаёт только сервер, поэтому всё остальное (включая ../) отсекаем.
  if (!/^[\w-]+\.webp$/.test(name)) return new Response(null, { status: 404 });
  const file = await readFile(path.join(uploadDir(), name)).catch(() => null);
  if (!file) return new Response(null, { status: 404 });
  return new Response(new Uint8Array(file), { headers: { "content-type": "image/webp", "cache-control": "public, max-age=31536000, immutable" } });
}
