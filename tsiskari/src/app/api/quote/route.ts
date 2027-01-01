import { publicPost } from "@/server/http";
import { quote } from "@/server/orders";
import { quoteSchema } from "@/server/validation";

export const POST = publicPost(quoteSchema, { name: "quote", max: 120, seconds: 60 }, (d) => quote(d.type, d.cart, d.promo));
