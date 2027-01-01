/** Общие типы и справочники. Файл безопасен для клиента: здесь нет секретов и доступа к БД. */

export const ORDER_STATUSES = ["new", "accepted", "cooking", "ready", "courier", "done", "cancelled"] as const;
export type OrderStatus = (typeof ORDER_STATUSES)[number];
export const ORDER_STATUS_LABEL: Record<OrderStatus, string> = {
  new: "Новый",
  accepted: "Принят",
  cooking: "Готовится",
  ready: "Готов к выдаче",
  courier: "Передан курьеру",
  done: "Выполнен",
  cancelled: "Отменён",
};

export type OrderType = "delivery" | "pickup";
export const ORDER_TYPE_LABEL: Record<OrderType, string> = { delivery: "Доставка", pickup: "Самовывоз" };

/** Путь заказа. Самовывоз не проходит через курьера. */
export const ORDER_FLOW: Record<OrderType, OrderStatus[]> = {
  delivery: ["new", "accepted", "cooking", "ready", "courier", "done"],
  pickup: ["new", "accepted", "cooking", "ready", "done"],
};
export const isFinal = (s: OrderStatus) => s === "done" || s === "cancelled";

export function canMoveOrder(type: OrderType, from: OrderStatus, to: OrderStatus) {
  if (isFinal(from) || from === to) return false;
  return to === "cancelled" || ORDER_FLOW[type].includes(to);
}
export function nextStatus(type: OrderType, from: OrderStatus): OrderStatus | null {
  const flow = ORDER_FLOW[type];
  const i = flow.indexOf(from);
  return i >= 0 && i < flow.length - 1 ? flow[i + 1] : null;
}

export const BOOKING_STATUSES = ["new", "confirmed", "declined", "cancelled"] as const;
export type BookingStatus = (typeof BOOKING_STATUSES)[number];
export const BOOKING_STATUS_LABEL: Record<BookingStatus, string> = {
  new: "Новая заявка",
  confirmed: "Подтверждена",
  declined: "Отклонена",
  cancelled: "Отменена",
};
export function canMoveBooking(from: BookingStatus, to: BookingStatus) {
  if (from === "new") return to !== "new";
  return from === "confirmed" && to === "cancelled";
}

export const GALLERY_CATEGORIES = ["interior", "dishes", "atmosphere", "events"] as const;
export type GalleryCategory = (typeof GALLERY_CATEGORIES)[number];
export const GALLERY_LABEL: Record<GalleryCategory, string> = {
  interior: "Интерьер",
  dishes: "Блюда",
  atmosphere: "Атмосфера",
  events: "Гости и мероприятия",
};

export const PAYMENT_LABEL: Record<string, string> = {
  cash: "Наличными при получении",
  card: "Картой при получении",
};

export type Address = {
  street: string;
  house: string;
  building: string;
  entrance: string;
  floor: string;
  apartment: string;
  intercom: string;
};
export function formatAddress(a: Address) {
  return [
    `${a.street}, д. ${a.house}`,
    a.building && `корп. ${a.building}`,
    a.entrance && `подъезд ${a.entrance}`,
    a.floor && `этаж ${a.floor}`,
    a.apartment && `кв. ${a.apartment}`,
    a.intercom && `домофон ${a.intercom}`,
  ]
    .filter(Boolean)
    .join(", ");
}

/** Часы на день недели; null — выходной. close <= open означает закрытие после полуночи. */
export type DayHours = { open: string; close: string } | null;

export type SiteSettings = {
  /** Пока включён, сайт честно помечает демо-данные и закрыт от поисковиков. */
  demoMode: boolean;
  phone: string;
  address: string;
  /** Понедельник — первый. */
  hours: DayHours[];
  telegramUrl: string;
  vkUrl: string;
  whatsappUrl: string;
  instagramUrl: string;
  latitude: number | null;
  longitude: number | null;

  deliveryEnabled: boolean;
  pickupEnabled: boolean;
  deliveryArea: string;
  minOrder: number;
  deliveryFee: number;
  /** null — бесплатной доставки нет. */
  freeDeliveryFrom: number | null;
  prepMinutes: number;
  deliveryMinutes: number;
  orderDaysAhead: number;

  bookingEnabled: boolean;
  seats: number;
  maxGuests: number;
  bookingDuration: number;
  bookingStep: number;
  bookingDaysAhead: number;
  lastBookingBeforeClose: number;

  legalName: string;
  legalInn: string;
  legalAddress: string;
  legalEmail: string;
};

export const DEFAULT_SETTINGS: SiteSettings = {
  demoMode: true,
  phone: "",
  address: "",
  hours: Array.from({ length: 7 }, () => ({ open: "11:00", close: "23:00" })),
  telegramUrl: "",
  vkUrl: "",
  whatsappUrl: "",
  instagramUrl: "",
  latitude: null,
  longitude: null,
  deliveryEnabled: true,
  pickupEnabled: true,
  deliveryArea: "Химки",
  minOrder: 1500,
  deliveryFee: 250,
  freeDeliveryFrom: 3500,
  prepMinutes: 40,
  deliveryMinutes: 40,
  orderDaysAhead: 3,
  bookingEnabled: true,
  seats: 48,
  maxGuests: 20,
  bookingDuration: 120,
  bookingStep: 30,
  bookingDaysAhead: 30,
  lastBookingBeforeClose: 60,
  legalName: "",
  legalInn: "",
  legalAddress: "",
  legalEmail: "",
};

export type CatalogDish = {
  id: number;
  categoryId: number;
  name: string;
  description: string;
  composition: string;
  portion: string;
  price: number;
  image: string | null;
  popular: boolean;
  isDemo: boolean;
};
export type CatalogCategory = { id: number; slug: string; name: string };

export type Quote = {
  lines: { dishId: number; name: string; price: number; quantity: number; image: string | null; isDemo: boolean }[];
  /** Позиции, которые были в корзине, но больше не продаются. */
  missing: number[];
  subtotal: number;
  discount: number;
  deliveryFee: number;
  total: number;
  promo: { code: string; ok: boolean; message: string } | null;
  /** Сколько не хватает до минимальной суммы доставки. */
  shortBy: number;
  freeDeliveryLeft: number | null;
};
