"use client";
export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <div className="shell grid min-h-[80svh] content-center justify-items-start pt-28 pb-20">
      <h1 className="t-1 text-burgundy">Страница не открылась</h1>
      <p className="mt-4 text-lg">Сбой на нашей стороне. Корзина сохранена, попробуйте ещё раз.</p>
      <button type="button" onClick={reset} className="btn btn-wine mt-8">Обновить страницу</button>
    </div>
  );
}
