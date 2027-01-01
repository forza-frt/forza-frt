// Запуск собранного сайта без Docker: npm run build && npm start
import { cp } from "node:fs/promises";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const app = path.join(root, ".next/standalone");
await cp(path.join(root, "public"), path.join(app, "public"), { recursive: true });
await cp(path.join(root, ".next/static"), path.join(app, ".next/static"), { recursive: true });
process.env.HOSTNAME ??= "0.0.0.0";
await import(path.join(app, "server.js"));
