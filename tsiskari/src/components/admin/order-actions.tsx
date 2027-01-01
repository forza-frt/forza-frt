"use client";
import { useState } from "react";
import { isFinal, nextStatus, ORDER_FLOW, ORDER_STATUS_LABEL, type OrderStatus, type OrderType } from "@/lib/domain";
import { orderStatusAction } from "@/server/admin-actions";
import { ActionButton } from "./ui";

export function OrderActions({ id, type, status, full }: { id: number; type: OrderType; status: OrderStatus; full?: boolean }) {
  const [pick, setPick] = useState<OrderStatus | "">("");
  if (isFinal(status)) return full ? <p className="text-muted">Заказ закрыт, статус больше не меняется.</p> : null;
  const next = nextStatus(type, status);
  return (
    <>
      {next && <ActionButton variant="wine" action={() => orderStatusAction(id, next)}>{ORDER_STATUS_LABEL[next]}</ActionButton>}
      {full && (
        <span className="inline-flex gap-2">
          <select className="field min-h-11! w-auto! py-2!" aria-label="Другой статус" value={pick} onChange={(e) => setPick(e.target.value as OrderStatus)}>
            <option value="">Другой статус</option>
            {ORDER_FLOW[type].filter((s) => s !== status && s !== next).map((s) => <option key={s} value={s}>{ORDER_STATUS_LABEL[s]}</option>)}
          </select>
          {pick && <ActionButton action={async () => { const r = await orderStatusAction(id, pick); setPick(""); return r; }}>Сменить</ActionButton>}
        </span>
      )}
      <ActionButton variant="text" confirm="Отменить заказ?" action={() => orderStatusAction(id, "cancelled")}>Отменить</ActionButton>
    </>
  );
}
