import "server-only";
import { cache } from "react";
import { DEFAULT_SETTINGS, type SiteSettings } from "@/lib/domain";
import { db, settings } from "./db";

export const getSettings = cache(async (): Promise<SiteSettings> => {
  const [row] = await db.select().from(settings).limit(1);
  return { ...DEFAULT_SETTINGS, ...row?.data };
});

export async function saveSettings(patch: Partial<SiteSettings>) {
  const data = { ...(await getSettings()), ...patch };
  await db.insert(settings).values({ id: 1, data }).onConflictDoUpdate({ target: settings.id, set: { data } });
}
