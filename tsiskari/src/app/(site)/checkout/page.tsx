import type { Metadata } from "next";
import { Checkout } from "@/components/cart/checkout";
import { PageHead } from "@/components/site/page-head";
import { orderSlots } from "@/lib/time";
import { getSettings } from "@/server/settings";

export const metadata: Metadata = { title: "Оформление заказа", robots: { index: false } };

export default async function CheckoutPage() {
  const s = await getSettings();
  const now = new Date();
  return (
    <>
      <PageHead title="Оформление">{s.demoMode && <p><span className="demo">DEMO</span> Демонстрационный режим: заказ сохранится в панели кафе, но готовить его пока не будут.</p>}</PageHead>
      {s.deliveryEnabled || s.pickupEnabled ? (
        <Checkout slots={{ delivery: orderSlots(s, "delivery", now), pickup: orderSlots(s, "pickup", now) }} deliveryEnabled={s.deliveryEnabled} pickupEnabled={s.pickupEnabled} deliveryArea={s.deliveryArea} address={s.address} minOrder={s.minOrder} />
      ) : <p className="shell py-20 text-lg">Сейчас мы не принимаем заказы на сайте. Ждём вас в кафе.</p>}
    </>
  );
}
