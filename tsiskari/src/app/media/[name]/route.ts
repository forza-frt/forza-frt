import { eq } from "drizzle-orm";
import { db, files } from "@/server/db";

export async function GET(_: Request, { params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  // Имена выдаёт только сервер, всё остальное отсекаем до запроса к базе.
  if (!/^[\w-]+\.webp$/.test(name)) return new Response(null, { status: 404 });
  const [file] = await db.select({ data: files.data }).from(files).where(eq(files.name, name));
  if (!file) return new Response(null, { status: 404 });
  return new Response(new Uint8Array(file.data), { headers: { "content-type": "image/webp", "cache-control": "public, max-age=31536000, s-maxage=31536000, immutable" } });
}
