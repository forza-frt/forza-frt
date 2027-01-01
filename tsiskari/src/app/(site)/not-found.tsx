import Link from "next/link";
import { Mark } from "@/components/brand";

export default function NotFound() {
  return (
    <div className="shell grid min-h-[80svh] content-center justify-items-start pt-28 pb-20">
      <Mark className="h-20 w-auto text-gold" />
      <h1 className="t-1 mt-8 text-burgundy">Такой страницы нет</h1>
      <p className="mt-4 text-lg">Возможно, ссылка устарела. Меню и бронирование на месте.</p>
      <div className="mt-8 flex flex-wrap gap-3">
        <Link href="/menu" className="btn btn-wine">Открыть меню</Link>
        <Link href="/" className="btn btn-line text-wine">На главную</Link>
      </div>
    </div>
  );
}
