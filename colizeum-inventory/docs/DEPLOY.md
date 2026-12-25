# Развёртывание

Подойдёт VPS с Ubuntu 22.04/24.04 или Debian 12/13: 1 vCPU, 1–2 ГБ памяти, 15 ГБ диска. При 1 ГБ добавьте swap (шаг 2).
Публичный IP, домен и открытые порты не нужны: бот сам обращается к Telegram.

## 1. Бот в Telegram

1. Откройте [@BotFather](https://t.me/BotFather) → `/newbot` → задайте имя и username. Сохраните токен.
2. Если бот будет в группе клуба: `/setprivacy` → выберите бота → **Disable**. Иначе он не увидит сообщения группы.
3. Узнайте свой Telegram ID. Если не знаете, запустите бота с пустым `ADMIN_IDS` и напишите ему: он ответит вашим ID.

Токен даёт полный доступ к боту. Если он попал к посторонним — `/revoke` в BotFather и замена в `.env`.

## 2. Сервер

```bash
curl -fsSL https://get.docker.com | sh

# только при 1 ГБ памяти
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
```

Проверьте доступность Telegram: `curl -I https://api.telegram.org`. Если ответа нет, выберите VPS в другой стране или
укажите `TELEGRAM_PROXY`.

## 3. Установка

```bash
git clone АДРЕС_РЕПОЗИТОРИЯ && cd ПАПКА/colizeum-inventory
cp .env.example .env && chmod 600 .env
openssl rand -hex 24        # это значение — в POSTGRES_PASSWORD
nano .env                   # BOT_TOKEN, ADMIN_IDS, POSTGRES_PASSWORD, TIMEZONE
docker compose up -d --build
docker compose logs -f bot
```

После строки «Бот запущен» напишите боту `/start`. Таблицы создаются автоматически. Пароль базы нельзя просто сменить в
`.env` после первого запуска: он уже записан в базе.

Запущенной должна быть **одна** копия бота на токен.

## PostgreSQL

В Docker Compose база поднимается сама и недоступна снаружи. Чтобы использовать свой сервер PostgreSQL 14+:

```bash
sudo -u postgres createuser --pwprompt colizeum
sudo -u postgres createdb --owner=colizeum colizeum
```

Укажите `DATABASE_URL=postgresql+asyncpg://colizeum:ПАРОЛЬ@ХОСТ:5432/colizeum` в `.env` и запускайте без Docker:
`pip install -r requirements.txt && alembic upgrade head && python -m app`.

## Резервные копии

- **Автоматически**: сервис `backup` раз в сутки кладёт проверенную копию в `backups/`, хранит `BACKUP_KEEP_DAYS` дней.
- **Из бота**: Настройки → 💾 Резервная копия — файл придёт в чат.
- **Вне сервера**: копии на том же диске не спасут при его потере. Раз в неделю скачивайте файл из бота или
  `scp root@СЕРВЕР:.../backups/ИМЯ.dump .`

### Восстановление

```bash
scripts/restore.sh backups/colizeum_2026-01-01_030000.dump
```

Скрипт спросит подтверждение, сохранит текущее состояние в `backups/before-restore_…`, заменит базу и сверит остатки с
журналом. На новом сервере сначала выполните шаги 2–3, затем восстановление.

## Обновление

```bash
scripts/update.sh
```

Сначала создаётся копия, затем загружается код и пересобирается бот; миграции применяются при старте. Откат: вернуть
предыдущую версию кода через git и восстановить копию `before-update_…`.

## Если что-то не так

| Признак | Что делать |
|---|---|
| Бот молчит | `docker compose ps`, `docker compose logs --tail=100 bot` |
| «Telegram не принял BOT_TOKEN» | Ошибка в токене |
| «Нет связи с Telegram» | Сеть сервера; `TELEGRAM_PROXY` |
| `Conflict: terminated by other getUpdates` | Запущены две копии бота с одним токеном |
| Нет доступа у администратора | ID в `ADMIN_IDS`, затем `docker compose up -d` |
| Бот не видит сообщения группы | Privacy mode → Disable, удалить бота из группы и добавить снова |
| Сомнения в остатках | `docker compose exec bot python -m app.cli check` |

## Расходы в месяц

| Статья | Стоимость |
|---|---|
| VPS 1 vCPU / 1–2 ГБ | ориентировочно 300–700 ₽ — сверьте с тарифами провайдера |
| Telegram, OCR, PostgreSQL, отчёты | 0 ₽ |
