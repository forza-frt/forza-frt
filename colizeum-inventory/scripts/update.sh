#!/usr/bin/env bash
# Обновление: копия базы → новый код → пересборка. Миграции применяет сам бот при старте.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p backups
file="backups/before-update_$(date +%Y-%m-%d_%H%M%S).dump"
docker compose exec -T db pg_dump -U colizeum --format=custom --no-owner colizeum > "$file"
echo "Копия перед обновлением: $file"
git pull --ff-only
docker compose up -d --build
docker compose ps
