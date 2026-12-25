#!/bin/sh
# Ежедневная копия базы: проверяется на читаемость, старые удаляются только после успешной новой.
set -u
while true; do
    file="/backups/colizeum_$(date +%Y-%m-%d_%H%M%S).dump"
    if pg_dump --format=custom --no-owner --file="$file.part" && pg_restore --list "$file.part" >/dev/null; then
        mv "$file.part" "$file"
        echo "Копия создана: $file"
        find /backups -name 'colizeum_*.dump' -mtime +"${BACKUP_KEEP_DAYS:-30}" -delete
        sleep 86400
    else
        rm -f "$file.part"
        echo "ОШИБКА: копия не создана, повтор через 10 минут" >&2
        sleep 600
    fi
done
