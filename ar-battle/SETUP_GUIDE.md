# AR Battle — запуск и сборка

AR Battle — дуэль один на один с телефонами. Каждый игрок носит распечатанный маркер. Камера находит маркер соперника, а сервер решает, было ли попадание.

```
ar-battle/
  server/ARBattle.Server   авторитетный сервер (.NET 10, WebSocket /ws, проверка /healthz)
  server/ARBattle.Core     ядро: те же файлы, что компилирует Unity
  server/ARBattle.Tests    тесты ядра и целых матчей через сервер
  server/firestore.rules   правила Firestore для боевого режима
  unity/                   клиент Android и iPhone (Unity 6000.7, AR Foundation + ARCore/ARKit)
  tools/ios/               облачная сборка .ipa для iPhone без Mac
```

## Что нужно

- **.NET SDK 10** — для сервера и тестов.
- **Unity 6000.7.1f1** с модулем Android Build Support. Он ставит OpenJDK, Android SDK и NDK.
- **Телефон Android с ARCore** (Google Play Services for AR). Список совместимых устройств: https://developers.google.com/ar/devices.
- Или **iPhone XS и новее** с iOS 15+: сборка через GitHub Actions, без Mac (раздел 3a).

## 1. Игра в домашней сети без аккаунтов (режим Dev)

В режиме Development сервер пускает по токену устройства. Профили и история хранятся в файле `server/ARBattle.Server/data/profiles.json`.

1. Запустите сервер на компьютере:
   ```powershell
   $env:ASPNETCORE_ENVIRONMENT = "Development"
   dotnet run --project server/ARBattle.Server --urls http://0.0.0.0:5000
   ```
   Проверка: в браузере откройте `http://localhost:5000/healthz`, должно показаться `{"status":"ok",...}`.
2. Разрешите входящие подключения к порту 5000 в брандмауэре Windows. Это нужно один раз, команду выполняйте от администратора:
   ```powershell
   New-NetFirewallRule -DisplayName "AR Battle dev" -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow -Profile Private
   ```
3. Узнайте IP компьютера в локальной сети командой `ipconfig` (строка «IPv4-адрес», например `192.168.1.10`).
4. Установите APK на оба телефона (см. раздел 3). При первом запуске откроется экран «Сервер»: введите `ws://<IP компьютера>:5000/ws`.
   Телефоны и компьютер должны быть в одной сети Wi-Fi.

Для коротких проверок длительность матча можно сократить (только в режиме Development): `dotnet run --project server/ARBattle.Server -- --urls http://0.0.0.0:5000 --Rules:MatchMs=30000`.

## 2. Маркеры

В Unity откройте меню **AR Battle → Export markers for printing**. PNG-файлы появятся в `unity/Markers/`.

- Печатайте так, чтобы **чёрный квадрат был ровно 18 см**. От этого размера считается дальность, а по ней сервер проверяет попадания.
  Белое поле вокруг квадрата не обрезайте: без него маркер не распознаётся.
- Маркер крепится на грудь. Номер маркера игрок выбирает в профиле приложения, и у соперников номера должны различаться.
- Бумага должна быть матовой: блики мешают распознаванию.

## 3. Сборка APK

В редакторе: **AR Battle → Build Android APK**. Или из командной строки, без открытия редактора:
```powershell
& "C:\Program Files\Unity\Hub\Editor\6000.7.1f1\Editor\Unity.exe" -batchmode -quit -projectPath unity -buildTarget Android -executeMethod ARBattle.EditorTools.ProjectSetup.BuildAndroid -logFile build.log
```
APK появится в `unity/Builds/ARBattle.apk`. Меню **AR Battle → Setup project** заново применяет настройки проекта (IL2CPP, ARM64, ARCore, сцену), если они сбились.

Установка на телефон с включённой отладкой по USB:
```powershell
& "C:\Program Files\Unity\Hub\Editor\6000.7.1f1\Editor\Data\PlaybackEngines\AndroidPlayer\SDK\platform-tools\adb.exe" install -r unity\Builds\ARBattle.apk
```

Адрес сервера по умолчанию и режим входа задаются в `unity/Assets/ARBattle/Resources/ARBattleConfig.json`.

### Если рамка не совпадает с маркером

В бою жёлтая рамка показывает, где приложение видит маркер соперника. Если она уезжает от маркера зеркально, вверх вместо вниз, включите на экране «Сервер» переключатель **«Изображение перевёрнуто»**. Пересобирать приложение не нужно. Найденное значение для своих телефонов можно сделать значением по умолчанию: `flipImageY` в `ARBattleConfig.json`.


## 3a. iPhone без Mac

Приложение под iPhone (ARKit) собирается в два этапа. Unity на Windows выгружает проект Xcode. Затем бесплатная машина с macOS на GitHub Actions превращает его в `.ipa`, и вы ставите этот файл на телефон программой Sideloadly со своим Apple ID. Нужен iPhone XS или новее с iOS 15+.

