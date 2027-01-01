import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/site";
import { getSettings } from "@/server/settings";

export const dynamic = "force-dynamic";
export default async function robots(): Promise<MetadataRoute.Robots> {
  const { demoMode } = await getSettings();
  return {
    rules: demoMode ? { userAgent: "*", disallow: "/" } : { userAgent: "*", allow: "/", disallow: ["/admin", "/api/", "/checkout", "/order/", "/booking/"] },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
