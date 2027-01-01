// Имитация Bot API: запоминает вызовы, умеет «падать».
import { createServer } from "node:http";
let calls = [];
let down = false;
createServer(async (req, res) => {
  let body = "";
  for await (const c of req) body += c;
  const json = (o, s = 200) => res.writeHead(s, { "content-type": "application/json" }).end(JSON.stringify(o));
  if (req.url === "/_calls") return json(calls);
  if (req.url.startsWith("/_down")) return (down = req.url.endsWith("1")), json({ down });
  if (!req.url.startsWith("/bot")) return json({});
  if (down) return json({ ok: false, description: "Bad Gateway" }, 502);
  calls.push({ method: req.url.split("/").pop(), ...JSON.parse(body || "{}") });
  json({ ok: true, result: {} });
}).listen(3199);
