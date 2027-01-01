import { CartDrawer } from "@/components/cart/drawer";
import { MotionRoot } from "@/components/motion";
import { Footer } from "@/components/site/footer";
import { Header, MobileBar } from "@/components/site/header";
import { prettyPhone } from "@/lib/format";
import { getSettings } from "@/server/settings";

export default async function SiteLayout({ children }: { children: React.ReactNode }) {
  const s = await getSettings();
  return (
    <MotionRoot>
      <a href="#main" className="fixed top-2 left-2 z-50 -translate-y-20 bg-gold px-4 py-2 text-charcoal focus:translate-y-0">К содержанию</a>
      <Header phone={prettyPhone(s.phone)} phoneHref={s.phone && `tel:${s.phone}`} demo={s.demoMode} />
      <main id="main">{children}</main>
      <Footer s={s} />
      <MobileBar />
      <CartDrawer terms={{ minOrder: s.minOrder, deliveryEnabled: s.deliveryEnabled, freeDeliveryFrom: s.freeDeliveryFrom }} />
    </MotionRoot>
  );
}
