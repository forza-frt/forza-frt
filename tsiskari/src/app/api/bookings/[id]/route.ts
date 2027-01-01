import { z } from "zod";
import { getPublicBooking, moveBooking } from "@/server/bookings";
import { UserError } from "@/server/errors";
import { publicPost } from "@/server/http";

const uuid = z.uuid();

export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const id = uuid.safeParse((await params).id);
  const b = id.success ? await getPublicBooking(id.data) : null;
  return b ? Response.json({ status: b.status }) : Response.json({ error: "Бронь не найдена" }, { status: 404 });
}

export const POST = publicPost(z.object({ action: z.literal("cancel") }), { name: "booking-cancel", max: 10, seconds: 3600 }, async (_, req) => {
  const id = uuid.safeParse(new URL(req.url).pathname.split("/").pop());
  if (!id.success) throw new UserError("Бронь не найдена", 404);
  const b = await moveBooking({ publicId: id.data }, "cancelled", "Клиент");
  return { status: b.status };
});
