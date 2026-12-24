# Выпуск для Android

Godot 4.7.2, идентификатор `com.oneblock.game`.

## Что проверено, а что нет

- Проверено: в шаблоне экспорта 4.7.2 `targetSdk` = 36, `minSdk` = 24, `libgodot_android.so` для arm64 выровнена по 16 КБ, `FileProvider` покрывает `user://`, фильтр ссылок попадает в манифест.
- **Не проверено:** сборка AAB (в среде разработки закрыт `dl.google.com`), установка, работа «Поделиться» и ссылок на устройстве.

## 1. Инструменты

1. JDK 17 и Android Studio. В SDK Manager поставьте Platform 36, Build-Tools 36.1.0, Platform-Tools, Command-line Tools.
2. Godot → Editor Settings → Export → Android: укажите `Java SDK Path` и `Android SDK Path`.
3. Поставьте шаблоны экспорта 4.7.2.
4. Project → Install Android Build Template. Появится папка `android/build`. Повторяйте после каждого обновления Godot.

## 2. Ключ загрузки

```bash
keytool -genkeypair -v -keystore oneblock-upload.jks -alias oneblock \
  -keyalg RSA -keysize 4096 -validity 10000
```

Храните файл и пароль вне репозитория, сделайте копию. Для сборки из консоли:

```bash
export GODOT_ANDROID_KEYSTORE_RELEASE_PATH=/secure/oneblock-upload.jks
export GODOT_ANDROID_KEYSTORE_RELEASE_USER=oneblock
export GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD='…'
```

В редакторе эти же значения вводятся в `keystore/release*`; Godot хранит их в `.godot/export_credentials.cfg`, который не попадает в git.

## 3. Пресет экспорта

| Поле | Значение |
|---|---|
| `gradle_build/use_gradle_build` | включено |
| `gradle_build/export_format` | Export AAB |
| `gradle_build/min_sdk` / `target_sdk` | пусто (24 / 36) |
| `architectures/arm64-v8a` | включено. Этого достаточно для Play |
| `architectures/armeabi-v7a` | по желанию, для старых телефонов |
| `package/unique_name` | `com.oneblock.game` — после публикации не меняется |
| `package/signed` | включено |
| `version/code` | +1 при каждой загрузке |
| `version/name` | пусто, берётся версия проекта |
| `launcher_icons/*` | 192×192 и адаптивные 432×432 |
| `permissions/internet` | только с AdMob или покупками |

Google Play принимает новые приложения и обновления только с `targetSdk` 36 (с 31 августа 2026), AAB, 64-битным кодом и страницами памяти 16 КБ. Нативные библиотеки сторонних плагинов проверяйте отдельно.

## 4. Ссылки `oneblock://`

Ссылки работают только в Gradle-сборке. Править `android/build/src/main/AndroidManifest.xml` бесполезно: Godot при экспорте создаёт поверх него свой манифест с `tools:node="mergeOnlyAttributes"`, и чужой фильтр внутри активности отбрасывается. Нужен плагин экспорта. Создайте два файла и включите плагин в Project Settings → Plugins.

`addons/oneblock_links/plugin.cfg`

```ini
[plugin]
name="ONE BLOCK links"
description="Adds the oneblock:// intent filter to Android Gradle exports."
author="ONE BLOCK"
version="1.0"
script="plugin.gd"
```

`addons/oneblock_links/plugin.gd`

```gdscript
@tool
extends EditorPlugin

var _export: LinksExport = LinksExport.new()


func _enter_tree() -> void:
	add_export_plugin(_export)


func _exit_tree() -> void:
	remove_export_plugin(_export)


class LinksExport:
	extends EditorExportPlugin

	func _get_name() -> String:
		return "OneBlockLinks"

	func _supports_platform(platform: EditorExportPlatform) -> bool:
		return platform is EditorExportPlatformAndroid

	func _get_android_manifest_activity_element_contents(_platform: EditorExportPlatform, _debug: bool) -> String:
		return """
		<intent-filter>
			<action android:name="android.intent.action.VIEW" />
			<category android:name="android.intent.category.DEFAULT" />
			<category android:name="android.intent.category.BROWSABLE" />
			<data android:scheme="oneblock" android:host="daily" />
			<data android:scheme="oneblock" android:host="level" />
		</intent-filter>"""
```

Проверка на устройстве:

```bash
adb shell am start -a android.intent.action.VIEW -d "'oneblock://daily?d=2026-12-24&m=34'"
```

В игре вызывайте `DeepLinkService.get_launch_url()` при старте и при `NOTIFICATION_APPLICATION_RESUMED`, затем `clear_launch_url()`. Многие мессенджеры не делают `oneblock://` нажимаемым, а без установленной игры ссылка не откроется. Для этого нужны App Links с вашим доменом — **не сделано**.

После регистрации схемы включите в `project.godot` параметр `one_block/deep_links_registered=true`: только тогда игра добавляет ссылку в текст «Поделиться».

## 5. «Поделиться»

Работает через системное меню и `FileProvider` шаблона, без плагина и разрешений. Проверьте на устройстве: картинка с текстом в WhatsApp, Telegram, Instagram, «Сохранить в Google Фото». Некоторые приложения берут только картинку и отбрасывают текст — это их поведение.

## 6. Реклама и покупки

См. [MONETIZATION.md](MONETIZATION.md). Оба плагина требуют Gradle build и включаются в Project Settings → Plugins.

## 7. Сборка и проверка

```bash
godot --headless --path ONE_BLOCK --export-release "Android" "$PWD/build/oneblock.aab"
jarsigner -verify build/oneblock.aab
```

Имя пресета должно совпадать с именем в `export_presets.cfg`. Чтобы поставить AAB на телефон, используйте [bundletool](https://github.com/google/bundletool/releases):

```bash
java -jar bundletool.jar build-apks --bundle=build/oneblock.aab --output=oneblock.apks \
  --connected-device --ks=oneblock-upload.jks --ks-key-alias=oneblock
java -jar bundletool.jar install-apks --apks=oneblock.apks
```

На устройстве проверьте: кнопку «Назад», сворачивание, звук после звонка, вырез экрана, планшет, запуск без сети, память после часа игры.

## 8. Play Console

1. Создайте приложение, тип — игра, бесплатная. Включите Play App Signing.
2. App content: политика конфиденциальности, реклама, возраст, IARC, Data safety, Advertising ID. См. [PRIVACY_CHECKLIST.md](PRIVACY_CHECKLIST.md).
3. Страница в магазине: название до 30 знаков, краткое описание до 80, полное до 4000, иконка 512×512 PNG, картинка 1024×500, не менее двух снимков экрана (лучше 4–8, вертикальные).
4. Testing → Internal testing: загрузите AAB, проверьте покупки и установку из Play.
5. Личный аккаунт, созданный после 13 ноября 2023: нужен закрытый тест, [не менее 12 участников 14 дней подряд](https://support.google.com/googleplay/android-developer/answer/14151465), затем заявка на доступ к production.
6. Production: начните с 10–20 % пользователей, следите за Android vitals.

Требование к API: [support.google.com](https://support.google.com/googleplay/android-developer/answer/11926878).
