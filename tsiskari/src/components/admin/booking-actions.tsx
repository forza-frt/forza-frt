"use client";
import type { BookingStatus } from "@/lib/domain";
import { bookingStatusAction } from "@/server/admin-actions";
import { ActionButton } from "./ui";

export function BookingActions({ id, status }: { id: number; status: BookingStatus }) {
  if (status === "new")
    return (
      <>
        <ActionButton variant="wine" action={() => bookingStatusAction(id, "confirmed")}>Подтвердить</ActionButton>
        <ActionButton confirm="Отклонить заявку?" action={() => bookingStatusAction(id, "declined")}>Отклонить</ActionButton>
      </>
    );
  if (status === "confirmed") return <ActionButton variant="text" confirm="Отменить бронь?" action={() => bookingStatusAction(id, "cancelled")}>Отменить</ActionButton>;
  return null;
}
