"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, post } from "@/lib/api";

/** Следит за статусом заказа или брони и даёт отменить, пока это возможно. */
export function LiveStatus({ url, status, final, canCancel, what }: { url: string; status: string; final: boolean; canCancel: boolean; what: "заказ" | "бронь" }) {
  const router = useRouter();
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (final) return;
    const t = setInterval(() => {
      if (document.hidden) return;
      fetch(url).then((r) => r.json()).then((j) => j.status && j.status !== status && router.refresh()).catch(() => {});
    }, 15_000);
    return () => clearInterval(t);
  }, [url, status, final, router]);
  if (!canCancel) return null;

  async function cancel() {
    setBusy(true);
    setError("");
    try {
      await post(url, { action: "cancel" });
    } catch (e) {
      setError((e as ApiError).message);
    }
    router.refresh();
    setBusy(false);
    setAsk(false);
  }
  return (
    <div className="mt-8">
      {ask ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="basis-full">Точно отменить {what}?</p>
          <button type="button" className="btn btn-wine" disabled={busy} onClick={cancel}>{busy ? "Отменяем…" : "Да, отменить"}</button>
          <button type="button" className="btn btn-line text-wine" onClick={() => setAsk(false)}>Оставить</button>
        </div>
      ) : (
        <button type="button" className="link text-wine" onClick={() => setAsk(true)}>Отменить {what}</button>
      )}
      {error && <p role="alert" className="mt-3 text-bad">{error}</p>}
    </div>
  );
}
