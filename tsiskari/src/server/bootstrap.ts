import path from "node:path";
import { count, sql } from "drizzle-orm";
import { migrate } from "drizzle-orm/postgres-js/migrator";
import { admins, categories, db, settings } from "./db";
import { DEFAULT_SETTINGS } from "../lib/domain";
import { hashPassword } from "./password";
import { seedDemo } from "./seed-data";

/** Первый запуск: миграции, администратор из переменных окружения и демо-меню. Повторные запуски ничего не меняют. */
export async function bootstrap() {
  for (let i = 0; ; i++) {
    try {
      await db.execute(sql`select 1`);
      break;
    } catch (e) {
      if (i >= 15) throw e;
      await new Promise((r) => setTimeout(r, 1000)); // база в соседнем контейнере ещё поднимается
    }
  }
  await migrate(db, { migrationsFolder: path.join(process.cwd(), "drizzle") });

  const login = process.env.ADMIN_LOGIN?.trim().toLowerCase();
  const password = process.env.ADMIN_PASSWORD;
  const [{ n: adminCount }] = await db.select({ n: count() }).from(admins);
  if (!adminCount) {
    if (login && password && password.length >= 10) {
      await db.insert(admins).values({ login, passwordHash: await hashPassword(password) }).onConflictDoNothing();
      console.log(`Создан администратор «${login}»`);
    } else console.warn("Администратора нет: задайте ADMIN_LOGIN и ADMIN_PASSWORD (не короче 10 символов) и перезапустите приложение.");
  }

  await db.insert(settings).values({ id: 1, data: DEFAULT_SETTINGS }).onConflictDoNothing();
  const [{ n: categoryCount }] = await db.select({ n: count() }).from(categories);
  if (!categoryCount && process.env.SEED_DEMO !== "false") {
    await seedDemo(db);
    console.log("Загружено демонстрационное меню");
  }
}
