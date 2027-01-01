import type { NextConfig } from "next";

const config: NextConfig = {
  // Самодостаточная сборка для своего сервера. Vercel собирает по-своему.
  ...(process.env.VERCEL ? {} : { output: "standalone" as const, outputFileTracingRoot: import.meta.dirname, turbopack: { root: import.meta.dirname } }),
  outputFileTracingIncludes: { "/*": ["./drizzle/**/*"] },
  // Отдельным пакетом, чтобы им пользовался и scripts/set-admin.mjs внутри Docker.
  serverExternalPackages: ["postgres"],
  outputFileTracingExcludes: { "/*": ["./test-results/**/*", "./tests/**/*", "./docs/**/*"] },
  poweredByHeader: false,
  images: {
    formats: ["image/avif", "image/webp"],
    localPatterns: [{ pathname: "/photos/**" }, { pathname: "/media/**" }],
    deviceSizes: [420, 640, 828, 1080, 1440, 1920, 2560],
    minimumCacheTTL: 60 * 60 * 24 * 30,
    qualities: [60, 75],
  },
  experimental: { serverActions: { bodySizeLimit: "5mb" }, proxyClientMaxBodySize: "5mb" },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};
export default config;
