import "server-only";
import { createHash, randomBytes } from "node:crypto";
import { and, eq, gt, sql } from "drizzle-orm";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";
import { SITE_URL } from "@/lib/site";
import { admins, db, sessions } from "./db";
import { hashPassword, verifyPassword } from "./password";

export const SESSION_COOKIE = "tsiskari_admin";
const DAYS = 14;
const hash = (t: string) => createHash("sha256").update(t).digest("hex");
const cookieOptions = () => ({
  httpOnly: true,
  sameSite: "lax" as const,
  // На https cookie не уйдёт по открытому каналу; локально по http вход тоже работает.
  secure: SITE_URL.startsWith("https://"),
  path: "/",
});

export const currentAdmin = cache(async () => {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return null;
  const [row] = await db
    .select({ id: admins.id, login: admins.login })
    .from(sessions)
    .innerJoin(admins, eq(admins.id, sessions.adminId))
    .where(and(eq(sessions.tokenHash, hash(token)), gt(sessions.expiresAt, sql`now()`)));
  return row ?? null;
});

/** Вызывается на каждой странице и в каждом действии панели: одной проверки на входе недостаточно. */
export async function requireAdmin() {
  const admin = await currentAdmin();
  if (!admin) redirect("/admin/login");
  return admin;
}

// Сравнение выполняется и для несуществующего логина, чтобы по времени ответа нельзя было подобрать имя.
const DUMMY = hashPassword("dummy-password-for-timing");

export async function login(loginName: string, password: string) {
  const [admin] = await db.select().from(admins).where(eq(admins.login, loginName.toLowerCase()));
  const ok = await verifyPassword(password, admin?.passwordHash ?? (await DUMMY));
  if (!admin || !ok) return false;
  const token = randomBytes(32).toString("base64url");
  const expiresAt = new Date(Date.now() + DAYS * 86_400_000);
  await db.insert(sessions).values({ tokenHash: hash(token), adminId: admin.id, expiresAt });
  (await cookies()).set(SESSION_COOKIE, token, { ...cookieOptions(), expires: expiresAt });
  return true;
}

export async function logout() {
  const jar = await cookies();
  const token = jar.get(SESSION_COOKIE)?.value;
  if (token) await db.delete(sessions).where(eq(sessions.tokenHash, hash(token)));
  jar.delete(SESSION_COOKIE);
}

/** Меняет пароль и завершает все остальные сеансы. */
export async function changePassword(adminId: number, current: string, next: string) {
  const [admin] = await db.select().from(admins).where(eq(admins.id, adminId));
  if (!admin || !(await verifyPassword(current, admin.passwordHash))) return false;
  await db.update(admins).set({ passwordHash: await hashPassword(next) }).where(eq(admins.id, adminId));
  await db.delete(sessions).where(eq(sessions.adminId, adminId));
  return login(admin.login, next);
}
