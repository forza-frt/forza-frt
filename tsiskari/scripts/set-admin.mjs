// Создать администратора или сбросить пароль: npm run admin:set -- <логин> <пароль>
import postgres from "postgres";
import { hashPassword } from "./password.mjs";

const [login, password] = process.argv.slice(2);
if (!login || !password || password.length < 10) {
  console.error("Использование: npm run admin:set -- <логин> <пароль не короче 10 символов>");
  process.exit(1);
}
const sql = postgres(process.env.DATABASE_URL);
const hash = await hashPassword(password);
const name = login.trim().toLowerCase();
await sql.begin(async (tx) => {
  const [a] = await tx`insert into admins (login, password_hash) values (${name}, ${hash}) on conflict (login) do update set password_hash = excluded.password_hash returning id`;
  await tx`delete from sessions where admin_id = ${a.id}`;
});
await sql.end();
console.log(`Готово: администратор «${name}», прежние сеансы завершены`);
