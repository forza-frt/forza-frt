import type { Metadata } from "next";
import { PageHead } from "@/components/site/page-head";
import { getSettings } from "@/server/settings";

export const metadata: Metadata = { title: "Обработка персональных данных", alternates: { canonical: "/privacy" } };

export default async function PrivacyPage() {
  const s = await getSettings();
  const gap = <mark className="bg-gold/40 px-1">заполнит владелец</mark>;
  return (
    <>
      <PageHead title="Обработка персональных данных" />
      <div className="shell py-12 lg:py-20">
        <div className="grid max-w-3xl gap-8 [&_h2]:mb-3 [&_h2]:text-3xl [&_h2]:text-burgundy [&_li]:ml-5 [&_li]:list-disc">
          <section><h2>Кто обрабатывает данные</h2><p>Оператор: {s.legalName || gap}, ИНН {s.legalInn || gap}, адрес {s.legalAddress || gap}, почта {s.legalEmail || gap}.</p></section>
          <section><h2>Какие данные и зачем</h2><ul><li>Имя и телефон: чтобы связаться с вами по заказу или брони.</li><li>Адрес доставки: чтобы привезти заказ.</li><li>Состав заказа, дата и пожелания: чтобы его выполнить.</li><li>IP-адрес: чтобы защитить сайт от спама. Хранится не дольше суток после последнего обращения.</li></ul></section>
          <section><h2>Основание</h2><p>Ваше согласие, которое вы даёте отметкой в форме, и исполнение договора, когда вы делаете заказ (Федеральный закон №152-ФЗ).</p></section>
          <section><h2>Кому передаём</h2><p>Сотрудникам кафе и курьеру. Уведомления о заказах приходят сотрудникам через мессенджер Telegram. Для рекламы данные никому не передаём.</p></section>
          <section><h2>Сколько храним</h2><p>До достижения цели обработки или до отзыва согласия, если закон не требует хранить дольше.</p></section>
          <section><h2>Ваши права</h2><p>Вы можете узнать, какие данные у нас есть, исправить их, удалить или отозвать согласие. Напишите на {s.legalEmail || gap}.</p></section>
          <section><h2>Cookie и хранилище браузера</h2><p>Корзина хранится в вашем браузере и никуда не отправляется до оформления. Рекламных и аналитических cookie на сайте нет.</p></section>
        </div>
      </div>
    </>
  );
}
