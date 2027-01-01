import { createBooking } from "@/server/bookings";
import { publicPost } from "@/server/http";
import { bookingSchema } from "@/server/validation";

export const POST = publicPost(bookingSchema, { name: "booking", max: 8, seconds: 3600 }, createBooking);
