import postgres from "postgres";
const url = process.env.DATABASE_URL;
if (!/test/.test(new URL(url).pathname)) throw new Error("Имя тестовой базы должно содержать «test»");
const sql = postgres(url, { onnotice: () => {} });
await sql`drop schema if exists public cascade`;
await sql`drop schema if exists drizzle cascade`;
await sql`create schema public`;
await sql.end();
