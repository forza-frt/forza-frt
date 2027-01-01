import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/site";

export const dynamic = "force-dynamic";
export default function sitemap(): MetadataRoute.Sitemap {
  return ["", "/menu", "/delivery", "/booking", "/gallery", "/contacts", "/privacy"].map((p) => ({ url: SITE_URL + p, changeFrequency: p === "/menu" ? "daily" : "weekly", priority: p === "" ? 1 : p === "/privacy" ? 0.2 : 0.8 }));
}
