import "server-only";

/** Токен живёт только в переменных окружения сервера и никогда не попадает в ответы и логи. */
export const telegramConfig = () => ({
  token: process.env.TELEGRAM_BOT_TOKEN ?? "",
  chatId: process.env.TELEGRAM_CHAT_ID ?? "",
  secret: process.env.TELEGRAM_WEBHOOK_SECRET ?? "",
  /** Можно указать собственный прокси или локальный Bot API, если api.telegram.org недоступен с сервера. */
  base: (process.env.TELEGRAM_API_BASE || "https://api.telegram.org").replace(/\/$/, ""),
  /** Кому разрешены кнопки; пусто — всем участникам указанного чата. */
  allowedUsers: (process.env.TELEGRAM_ALLOWED_USER_IDS ?? "").split(",").map((s) => s.trim()).filter(Boolean),
});
export const telegramReady = () => {
  const c = telegramConfig();
  return Boolean(c.token && c.chatId);
};

export async function callTelegram<T = unknown>(method: string, body: object): Promise<T> {
  const { token, base } = telegramConfig();
  let res: Response;
  try {
    res = await fetch(`${base}/bot${token}/${method}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(10_000),
    });
  } catch (e) {
    // Текст сетевой ошибки может содержать URL с токеном — наружу отдаём только причину.
    throw new Error(`Нет связи с Telegram (${e instanceof Error ? e.name : "ошибка"})`);
  }
  const json = (await res.json().catch(() => null)) as { ok: boolean; result: T; description?: string } | null;
  if (!json?.ok) throw new Error(`Telegram: ${json?.description ?? `HTTP ${res.status}`}`);
  return json.result;
}
