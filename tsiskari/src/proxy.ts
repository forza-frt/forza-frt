import { NextResponse, type NextRequest } from "next/server";

/** CSP с одноразовым nonce: посторонний скрипт на странице не выполнится. */
export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const nonce = btoa(crypto.randomUUID());
  const dev = process.env.NODE_ENV === "development";
  const csp = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' blob: data:",
    "font-src 'self'",
    "connect-src 'self'" + (dev ? " ws:" : ""),
    "frame-src https://yandex.ru",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
  const headers = new Headers(request.headers);
  headers.set("x-nonce", nonce);
  headers.set("x-pathname", pathname);
  headers.set("content-security-policy", csp);

  // Быстрый отсев; настоящая проверка сеанса выполняется на сервере в каждой странице и действии.
  if (pathname.startsWith("/admin") && pathname !== "/admin/login" && !request.cookies.has("tsiskari_admin"))
    return NextResponse.redirect(new URL("/admin/login", request.url));

  const res = NextResponse.next({ request: { headers } });
  res.headers.set("content-security-policy", csp);
  if (pathname.startsWith("/admin")) {
    res.headers.set("cache-control", "no-store");
    res.headers.set("x-robots-tag", "noindex, nofollow");
  }
  return res;
}

export const config = { matcher: ["/((?!api|_next/static|_next/image|photos|media|favicon.ico|icon|apple-icon|robots.txt|sitemap.xml).*)"] };
