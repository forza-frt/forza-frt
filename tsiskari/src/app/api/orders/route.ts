import { publicPost } from "@/server/http";
import { createOrder } from "@/server/orders";
import { orderSchema } from "@/server/validation";

export const POST = publicPost(orderSchema, { name: "order", max: 12, seconds: 3600 }, createOrder);
