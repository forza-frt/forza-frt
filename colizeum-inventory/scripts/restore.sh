#!/usr/bin/env bash
# Восстановление базы: scripts/restore.sh backups/colizeum_....dump
set -euo pipefail
cd "$(dirname "$0")/.."
file="${1:?Укажите файл копии: scripts/restore.sh backups/имя.dump}"
[ -f "$file" ] || { echo "Файл не найден: $file" >&2; exit 1; }

echo "Текущая база будет ЗАМЕНЕНА данными из $file."
read -r -p "Введите ДА для продолжения: " answer
[ "$answer" = "ДА" ] || { echo "Отменено."; exit 1; }

docker compose exec -T db pg_restore --list < "$file" > /dev/null
docker compose stop bot
mkdir -p backups
safety="backups/before-restore_$(date +%Y-%m-%d_%H%M%S).dump"
docker compose exec -T db pg_dump -U colizeum --format=custom --no-owner colizeum > "$safety"
echo "Текущее состояние сохранено: $safety"
docker compose exec -T db dropdb -U colizeum --force colizeum
docker compose exec -T db createdb -U colizeum colizeum
docker compose exec -T db pg_restore -U colizeum --no-owner --exit-on-error -d colizeum < "$file"
docker compose start bot
echo "Готово. Проверка остатков:"
docker compose run --rm bot python -m app.cli check
