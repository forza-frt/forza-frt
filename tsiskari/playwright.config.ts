import { defineConfig, devices } from "@playwright/test";

// Нужна отдельная пустая база: перед запуском она полностью очищается.
const db = process.env.TEST_DATABASE_URL ?? "postgres://tsiskari:tsiskari@localhost:5432/tsiskari_test";
process.env.TEST_DATABASE_URL = db;
export default defineConfig({
  testDir: "tests/e2e",
  workers: 1,
  timeout: 40_000,
  use: { actionTimeout: 8000, baseURL: "http://localhost:3100", locale: "ru-RU", timezoneId: "Asia/Vladivostok" },
  projects: [{ name: "site", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    { command: "node tests/e2e/telegram-mock.mjs", port: 3199 },
    {
      command: "node tests/e2e/reset-db.mjs && node scripts/start.mjs",
      url: "http://localhost:3100/api/health",
      env: { PORT: "3100", SITE_URL: "http://localhost:3100", DATABASE_URL: db, ADMIN_LOGIN: "owner", ADMIN_PASSWORD: "test-password-1", TELEGRAM_BOT_TOKEN: "1:test", TELEGRAM_CHAT_ID: "-100500", TELEGRAM_WEBHOOK_SECRET: "hook-secret", TELEGRAM_API_BASE: "http://localhost:3199", UPLOAD_DIR: "./test-results/uploads" },
    },
  ],
});
