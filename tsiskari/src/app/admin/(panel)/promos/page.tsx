import { desc } from "drizzle-orm";
import type { Metadata } from "next";
import { Empty, Head, Panel } from "@/components/admin/parts";
import { ActionButton, ActionForm, Label } from "@/components/admin/ui";
import { rub } from "@/lib/format";
import { dayLabel, mskNow } from "@/lib/time";
import { createPromoAction, promoAction } from "@/server/admin-actions";
import { requireAdmin } from "@/server/auth";
import { db, promoCodes } from "@/server/db";

export const metadata: Metadata = { title: "Промокоды" };

export default async function PromosPage() {
  await requireAdmin();
  const rows = await db.select().from(promoCodes).orderBy(desc(promoCodes.id));
  const today = mskNow(new Date()).day;
  return (
    <>
      <Head title="Промокоды" />
      <div className="grid items-start gap-3 xl:grid-cols-[1fr_24rem]">
        <div className="grid gap-3">
          {!rows.length && <Empty>Промокодов пока нет. Создайте первый.</Empty>}
          {rows.map((p) => {
            const over = (p.expiresOn && p.expiresOn < today) || (p.usageLimit !== null && p.usedCount >= p.usageLimit);
            return (
              <article key={p.id} className="flex flex-wrap items-center justify-between gap-4 border border-line bg-white p-5">
                <div>
                  <p className="text-xl font-semibold">{p.code} <span className={`ml-2 text-[.9375rem] font-normal ${p.active && !over ? "text-ok" : "text-muted"}`}>{!p.active ? "выключен" : over ? "закончился" : "действует"}</span></p>
                  <p className="tnum text-muted">
                    Скидка {p.kind === "percent" ? `${p.value}%` : rub(p.value)}{p.minSubtotal > 0 && `, от ${rub(p.minSubtotal)}`}{p.expiresOn && `, до ${dayLabel(p.expiresOn)}`}. Использован {p.usedCount}{p.usageLimit !== null && ` из ${p.usageLimit}`} раз
                  </p>
                </div>
                <div className="flex items-center gap-4">
                  <ActionButton action={promoAction.bind(null, p.id, p.active ? "off" : "on")}>{p.active ? "Выключить" : "Включить"}</ActionButton>
                  <ActionButton variant="text" confirm="Удалить?" action={promoAction.bind(null, p.id, "delete")}>Удалить</ActionButton>
                </div>
              </article>
            );
          })}
        </div>
        <Panel title="Новый промокод">
          <ActionForm action={createPromoAction} submit="Создать" reset className="grid grid-cols-2 gap-4">
            <Label text="Код" className="col-span-2"><input name="code" className="field uppercase" placeholder="ГАМАРДЖОБА" /></Label>
            <Label text="Вид"><select name="kind" className="field"><option value="percent">Процент</option><option value="fixed">Рубли</option></select></Label>
            <Label text="Скидка"><input name="value" type="number" min={1} className="field" /></Label>
            <Label text="Сумма от, ₽"><input name="minSubtotal" type="number" min={0} className="field" defaultValue={0} /></Label>
            <Label text="Лимит" hint="Пусто: без лимита"><input name="usageLimit" type="number" min={1} className="field" /></Label>
            <Label text="Действует до" className="col-span-2"><input name="expiresOn" type="date" className="field" /></Label>
          </ActionForm>
        </Panel>
      </div>
    </>
  );
}
