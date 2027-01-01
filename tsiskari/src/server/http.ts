import "server-only";
import { z } from "zod";
import { UserError } from "./errors";
import { rateLimit } from "./rate-limit";

/** IP берём из последнего звена X-Forwarded-For: его дописывает наш собственный прокси. */
export function clientIp(h: Headers) {
  return h.get("x-forwarded-for")?.split(",").pop()?.trim() || "local";
}

function assertSameOrigin(req: Request) {
  const origin = req.headers.get("origin");
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host");
  if (!origin || !host || new URL(origin).host !== host) throw new UserError("Запрос отклонён", 403);
}

type Limit = { name: string; max: number; seconds: number };

/** Общая обёртка публичных POST-запросов: источник, лимит, размер, ловушка для ботов, схема. */
export function publicPost<S extends z.ZodType>(schema: S, limit: Limit, run: (data: z.output<S>, req: Request) => Promise<unknown>) {
  return async (req: Request) => {
    try {
      assertSameOrigin(req);
      await rateLimit(`${limit.name}:${clientIp(req.headers)}`, limit.max, limit.seconds);
      const raw = await req.text();
      if (raw.length > 20_000) throw new UserError("Слишком большой запрос", 413);
      let body: unknown;
      try {
        body = JSON.parse(raw);
      } catch {
        throw new UserError("Некорректный запрос");
      }
      // Скрытое поле видят только боты. Успех не имитируем.
      if (body && typeof body === "object" && "website" in body && body.website) throw new UserError("Запрос отклонён", 400);
      const parsed = schema.safeParse(body);
      if (!parsed.success) {
        const fields: Record<string, string> = {};
        for (const i of parsed.error.issues) fields[i.path.join(".")] ??= i.message;
        return Response.json({ error: "Проверьте выделенные поля", fields }, { status: 422 });
      }
      return Response.json(await run(parsed.data, req));
    } catch (e) {
      return errorResponse(e);
    }
  };
}

export function errorResponse(e: unknown) {
  if (e instanceof UserError) return Response.json({ error: e.message, data: e.data }, { status: e.status });
  console.error(e);
  return Response.json({ error: "Не получилось сохранить: ошибка на сервере. Попробуйте ещё раз или позвоните нам." }, { status: 500 });
}
