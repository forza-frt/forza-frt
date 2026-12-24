# Выпуск для iOS

Godot 4.7.2, идентификатор `com.oneblock.game`, минимальная версия iOS 15.0.

## Что проверено, а что нет

- Плагин `OneBlockShare` написан по образцу официальных плагинов. Проверен только синтаксис: настоящие заголовки Godot 4.7.2 и **заглушки** вместо UIKit.
- **Ни разу не выполнялись:** сборка плагина, экспорт в Xcode, запуск на iPhone и iPad. Для них нужен Mac.

## 1. Что нужно

- Mac, Xcode 26 или новее. Apple [поднимает требования к SDK](https://developer.apple.com/news/upcoming-requirements/) примерно раз в год — проверьте страницу перед загрузкой, лучше сразу взять Xcode 27.
- Платный аккаунт Apple Developer.
- Godot 4.7.2 с шаблонами экспорта и `pip3 install scons`.

## 2. Плагин «Поделиться» и ссылки

```bash
cd ONE_BLOCK/ios_plugins/oneblock_share
./build.sh
```

Скрипт скачает исходники Godot 4.7.2 (около 450 МБ), создаст заголовки, соберёт `oneblock_share.debug.xcframework` и `oneblock_share.release.xcframework` и положит их вместе с `.gdip` в `ONE_BLOCK/ios/plugins/oneblock_share/`. Затем в пресете iOS включите `plugins/OneBlockShare`. Собирайте заново после каждого обновления Godot.

Плагин сам добавляет в `Info.plist`:

- `CFBundleURLTypes` со схемой `oneblock`;
- `NSPhotoLibraryAddUsageDescription` для пункта «Сохранить изображение».

Если другой плагин или вы сами тоже задаёте `CFBundleURLTypes`, объедините записи: ключ должен быть один.

Без плагина игра сохраняет картинку внутри приложения и копирует текст в буфер обмена. Игрок файл не увидит, поэтому сообщайте ему только о скопированном тексте.

Проверка ссылки в симуляторе: `xcrun simctl openurl booted "oneblock://level?id=12&m=20"`. Проверьте холодный старт и уже запущенную игру. Universal Links с доменом **не сделаны**.

## 3. App ID и пресет

1. developer.apple.com → Identifiers: создайте App ID `com.oneblock.game`. Для покупок добавьте In-App Purchase.
2. В Godot создайте пресет iOS:

| Поле | Значение |
|---|---|
| `application/app_store_team_id` | ваш Team ID |
| `application/bundle_identifier` | `com.oneblock.game` |
| `application/short_version` | пусто, берётся версия проекта |
| `application/version` | номер сборки, +1 при каждой загрузке |
| `application/export_project_only` | включено |
| `application/targeted_device_family` | iPhone или iPhone & iPad |
| `icons/*` | иконка 1024×1024 без прозрачности |
| `privacy/*` | см. [PRIVACY_CHECKLIST.md](PRIVACY_CHECKLIST.md) |

Если iPad указан, проверьте на нём меню «Поделиться» и вёрстку: Apple проверяет приложение на всех заявленных устройствах.

## 4. Xcode

1. Экспортируйте пресет и откройте созданный `.xcodeproj` (если рекламный плагин просит — дождитесь загрузки Swift-пакетов).
2. Signing & Capabilities → Automatically manage signing, выберите команду. Для покупок добавьте In-App Purchase.
3. Запустите на устройстве: «Поделиться» (в том числе iPad), ссылки, звук, сворачивание, вырез экрана.
4. Выберите Any iOS Device (arm64) → Product → Archive.
5. Organizer → Validate App, затем Distribute App → App Store Connect.

Ключ `ITSAppUsesNonExemptEncryption = false` уже есть в шаблоне Godot. Измените его, если добавите собственное шифрование.

## 5. App Store Connect

1. Создайте приложение: название до 30 знаков, подзаголовок до 30, ключевые слова до 100, описание до 4000.
2. Снимки экрана для самого большого iPhone и, если заявлен iPad, для 13-дюймового iPad. Точные размеры показаны в форме загрузки.
3. Адрес поддержки, политика конфиденциальности, App Privacy, возрастной рейтинг.
4. TestFlight: внутренние тестировщики сразу, внешние — после проверки Apple.
5. Приложите товар `remove_ads` к первой версии. В заметках для проверки напишите, где кнопки покупки и восстановления.
6. Submit for Review; выпуск лучше ручной или поэтапный.

## 6. Реклама и покупки

Установка, ID и согласие описаны в [MONETIZATION.md](MONETIZATION.md). Плагин AdMob ставится через аддон, а не через `ios/plugins`. Плагин StoreKit нужно собрать под Godot 4.7.
