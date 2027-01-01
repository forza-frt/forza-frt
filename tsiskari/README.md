# ЦИСКАРИ: сайт грузинского кафе в Химках

Сайт с меню, доставкой, самовывозом, бронированием и галереей. У кафе есть своя панель управления `/admin` и уведомления в Telegram.

- [Инструкция для владельца](docs/OWNER.md): как работать в панели и что заполнить перед открытием
- [Публикация на Vercel](docs/VERCEL.md)
- [Свой сервер](docs/SETUP.md): установка, домен, Telegram, копии базы, онлайн-оплата

## Запуск через Docker

```bash
cp .env.example .env      # заполните SITE_URL, POSTGRES_PASSWORD, ADMIN_PASSWORD
docker compose up -d --build
```

Поднимутся база, сайт и Caddy с HTTPS. Чтобы попробовать у себя на компьютере, укажите `SITE_URL=http://localhost`.

## Запуск без Docker

Нужны Node.js 22 и PostgreSQL 14 или новее.

```bash
cp .env.example .env      # заполните DATABASE_URL и ADMIN_PASSWORD
npm ci
npm run dev               # разработка, http://localhost:3000
npm run build && npm start   # рабочий режим
```

Таблицы, первый администратор и демо-меню создаются при первом запуске.

## Команды

| Команда | Что делает |
|---|---|
| `npm run typecheck` | проверка типов |
| `npm test` | модульные тесты |
| `npm run test:e2e` | сквозные тесты в браузере. Нужны `npm run build`, база `tsiskari_test` и Chromium для Playwright |
| `npm run admin:set -- логин пароль` | создать администратора или сбросить пароль |
| `npm run telegram:setup` | проверить бота, узнать ID чата, включить кнопки |
| `npm run db:generate` | создать миграцию после правки `src/server/db/schema.ts` |

## Устройство

Next.js, TypeScript, Tailwind CSS, Motion, PostgreSQL, Drizzle. Платных сервисов нет.

- `src/app/(site)`: страницы для гостей
- `src/app/admin`: панель
- `src/app/api`: заказы, брони, расчёт корзины, вебхук Telegram
- `src/server`: база, цены, заказы, авторизация, Telegram
- `src/components`: интерфейс
- `public/photos`: временные фото со свободными лицензиями, авторы указаны на `/photo-credits`
