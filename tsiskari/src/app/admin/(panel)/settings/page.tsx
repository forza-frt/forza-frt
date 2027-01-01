import { and, count, desc, isNotNull, isNull } from "drizzle-orm";
import type { Metadata } from "next";
import { Head, Panel } from "@/components/admin/parts";
import { ActionButton, ActionForm, Check, Label } from "@/components/admin/ui";
import { prettyPhone } from "@/lib/format";
import { passwordAction, saveSettingsAction, telegramTestAction } from "@/server/admin-actions";
import { requireAdmin } from "@/server/auth";
import { db, outbox } from "@/server/db";
import { getSettings } from "@/server/settings";
import { telegramConfig, telegramReady } from "@/server/telegram/api";

export const metadata: Metadata = { title: "Настройки" };
const DAYS = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"];

export default async function SettingsPage() {
  await requireAdmin();
  const s = await getSettings();
  const tg = telegramConfig();
  const ready = telegramReady();
  const [[wait], [err]] = await Promise.all([
    db.select({ n: count() }).from(outbox).where(isNull(outbox.sentAt)),
    db.select({ e: outbox.lastError }).from(outbox).where(and(isNull(outbox.sentAt), isNotNull(outbox.lastError))).orderBy(desc(outbox.id)).limit(1),
  ]);
  const num = (name: string, text: string, v: number | null, hint?: string) => <Label text={text} hint={hint}><input name={name} type="number" min={0} className="field" defaultValue={v ?? ""} /></Label>;
  const txt = (name: string, text: string, v: string, hint?: string, className?: string) => <Label text={text} hint={hint} className={className}><input name={name} className="field" defaultValue={v} /></Label>;
  const two = "grid gap-4 sm:grid-cols-2";
  const row = (label: string, ok: boolean, yes: string, no: string) => <li className="flex justify-between gap-5 border-b border-line py-2.5"><span>{label}</span><span className={ok ? "text-ok" : "text-muted"}>{ok ? yes : no}</span></li>;
  return (
    <>
      <Head title="Настройки" />
      <div className="grid grid-cols-1 items-start gap-3 xl:grid-cols-2">
        <Panel title={s.demoMode ? "Сайт в демо-режиме" : "Сайт открыт"} className={s.demoMode ? "border-gold! xl:col-span-2" : "xl:col-span-2"}>
          <p className="mb-3 max-w-3xl">В демо-режиме на сайте стоят пометки DEMO, а поисковики его не видят. Выключите режим, когда внесёте телефон, адрес, реквизиты и настоящее меню.</p>
          <ActionForm action={saveSettingsAction.bind(null, "mode")}><Check name="demoMode" label="Демо-режим" defaultChecked={s.demoMode} /></ActionForm>
        </Panel>
        <Panel title="Контакты и соцсети">
          <ActionForm action={saveSettingsAction.bind(null, "contacts")} className={two}>
            {txt("phone", "Телефон", prettyPhone(s.phone))}
            {txt("address", "Адрес", s.address, "Улица и дом, без города")}
            {txt("latitude", "Широта", s.latitude?.toString() ?? "", "Для точки на карте")}
            {txt("longitude", "Долгота", s.longitude?.toString() ?? "", "Скопируйте из Яндекс Карт")}
            {txt("telegramUrl", "Telegram", s.telegramUrl, "https://t.me/…")}
            {txt("vkUrl", "ВКонтакте", s.vkUrl, "https://vk.com/…")}
            {txt("whatsappUrl", "WhatsApp", s.whatsappUrl, "https://wa.me/…")}
            {txt("instagramUrl", "Instagram", s.instagramUrl, "Сайт сам добавит обязательную сноску о Meta")}
          </ActionForm>
        </Panel>
        <Panel title="Часы работы">
          <ActionForm action={saveSettingsAction.bind(null, "hours")} className="grid gap-2">
            {DAYS.map((d, i) => (
              <div key={d} className="grid grid-cols-2 items-center gap-x-3 gap-y-1 sm:grid-cols-[1fr_8rem_8rem]">
                <div className="max-sm:col-span-2"><Check name={`on${i}`} label={d} defaultChecked={!!s.hours[i]} /></div>
                <input type="time" name={`open${i}`} aria-label={`${d}: открытие`} className="field px-2!" defaultValue={s.hours[i]?.open ?? "11:00"} />
                <input type="time" name={`close${i}`} aria-label={`${d}: закрытие`} className="field px-2!" defaultValue={s.hours[i]?.close ?? "23:00"} />
              </div>
            ))}
            <p className="text-sm text-muted">Снимите отметку, если день выходной. Закрытие после полуночи указывайте как есть, например 02:00.</p>
          </ActionForm>
        </Panel>
        <Panel title="Доставка и самовывоз">
          <ActionForm action={saveSettingsAction.bind(null, "delivery")} className={two}>
            <Check name="deliveryEnabled" label="Доставка работает" defaultChecked={s.deliveryEnabled} />
            <Check name="pickupEnabled" label="Самовывоз работает" defaultChecked={s.pickupEnabled} />
            {txt("deliveryArea", "Зона доставки", s.deliveryArea, undefined, "sm:col-span-2")}
            {num("minOrder", "Минимальный заказ, ₽", s.minOrder)}
            {num("deliveryFee", "Стоимость доставки, ₽", s.deliveryFee)}
            {num("freeDeliveryFrom", "Бесплатно от, ₽", s.freeDeliveryFrom, "Пусто: бесплатной доставки нет")}
            {num("prepMinutes", "Приготовление, мин", s.prepMinutes)}
            {num("deliveryMinutes", "Дорога курьера, мин", s.deliveryMinutes)}
            {num("orderDaysAhead", "Заказ вперёд, дней", s.orderDaysAhead, "1: только на сегодня")}
          </ActionForm>
        </Panel>
        <Panel title="Бронирование">
          <ActionForm action={saveSettingsAction.bind(null, "booking")} className={two}>
            <div className="sm:col-span-2"><Check name="bookingEnabled" label="Принимать заявки на сайте" defaultChecked={s.bookingEnabled} /></div>
            {num("seats", "Мест в зале", s.seats, "Сколько гостей сайт может посадить одновременно")}
            {num("maxGuests", "Гостей в одной брони, до", s.maxGuests)}
            {num("bookingDuration", "Стол занят, мин", s.bookingDuration)}
            {num("bookingStep", "Шаг времени, мин", s.bookingStep)}
            {num("bookingDaysAhead", "Бронь вперёд, дней", s.bookingDaysAhead)}
            {num("lastBookingBeforeClose", "Последняя бронь до закрытия, мин", s.lastBookingBeforeClose)}
          </ActionForm>
        </Panel>
        <Panel title="Telegram">
          <ul className="mb-4">
            {row("Токен бота", !!tg.token, "задан", "не задан")}
            {row("Чат для уведомлений", !!tg.chatId, "задан", "не задан")}
            {row("Кнопки под сообщениями", !!tg.secret, "включены", "выключены")}
            {row("Ждут отправки", !wait.n, "0", String(wait.n))}
          </ul>
          {err?.e && <p className="mb-4 text-bad">Последняя ошибка: {err.e}</p>}
          {tg.token && <ActionButton action={telegramTestAction}>{tg.chatId ? "Отправить проверку" : "Узнать ID чата"}</ActionButton>}
          {!ready && <p className="mt-4 text-muted">Токен и ID чата хранятся только в переменных сервера, поэтому здесь не меняются. Как подключить бота, написано в файле docs/SETUP.md. Заказы и брони сохраняются и без Telegram.</p>}
        </Panel>
        <Panel title="Реквизиты для политики данных">
          <ActionForm action={saveSettingsAction.bind(null, "legal")} className={two}>
            {txt("legalName", "ИП или ООО", s.legalName)}
            {txt("legalInn", "ИНН", s.legalInn)}
            {txt("legalAddress", "Юридический адрес", s.legalAddress)}
            {txt("legalEmail", "Почта для обращений", s.legalEmail)}
          </ActionForm>
        </Panel>
        <Panel title="Сменить пароль">
          <ActionForm action={passwordAction} reset className="grid max-w-md gap-4" submit="Сменить пароль">
            <Label text="Текущий пароль"><input name="current" type="password" autoComplete="current-password" className="field" /></Label>
            <Label text="Новый пароль" hint="От 10 символов"><input name="next" type="password" autoComplete="new-password" className="field" /></Label>
            <Label text="Ещё раз"><input name="repeat" type="password" autoComplete="new-password" className="field" /></Label>
          </ActionForm>
        </Panel>
      </div>
    </>
  );
}
