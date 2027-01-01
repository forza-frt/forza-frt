import { z } from "zod";
import { UserError } from "@/server/errors";
import { publicPost } from "@/server/http";
import { getPublicOrder, moveOrder } from "@/server/orders";

const uuid = z.uuid();

export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const id = uuid.safeParse((await params).id);
  const order = id.success ? await getPublicOrder(id.data) : null;
  return order ? Response.json({ status: order.status }) : Response.json({ error: "Заказ не найден" }, { status: 404 });
}

/** Клиент может отменить заказ сам, пока кафе его не приняло. */
export const POST = publicPost(z.object({ action: z.literal("cancel") }), { name: "order-cancel", max: 10, seconds: 3600 }, async (_, req) => {
  const id = uuid.safeParse(new URL(req.url).pathname.split("/").pop());
  if (!id.success) throw new UserError("Заказ не найден", 404);
  const o = await moveOrder({ publicId: id.data }, "cancelled", "Клиент", "new");
  return { status: o.status };
});
