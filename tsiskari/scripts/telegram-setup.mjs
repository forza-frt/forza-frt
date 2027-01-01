// Проверяет бота, подсказывает chat_id и включает кнопки управления заказами.
// Запуск: npm run telegram:setup
const { TELEGRAM_BOT_TOKEN: token, TELEGRAM_CHAT_ID: chat, TELEGRAM_WEBHOOK_SECRET: secret, SITE_URL: site } = process.env;
const base = (process.env.TELEGRAM_API_BASE || "https://api.telegram.org").replace(/\/$/, "");
if (!token) {
  console.error("Нет TELEGRAM_BOT_TOKEN. Создайте бота у @BotFather и добавьте токен в .env");
  process.exit(1);
}
const call = async (method, body = {}) => {
  const r = await fetch(`${base}/bot${token}/${method}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json();
  if (!j.ok) throw new Error(`${method}: ${j.description}`);
  return j.result;
};

try {
  const me = await call("getMe");
  console.log(`Бот: @${me.username}`);
  if (!chat) {
    await call("deleteWebhook");
    const seen = new Map();
    for (const u of await call("getUpdates")) {
      const c = (u.message ?? u.my_chat_member ?? u.channel_post)?.chat;
      if (c) seen.set(c.id, c.title ?? c.first_name ?? c.username);
    }
    if (!seen.size) console.log("Напишите боту любое сообщение (или добавьте его в группу и напишите /start там), затем запустите команду снова.");
    for (const [id, title] of seen) console.log(`TELEGRAM_CHAT_ID=${id}   # ${title}`);
    process.exit(0);
  }
  await call("sendMessage", { chat_id: chat, text: "ЦИСКАРИ: уведомления подключены." });
  console.log("Тестовое сообщение отправлено.");
  if (secret && site?.startsWith("https://")) {
    await call("setWebhook", { url: `${site.replace(/\/$/, "")}/api/telegram/webhook`, secret_token: secret, allowed_updates: ["callback_query"], drop_pending_updates: true });
    console.log("Кнопки управления заказами включены.");
  } else console.log("Кнопки под сообщениями выключены: для них нужны TELEGRAM_WEBHOOK_SECRET и SITE_URL с https.");
} catch (e) {
  console.error("Ошибка:", e.message);
  process.exit(1);
}
