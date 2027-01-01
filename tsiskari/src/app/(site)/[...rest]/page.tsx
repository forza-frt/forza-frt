import { notFound } from "next/navigation";
/** Любой неизвестный адрес показывает 404 с шапкой и подвалом сайта. */
export default function Rest() {
  notFound();
}