1. **Выгрузка и отправка на GitHub** (5–10 минут), в Git Bash из корня репозитория:
   ```bash
   bash ar-battle/tools/ios/push-ios-build.sh
   ```
   Скрипт выгружает проект через Unity, упаковывает его частями по 45 МБ и отправляет в ветку `ar-battle-ios-xcode`. Каждая отправка заменяет предыдущую, история в этой ветке не хранится. Ветка видна всем, у кого есть доступ к репозиторию.
2. **Сборка.** Откройте на GitHub вкладку **Actions → AR Battle iOS** и дождитесь зелёной галочки (около 15–30 минут). В разделе **Artifacts** скачайте `ARBattle-ipa`: это zip-архив, внутри лежит `ARBattle.ipa`. Скачивание доступно, только если вы вошли в GitHub.
3. **Подготовка Windows.** Установите [Sideloadly](https://sideloadly.io). Ему нужны iTunes и iCloud в версиях **с сайта Apple**, не из Microsoft Store.
4. **Установка.** Подключите iPhone кабелем и нажмите на телефоне «Доверять этому компьютеру». В Sideloadly перетащите `ARBattle.ipa`, введите свой Apple ID и нажмите Start. Пароль вводите сами: Sideloadly подписывает приложение вашим Apple ID.
5. **На iPhone:**
   - **Настройки → Основные → VPN и управление устройством**: доверьте профилю со своим Apple ID;
   - **Настройки → Конфиденциальность и безопасность → Режим разработчика**: включите и перезагрузите телефон (iOS 16 и новее).
6. При первом запуске разрешите камеру, геолокацию и доступ к локальной сети. Без доступа к локальной сети приложение не увидит сервер на вашем компьютере.

С бесплатным Apple ID приложение работает 7 дней. Потом повторите шаг 4 — заново собирать не нужно, пока файл `.ipa` не устарел. Если рамка маркера на iPhone смещена, включите переключатель «Изображение перевёрнуто» (см. выше).
## 4. Тесты

```powershell
dotnet test server/ARBattle.Tests
```
Тесты проверяют правила матча, протокол, рейтинг, геолокацию и распознавание всех маркеров. Кроме того, они проводят целые матчи: поднимают настоящий сервер, к которому два бота подключаются клиентским сетевым кодом. Телефон для тестов не нужен.

## 5. Боевой режим: Firebase

В режиме Production сервер принимает только токены Firebase Authentication, а профили хранит в Firestore. Режимы Dev и File в Production запрещены: сервер просто не запустится.

1. Создайте проект в https://console.firebase.google.com.
2. **Authentication → Sign-in method**: включите **Email/Password** и **Anonymous**. Anonymous нужен для кнопки «Играть как гость».
3. **Firestore Database**: создайте базу в режиме production и опубликуйте правила из `server/firestore.rules`. Они закрывают базу от телефонов: писать в неё может только сервер.
4. **Сервер.** В `server/ARBattle.Server/appsettings.json` укажите `Firebase:ProjectId`. Для доступа к Firestore нужен сервисный аккаунт с ролью «Cloud Datastore User». Путь к его ключу укажите в переменной окружения:
   ```powershell
   $env:GOOGLE_APPLICATION_CREDENTIALS = "C:\keys\arbattle-server.json"
   dotnet run --project server/ARBattle.Server -c Release --urls http://0.0.0.0:5000
   ```
   Ключ не кладите в репозиторий. В облаке (Cloud Run и подобных) переменная не нужна: там используется аккаунт сервиса.
5. **Клиент.** В `ARBattleConfig.json` поставьте `"authMode": "Firebase"`. В поле `firebaseApiKey` впишите Web API Key из настроек проекта; это публичный ключ, а не секрет. Адрес сервера укажите в виде `wss://…`. Для игры через интернет сервер должен стоять за HTTPS: телефоны должны подключаться по шифрованному каналу.

Чтобы проверить вход без настоящего проекта, можно использовать эмуляторы Firebase:
- **Сервер:** `Auth:Mode=Emulator`, `Storage:Mode=Firestore`, переменная `FIRESTORE_EMULATOR_HOST`. Работает только в Development.
- **Клиент:** `firebaseEmulatorHost`, например `192.168.1.10:9099`.

## Безопасность игроков

- **Геолокация.** Координаты огрубляются на телефоне примерно до 10 м. Сервер держит их только в памяти и только пока идёт поиск соперника. Сопернику не передаются ни координаты, ни расстояние.
- **Запрещённые места.** Список зон, где игра запрещена (школы, дороги, вокзалы), задаётся в `RestrictedZones` в `appsettings.json`:
  `[{ "Name": "…", "Lat": 56.95, "Lon": 24.1, "RadiusM": 150 }]`.
- **Старт матча.** Поиск соперника и комната не запускаются, пока игрок движется быстрее 2,5 м/с.
- **Отсчёт.** Отсчёт начинается, только когда оба нажали «Готов» и видят маркер соперника.
- **Выход.** Пауза и выход из матча доступны всегда. Когда приложение уходит в фон, оно само ставит паузу.
