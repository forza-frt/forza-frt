import path from "node:path";
import { count, sql } from "drizzle-orm";
import { migrate } from "drizzle-orm/postgres-js/migrator";
import { DEFAULT_SETTINGS } from "../lib/domain";
import { admins, categories, db, settings } from "./db";
import { hashPassword } from "./password";
import { seedDemo } from "./seed-data";

async function waitForDb() {
  if (!process.env.DATABASE_URL && !process.env.POSTGRES_URL) throw new Error("Не задана переменная окружения DATABASE_URL");
  for (let i = 0; ; i++) {
    try {
      await db.execute(sql`select 1`);
      return;
    } catch (e) {
      if (i >= 15) throw e;
      await new Promise((r) => setTimeout(r, 1000)); // база в соседнем контейнере ещё поднимается
    }
  }
}

/**
 * Первый запуск: таблицы, администратор из переменных окружения и демо-меню. Повторные запуски ничего не меняют.
 * Всё идёт в одной транзакции под блокировкой: на Vercel стартуют сразу несколько копий сайта.
 */
export async function bootstrap() {
  await waitForDb();
  await db.transaction(async (tx) => {
    await tx.execute(sql`select pg_advisory_xact_lock(7205)`);
    await migrate(tx as unknown as typeof db, { migrationsFolder: path.join(process.cwd(), "drizzle") });

    const [{ n: adminCount }] = await tx.select({ n: count() }).from(admins);
    if (!adminCount) {
      const login = process.env.ADMIN_LOGIN?.trim().toLowerCase() || "admin";
      const password = process.env.ADMIN_PASSWORD;
      if (password && password.length >= 10) {
        await tx.insert(admins).values({ login, passwordHash: await hashPassword(password) });
        console.log(`Создан администратор «${login}»`);
      } else console.warn("Администратора нет: задайте ADMIN_PASSWORD (не короче 10 символов) и перезапустите приложение.");
    }

    await tx.insert(settings).values({ id: 1, data: DEFAULT_SETTINGS }).onConflictDoNothing();
    const [{ n: categoryCount }] = await tx.select({ n: count() }).from(categories);
    if (!categoryCount && process.env.SEED_DEMO !== "false") {
      await seedDemo(tx);
      console.log("Загружено демонстрационное меню");
    }
  });
}
