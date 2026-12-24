#!/usr/bin/env python3
"""docs/LEVEL_VALIDATION_REPORT.md from build/v*.json (written by tests/validate_levels.gd)."""
import glob, json, os
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = [r for f in sorted(glob.glob(root + "/build/v[0-3].json")) for r in json.load(open(f))]
order = ["garden", "ice", "space", "daily"]
rows.sort(key=lambda r: (order.index(r["world"]), r["id"]))
bad = [r for r in rows if r["errors"]]
o = ["# Отчёт о валидации уровней", "",
 "Файл создаётся автоматически: `tests/run_all.sh` → `tools/make_report.py`. Руками не править.", "",
 f"**Проверено: {len(rows)} уровней (основных {sum(r['world']!='daily' for r in rows)}, ежедневных {sum(r['world']=='daily' for r in rows)}). Ошибок: {len(bad)}.**", "",
 "Для каждого уровня проверено:", "",
 "- структура: поле замкнуто, объекты не пересекаются и не стоят в стенах, у каждой двери есть кнопка;",
 "- число блоков каждого цвета равно числу целей; все цели и кнопки достижимы;",
 "- эталонное решение проигрывается в игровом движке без недопустимых ходов и использует все механики уровня;",
 "- A* в игре (`LevelSolver.gd`) находит решение, и его длина равна оптимуму, который отдельно посчитала программа на C++ (`tools/level_forge.cpp`, полный перебор состояний);",
 "- ни один блок не начинает в мёртвой клетке.", "",
 "«Состояний» — сколько позиций раскрыл решатель, косвенный показатель сложности.", ""]
for w, t in zip(order, ["Мир 1 — Garden", "Мир 2 — Ice", "Мир 3 — Space", "Ежедневные"]):
    o += [f"## {t}", "", "| № | Название | Оптимум, ходов | Толчков | Состояний | Время, мс | Итог |", "|--:|---|--:|--:|--:|--:|---|"]
    o += [f"| {r['id']:.0f} | {r['name']} | {r['optimal']:.0f} | {r['pushes']:.0f} | {r['nodes']:.0f} | {r['msec']:.0f} | {'; '.join(r['errors']) or 'решаем'} |" for r in rows if r["world"] == w] + [""]
open(root + "/docs/LEVEL_VALIDATION_REPORT.md", "w").write("\n".join(o))
print(f"report: {len(rows)} levels, {len(bad)} bad")
