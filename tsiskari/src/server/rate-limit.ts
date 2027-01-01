import "server-only";
import { sql } from "drizzle-orm";
import { db, rateLimits } from "./db";
import { UserError } from "./errors";

/** Счётчик в Postgres: общий для всех процессов и переживает перезапуск. */
export async function rateLimit(key: string, max: number, seconds: number) {
  const resetAt = sql`now() + make_interval(secs => ${seconds})`;
  const [row] = await db
    .insert(rateLimits)
    .values({ key, count: 1, resetAt })
    .onConflictDoUpdate({
      target: rateLimits.key,
      set: {
        count: sql`case when ${rateLimits.resetAt} < now() then 1 else ${rateLimits.count} + 1 end`,
        resetAt: sql`case when ${rateLimits.resetAt} < now() then ${resetAt} else ${rateLimits.resetAt} end`,
      },
    })
    .returning();
  if (row.count > max) throw new UserError("Слишком много попыток. Подождите немного и попробуйте снова.", 429);
}
