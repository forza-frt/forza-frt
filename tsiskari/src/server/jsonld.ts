import "server-only";
import type { SiteSettings } from "@/lib/domain";
import { SITE_URL } from "@/lib/site";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

/** Только подтверждённые данные: пустые поля в разметку не попадают. */
export function restaurantJsonLd(s: SiteSettings) {
  const data = {
    "@context": "https://schema.org",
    "@type": "Restaurant",
    "@id": `${SITE_URL}/#restaurant`,
    name: "ЦИСКАРИ",
    alternateName: "TSISKARI",
    url: SITE_URL,
    image: `${SITE_URL}/photos/og.jpg`,
    servesCuisine: ["Грузинская", "Georgian"],
    hasMenu: `${SITE_URL}/menu`,
    acceptsReservations: s.bookingEnabled ? `${SITE_URL}/booking` : false,
    areaServed: { "@type": "City", name: "Химки" },
    currenciesAccepted: "RUB",
    ...(s.phone && { telephone: s.phone }),
    address: { "@type": "PostalAddress", addressCountry: "RU", addressRegion: "Московская область", addressLocality: "Химки", ...(s.address && { streetAddress: s.address }) },
    ...(s.latitude !== null && s.longitude !== null && { geo: { "@type": "GeoCoordinates", latitude: s.latitude, longitude: s.longitude } }),
    ...(!s.demoMode && {
      openingHoursSpecification: s.hours.flatMap((h, i) => (h ? [{ "@type": "OpeningHoursSpecification", dayOfWeek: `https://schema.org/${DAYS[i]}`, opens: h.open, closes: h.close }] : [])),
    }),
    sameAs: [s.telegramUrl, s.vkUrl, s.instagramUrl].filter(Boolean),
  };
  return JSON.stringify(data).replace(/</g, "\\u003c");
}
