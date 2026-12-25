# ONE BLOCK

**MOVE. PUSH. SOLVE.** — спокойная мобильная головоломка с толканием блоков для iOS и Android. Godot 4.7.2, GDScript, портретная ориентация, полностью офлайн.

- 60 уровней в трёх мирах (Garden, Ice, Space) и 36 ежедневных головоломок
- лёд, порталы, кнопки, двери, каменные грузы
- Undo без ограничений, перезапуск, подсказки от точного решателя
- звёзды, рекорды, серии ежедневных побед, гардероб персонажа
- карточка результата и системное меню «Поделиться»
- вся графика, звук и музыка сделаны для этой игры; шрифт Fredoka — по лицензии OFL

Язык интерфейса — английский.

## Запуск

1. Установите [Godot 4.7.2](https://godotengine.org/download) (обычная версия, не .NET).
2. Откройте `project.godot` и нажмите F5. Управление на компьютере: мышь вместо свайпа, стрелки или WASD.

## Проверки

```bash
tests/run_all.sh          # всё сразу, около 40 секунд; godot должен быть в PATH
```

Прогон с настоящей отрисовкой и скриншотами:

```bash
mkdir -p build/shots
xvfb-run -a -s "-screen 0 1400x1500x24" godot --audio-driver Dummy --resolution 720x1280 \
  res://tests/e2e.tscn -- mode=tour out=$PWD/build/shots
```

## Сборка

```bash
godot --headless --export-debug Android build/one_block_debug.apk
```

Веб-версия (папку `build/web` можно выложить на любой статический хостинг):

```bash
tools/build_web.sh
node tests/web_smoke.cjs     # проверка касаниями в эмуляции iPhone, нужен Playwright
```

Подписанный AAB и сборка iOS описаны в [ANDROID_RELEASE_GUIDE](docs/ANDROID_RELEASE_GUIDE.md) и [IOS_RELEASE_GUIDE](docs/IOS_RELEASE_GUIDE.md).

## Пересборка ресурсов

| Что | Команда |
|---|---|
| Графика (SVG → PNG) | `python3 tools/make_art.py` — нужны `rsvg-convert` и установленный в системе шрифт Fredoka |
| Звук и музыка | `python3 tools/make_audio.py` — нужны numpy и ffmpeg |
| Уровни | см. [LEVEL_DESIGN](docs/LEVEL_DESIGN.md) |

## Документация

[Архитектура](docs/ARCHITECTURE.md) · [Геймдизайн](docs/GAME_DESIGN_DOCUMENT.md) · [Дизайн уровней](docs/LEVEL_DESIGN.md) · [Валидация уровней](docs/LEVEL_VALIDATION_REPORT.md) · [QA](docs/QA_REPORT.md) · [Монетизация](docs/MONETIZATION.md) · [Приватность](docs/PRIVACY_CHECKLIST.md)
