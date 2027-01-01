import { createHash, timingSafeEqual } from "node:crypto";
import { cleanUp, flushSoon } from "@/server/telegram/outbox";

const sha = (s: string) => createHash("sha256").update(s).digest();

/** Ежедневная уборка на Vercel: расписание задано в vercel.json, CRON_SECRET он подставляет сам. */
export async function GET(req: Request) {
  const secret = process.env.CRON_SECRET;
  if (!secret || !timingSafeEqual(sha(req.headers.get("authorization") ?? ""), sha(`Bearer ${secret}`))) return new Response(null, { status: 401 });
  await cleanUp();
  flushSoon();
  return Response.json({ ok: true });
}
