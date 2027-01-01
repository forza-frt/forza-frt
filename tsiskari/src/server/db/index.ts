import { drizzle } from "drizzle-orm/postgres-js";
import postgres from "postgres";
import * as schema from "./schema";

// В dev-режиме модуль перезагружается: держим один пул на процесс.
const g = globalThis as unknown as { __pg?: ReturnType<typeof postgres> };

function client() {
  if (!g.__pg) {
    const raw = process.env.DATABASE_URL || process.env.POSTGRES_URL;
    if (!raw) throw new Error("Не задана переменная окружения DATABASE_URL");
    // Облачные базы дописывают в адрес параметры для других драйверов, сервер их не принимает. Нужен только sslmode.
    const url = new URL(raw);
    for (const k of [...url.searchParams.keys()]) if (k !== "sslmode") url.searchParams.delete(k);
    // На Vercel много короткоживущих копий сайта, а перед базой стоит пул без именованных запросов.
    const cloud = process.env.VERCEL ? { max: 3, idle_timeout: 20, prepare: false } : { max: 10 };
    g.__pg = postgres(url.href, { ...cloud, onnotice: () => {} });
  }
  return g.__pg;
}

const make = () => drizzle(client(), { schema });
type Db = ReturnType<typeof make>;
let instance: Db | undefined;

/** Подключение создаётся при первом запросе, поэтому сборка проходит без базы. */
export const db = new Proxy({} as Db, {
  get(_, prop) {
    instance ??= make();
    const value = Reflect.get(instance, prop, instance);
    return typeof value === "function" ? value.bind(instance) : value;
  },
});
export type Tx = Parameters<Parameters<Db["transaction"]>[0]>[0];
export * from "./schema";
