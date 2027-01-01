import type { Metadata, Viewport } from "next";
import { SITE_URL } from "@/lib/site";
import { getSettings } from "@/server/settings";
import "./globals.css";

// Меню, цены и настройки меняются из панели и должны быть видны сразу.
export const dynamic = "force-dynamic";

const title = "ЦИСКАРИ — грузинское кафе в Химках";
const description = "Грузинская кухня в Химках: хинкали, хачапури, блюда на мангале. Забронируйте столик, закажите доставку или самовывоз.";

export async function generateMetadata(): Promise<Metadata> {
  const { demoMode } = await getSettings();
  return {
    metadataBase: new URL(SITE_URL),
    title: { default: title, template: "%s — ЦИСКАРИ, Химки" },
    description,
    applicationName: "ЦИСКАРИ",
    openGraph: { type: "website", locale: "ru_RU", siteName: "ЦИСКАРИ", title, description, images: [{ url: "/photos/og.jpg", width: 1200, height: 630, alt: "Грузинское застолье" }] },
    twitter: { card: "summary_large_image" },
    // В демо-режиме закрыт от поисковиков, чтобы примерные цены не попали в выдачу.
    robots: demoMode ? { index: false, follow: false } : undefined,
    formatDetection: { telephone: false },
  };
}
export const viewport: Viewport = { themeColor: "#481B26", viewportFit: "cover" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru" data-scroll-behavior="smooth">
      <body>
        <noscript>
          <style>{"[data-reveal]{opacity:1!important;transform:none!important}"}</style>
        </noscript>
        {children}
      </body>
    </html>
  );
}
