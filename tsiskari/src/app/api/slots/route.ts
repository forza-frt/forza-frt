import { z } from "zod";
import { isDay } from "@/lib/time";
import { freeSlots } from "@/server/bookings";
import { clientIp, errorResponse } from "@/server/http";
import { rateLimit } from "@/server/rate-limit";

const schema = z.object({ day: z.string().refine(isDay), guests: z.coerce.number().int().min(1).max(200) });

export async function GET(req: Request) {
  try {
    await rateLimit(`slots:${clientIp(req.headers)}`, 120, 60);
    const q = schema.safeParse(Object.fromEntries(new URL(req.url).searchParams));
    if (!q.success) return Response.json({ error: "Некорректный запрос" }, { status: 422 });
    return Response.json({ slots: await freeSlots(q.data.day, q.data.guests) }, { headers: { "cache-control": "no-store" } });
  } catch (e) {
    return errorResponse(e);
  }
}
