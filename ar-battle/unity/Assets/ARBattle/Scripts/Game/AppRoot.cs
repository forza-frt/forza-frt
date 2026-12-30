using System;
using System.Collections.Generic;
using ARBattle.Client;
using ARBattle.Core;
using ARBattle.Core.Protocol;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.XR.ARFoundation;

namespace ARBattle.Game
{
    /// <summary>
    /// The whole app: screens and server messages. The home screen has three choices — duel nearby, play a
    /// friend, train alone — and everything else (profile, history, marker, settings) sits one tap behind it.
    /// </summary>
    public sealed class AppRoot : MonoBehaviour
    {
        public ARSession Session;
        public MarkerCamera Markers;
        public Camera ArCamera;

        enum View { Login, Connecting, Home, Searching, Invite, Friend, Room, Match, Result, Training, Profile, Other }
        enum Mode { Nearby, Room }

        static readonly Dictionary<string, string> Errors = new Dictionary<string, string>
        {
            ["busy"] = "Сначала завершите поиск или матч",
            ["nickname"] = "Ник: 3–16 букв, цифр, _ или -",
            ["profile"] = "Неверный аватар или маркер",
            ["location"] = "Нужна геолокация, чтобы найти игроков рядом",
            ["accuracy"] = "Геолокация слишком неточная. Выйдите на открытое место",
            ["moving"] = "Остановитесь перед началом матча",
            ["restricted"] = "В этом месте играть в AR Battle нельзя",
            ["radius"] = "Выберите 100, 200 или 300 метров",
            ["no_room"] = "Комнаты с таким кодом нет",
            ["room_full"] = "Комната уже заполнена",
            ["slow_down"] = "Слишком много неверных кодов. Подождите минуту",
        };

        readonly GameRules _rules = new GameRules();
        GameConfig _cfg;
        GameNet _net;
        DeviceLocation _location;
        Combat _combat;
        MatchHud _hud;
        TrainingMode _training;

        RectTransform _pages;
        Text _status, _toast;
        Image _toastBack;
        float _toastUntil;
        View _view;
        LinkState _lastLink;

        Profile _profile;
        RectTransform _historyBox;
        string _inviteId;
        float _deadline; // realtime when the current search or invite expires
        Text _countdown;
        int _restartRadius; // a new radius was picked while searching: search again once the old search ends
        Mode _lastMode;

        MatchState _match;
        RoomState _room;

        void Start()
        {
            Application.targetFrameRate = 60;
            UnityEngine.Screen.sleepTimeout = SleepTimeout.NeverSleep;
            _cfg = GameConfig.Load();
            Markers.FlipImageY = _cfg.FlipImageY;
            Markers.MarkerSizeM = _rules.MarkerSizeM;
            _net = new GameNet(_cfg);
            _net.Received += OnMessage;
            _location = new DeviceLocation();
            _combat = new Combat(_net, ArCamera);
            Markers.Seen += _combat.OnSighting;
            Session.enabled = false;

            var canvas = Ui.CreateCanvas();
            _pages = Ui.Stretch(Ui.Rect("Pages", canvas.transform));
            var overlay = Ui.Rect("Overlay", canvas.transform);
            Ui.Stretch(overlay).gameObject.AddComponent<SafeArea>();
            _status = Ui.Overlay(overlay, "", 30, Ui.Orange, FontStyle.Normal);
            Ui.Band(_status.rectTransform, 1, -150, 60, 40);
            _toastBack = Ui.Panel(overlay, new Color(0, 0, 0, 0.85f), true, "Toast");
            Ui.Band(_toastBack.rectTransform, 0, 560, 150, 60);
            _toast = Ui.Label(_toastBack.transform, "", 36, Ui.Ink);
            Ui.Stretch(_toast.rectTransform, 24);

            if (_net.CanConnect) Connect(); else ShowLogin();
        }

        void OnDestroy() { _net?.Dispose(); _training?.Dispose(); }

        void Update()
        {
            _net.Pump();

            var link = _net.State;
            if (link == LinkState.Rejected && _lastLink != LinkState.Rejected)
            {
                Toast("Сервер отклонил вход: " + (_net.LastError ?? "неизвестная причина"));
                if (_cfg.IsDev) ShowSettings(); else ShowLogin();
            }
            _lastLink = link;
            bool quiet = link == LinkState.Online || link == LinkState.Rejected
                         || _view == View.Login || _view == View.Other || _view == View.Training || _view == View.Connecting;
            _status.text = quiet ? "" : "Нет связи с сервером…";
            _toastBack.gameObject.SetActive(Time.unscaledTime < _toastUntil);

            if (_countdown != null && _deadline > 0)
                _countdown.text = Mathf.Max(0, Mathf.CeilToInt(_deadline - Time.realtimeSinceStartup)).ToString();

            if (_view == View.Match) _hud?.Update(_net.RttMs);
            if (_view == View.Training) _training?.Update();
        }

        void OnApplicationPause(bool paused)
        {
            // A phone in a pocket must not be shot at: tell the server before the OS suspends the app.
            if (paused && _match != null && (_match.Phase == MatchPhase.Live || _match.Phase == MatchPhase.Countdown))
                _net.Send(new SafetyPause { Paused = true, Reason = "background" });
            if (paused && _view == View.Training) StopTraining();
        }

        // ───── network ─────

        void Connect()
        {
            try { _net.Connect(); }
            catch (ArgumentException e) { Toast(e.Message); ShowSettings(); return; }
            ShowConnecting();
        }

        void OnMessage(Message m)
        {
            switch (m)
            {
                case Welcome w:
                    _profile = w.Profile;
                    if (w.InMatch || _match != null) break;
                    // The server forgets searches, invites and rooms of a dropped connection.
                    if (_view == View.Searching || _view == View.Invite || _view == View.Room) { Toast("Связь прервалась. Попробуйте ещё раз"); _room = null; }
                    if (_view != View.Training && _view != View.Profile && _view != View.Other && _view != View.Result && _view != View.Friend) ShowHome();
                    break;
                case ProfileChanged p:
                    _profile = p.Profile;
                    if (_view == View.Home) ShowHome();
                    break;
                case ErrorMessage e:
                    Toast(Errors.TryGetValue(e.Code ?? "", out var text) ? text : e.Text);
                    break;
                case SearchStarted s: ShowSearching(s); break;
                case SearchEnded s:
                    if (_restartRadius > 0 && s.Reason == "cancelled") { int r = _restartRadius; _restartRadius = 0; FindNearby(r); break; }
                    if (s.Reason == "timeout") Toast("Рядом никого не нашлось. Позовите друга нажать «Дуэль»");
                    else if (s.Reason == "declined") Toast("Бой отклонён");
                    if (_view == View.Searching || _view == View.Invite) ShowHome();
                    break;
                case Invite i: ShowInvite(i); break;
                case InviteClosed c:
                    if (c.InviteId == _inviteId && c.Reason != "accepted") Toast(c.Reason == "declined" ? "Бой отклонён" : "Приглашение истекло");
                    break;
                case RoomState r:
                    _room = r;
                    // After a match the room comes back first; keep the results on screen until the player moves on.
                    if (_view != View.Result && _view != View.Match) ShowRoom(r);
                    break;
                case RoomClosed _:
                    _room = null;
                    Toast("Комната закрыта");
                    if (_view == View.Room) ShowHome();
                    break;
                case MatchState s:
                    if (_match == null || _match.MatchId != s.MatchId) EnterMatch();
                    _match = s;
                    _hud.SetState(s);
                    break;
                case ShotFired f: _hud?.OnShot(f.Shot); break;
                case MatchEnded e: ExitMatch(); ShowResult(e); break;
                case History h: FillHistory(h); break;
            }
        }

        void WithLocation(bool required, Action<LocationFix> send)
        {
            StartCoroutine(_location.Get((fix, error) =>
            {
                if (fix == null && required) { Toast(error); return; }
                send(fix);
            }));
        }

        void FindNearby(int radius)
        {
            Prefs.Radius = radius;
            _lastMode = Mode.Nearby;
            WithLocation(true, fix => _net.Send(new FindMatch { RadiusM = radius, Location = fix }));
        }

        // ───── pages ─────

        RectTransform NewPage(View view, string title = null)
        {
            Ui.Clear(_pages);
            _view = view;
            _countdown = null;
            _deadline = 0;
            _hud = null;
            _historyBox = null;
            var page = Ui.Page(_pages, view.ToString());
            if (title != null) Ui.Label(page, title, 64, Ui.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
            return page;
        }

        static void Logo(Transform page, int size = 96)
        {
            Ui.Label(page, $"<color={Ui.Html(Ui.Blue)}>AR</color> BATTLE", size, Ui.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
        }

        void BackButton(Transform page, Action back) => Ui.Button(page, "‹  Назад", back, Ui.Style.Ghost, 110);

        void ShowLogin()
        {
            var p = NewPage(View.Login);
            Ui.Flex(p);
            Logo(p);
            Ui.Label(p, "Дуэли в дополненной реальности", 36, Ui.Muted);
            Ui.Space(p, 40);
            var email = Ui.Input(p, "Email", "", InputField.ContentType.EmailAddress);
            var password = Ui.Input(p, "Пароль", "", InputField.ContentType.Password);
            Ui.Button(p, "ВОЙТИ", () => SignIn(() => _net.Auth.Login(email.text, password.text)));
            Ui.Button(p, "Создать аккаунт", () => SignIn(() => _net.Auth.Register(email.text, password.text)), Ui.Style.Secondary);
            Ui.Button(p, "Играть как гость", () => SignIn(() => _net.Auth.LoginAsGuest()), Ui.Style.Ghost, 110);
            Ui.Flex(p);
            Ui.Button(p, "Сервер", ShowSettings, Ui.Style.Ghost, 100);
        }

        async void SignIn(Func<System.Threading.Tasks.Task> action)
        {
            try { await action(); Connect(); }
            catch (AuthException e) { Toast(e.Message); }
        }

        void ShowConnecting()
        {
            var p = NewPage(View.Connecting);
            Ui.Flex(p);
            Logo(p);
            Ui.Space(p, 40);
            var spinner = Ui.Rect("Spinner", p);
            spinner.gameObject.AddComponent<LayoutElement>().minHeight = 120;
            var arc = Ui.Ring(Ui.At(Ui.Rect("Arc", spinner), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(110, 110)), Ui.Blue);
            arc.fillAmount = 0.3f;
            arc.gameObject.AddComponent<Spin>();
            Ui.Label(p, "Подключение…", 40, Ui.Muted);
            Ui.Flex(p);
            Ui.Button(p, "Тренировка без сети", StartTraining, Ui.Style.Secondary);
            Ui.Button(p, "Сервер", ShowSettings, Ui.Style.Ghost, 100);
        }

        void ShowSettings()
        {
            var p = NewPage(View.Other, "Настройки");
            Ui.Toggle(p, "Автоогонь, когда прицел на цели", Prefs.AutoFire, v => { Prefs.AutoFire = v; ShowSettings(); });
            Ui.Toggle(p, "Вибрация при попадании", Prefs.Haptics, v => { Prefs.Haptics = v; ShowSettings(); });
            Ui.Toggle(p, "Перевернуть изображение камеры", _cfg.FlipImageY, v =>
            {
                _cfg.FlipImageY = v; Markers.FlipImageY = v; ShowSettings();
            });
            Ui.Label(p, "Включите, если рамка вокруг соперника уезжает зеркально вверх или вниз.", 28, Ui.Muted, TextAnchor.MiddleLeft);
            Ui.Space(p, 20);
            Ui.Label(p, "Сервер", 34, Ui.Muted, TextAnchor.MiddleLeft);
            var url = Ui.Input(p, "ws://192.168.1.10:5000/ws", _cfg.ServerUrl);
            Ui.Button(p, "Подключиться", () => { _cfg.ServerUrl = url.text; Connect(); }, Ui.Style.Secondary);
            Ui.Flex(p);
            if (!_cfg.IsDev && _net.CanConnect)
                Ui.Button(p, "Выйти из аккаунта", () => { _net.Disconnect(); _net.Auth.SignOut(); _profile = null; ShowLogin(); }, Ui.Style.Ghost, 100);
            BackButton(p, () => { if (_profile != null) ShowHome(); else if (_net.CanConnect) Connect(); else ShowLogin(); });
        }

        void ShowHome()
        {
            if (_profile == null) { ShowConnecting(); return; }
            var p = NewPage(View.Home);
            var pr = _profile;

            // Header: who you are (tap for the profile) and settings.
            var head = Ui.Row(p, 130);
            head.GetComponent<HorizontalLayoutGroup>().childForceExpandWidth = false;
            var me = Ui.Button(head, "", ShowProfile, Ui.Style.Ghost, 130);
            Ui.Clear(me.transform);
            me.GetComponent<LayoutElement>().flexibleWidth = 1;
            var meRow = me.gameObject.AddComponent<HorizontalLayoutGroup>();
            meRow.spacing = 26; meRow.childAlignment = TextAnchor.MiddleLeft;
            meRow.childControlWidth = meRow.childControlHeight = true; meRow.childForceExpandWidth = false; meRow.childForceExpandHeight = false;
            Ui.Avatar(me.transform, pr.Avatar, pr.Nickname, 110);
            var who = Ui.Rect("Who", me.transform);
            var whoCol = who.gameObject.AddComponent<VerticalLayoutGroup>();
            whoCol.childControlWidth = whoCol.childControlHeight = true; whoCol.childForceExpandHeight = false;
            Ui.Label(who, pr.Nickname, 44, Ui.Ink, TextAnchor.LowerLeft, FontStyle.Bold);
            Ui.Label(who, $"Ур. {pr.Level}  ·  Рейтинг {pr.Rating}", 30, Ui.Muted, TextAnchor.UpperLeft);
            var gear = Ui.Button(head, "≡", ShowSettings, Ui.Style.Secondary, 120);
            gear.GetComponent<LayoutElement>().preferredWidth = 120;
            gear.GetComponentInChildren<Text>().fontSize = 60;

            Ui.Flex(p);
            Logo(p, 110);
            Ui.Space(p, 50);
            Ui.ModeCard(p, "ДУЭЛЬ", "Бой с игроком рядом с вами", Ui.Blue, () => FindNearby(Prefs.Radius));
            Ui.ModeCard(p, "С ДРУГОМ", "Приватная комната по коду", Ui.Orange, ShowFriend);
            Ui.ModeCard(p, "ТРЕНИРОВКА", "Дроны в AR · один игрок", Ui.Good, StartTraining);
            Ui.Flex(p);
            string best = Prefs.BestTraining > 0 ? $"  ·  Рекорд {Prefs.BestTraining}" : "";
            Ui.Label(p, $"Победы {pr.Wins}  ·  {pr.WinRatePercent}% побед{best}", 30, Ui.Muted);
        }

        void ShowSearching(SearchStarted s)
        {
            var p = NewPage(View.Searching);
            Ui.Flex(p);
            var radar = Ui.Rect("Radar", p);
            radar.gameObject.AddComponent<LayoutElement>().minHeight = 520;
            for (int i = 0; i < 3; i++)
            {
                var ring = Ui.At(Ui.Rect("Ripple", radar), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(520, 520));
                var img = ring.gameObject.AddComponent<Image>();
                img.sprite = Ui.Circle; img.color = Ui.Blue; img.raycastTarget = false;
                ring.gameObject.AddComponent<Ripple>().Offset = i / 3f;
            }
            Ui.At(Ui.Avatar(radar, _profile.Avatar, _profile.Nickname, 150), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(150, 150));
            Ui.Label(p, "Ищем соперника", 60, Ui.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
            _countdown = Ui.Label(p, "", 44, Ui.Blue, TextAnchor.MiddleCenter, FontStyle.Bold);
            _deadline = Time.realtimeSinceStartup + s.TimeoutMs / 1000f;
            Ui.Label(p, "Расстояние до соперника и его местоположение не показываются.", 30, Ui.Muted);
            Ui.Space(p, 20);
            var row = Ui.Row(p, 110);
            foreach (int r in new[] { 100, 200, 300 })
            {
                int radius = r;
                Ui.Chip(row, r + " м", s.RadiusM == r, () =>
                {
                    if (radius == s.RadiusM) return;
                    _restartRadius = radius;
                    _net.Send(new CancelFind());
                });
            }
            Ui.Flex(p);
            Ui.Button(p, "Отменить", () => { _restartRadius = 0; _net.Send(new CancelFind()); }, Ui.Style.Secondary);
        }

        void ShowInvite(Invite i)
        {
            var p = NewPage(View.Invite);
            _inviteId = i.InviteId;
            Ui.Flex(p);
            Ui.Label(p, "Соперник найден", 40, Ui.Muted);
            var ava = Ui.Rect("Avatar", p);
            ava.gameObject.AddComponent<LayoutElement>().minHeight = 240;
            Ui.At(Ui.Avatar(ava, i.Opponent.Avatar, i.Opponent.Nickname, 220), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(220, 220));
            Ui.Label(p, i.Opponent.Nickname, 64, Ui.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Label(p, $"Ур. {i.Opponent.Level}  ·  Рейтинг {i.Opponent.Rating}", 36, Ui.Muted);
            _countdown = Ui.Label(p, "", 44, Ui.Orange, TextAnchor.MiddleCenter, FontStyle.Bold);
            _deadline = Time.realtimeSinceStartup + i.TimeoutMs / 1000f;
            Ui.Label(p, "Играйте только с тем, кого видите и кто согласен. Наденьте маркер.", 30, Ui.Muted);
            Ui.Flex(p);
            Ui.Button(p, "ПРИНЯТЬ БОЙ", () => _net.Send(new RespondInvite { InviteId = i.InviteId, Accept = true }));
            Ui.Button(p, "Отказаться", () => _net.Send(new RespondInvite { InviteId = i.InviteId, Accept = false }), Ui.Style.Ghost, 110);
        }

        void ShowFriend()
        {
            var p = NewPage(View.Friend, "С другом");
            Ui.Label(p, "Один создаёт комнату, второй вводит код.", 34, Ui.Muted);
            Ui.Flex(p);
            Ui.Button(p, "СОЗДАТЬ КОМНАТУ", () =>
            {
                _lastMode = Mode.Room;
                WithLocation(false, fix => _net.Send(new CreateRoom { Location = fix }));
            });
            Ui.Space(p, 30);
            Ui.Label(p, "или", 34, Ui.Muted);
            Ui.Space(p, 30);
            var code = Ui.Input(p, "Код комнаты");
            code.characterValidation = InputField.CharacterValidation.Alphanumeric;
            code.characterLimit = 6;
            Ui.Button(p, "ВОЙТИ ПО КОДУ", () =>
            {
                _lastMode = Mode.Room;
                WithLocation(false, fix => _net.Send(new JoinRoom { Code = code.text, Location = fix }));
            }, Ui.Style.Secondary);
            Ui.Flex(p);
            BackButton(p, ShowHome);
        }

        void ShowRoom(RoomState r)
        {
            var p = NewPage(View.Room);
            Ui.Label(p, "Код комнаты", 34, Ui.Muted);
            Ui.Label(p, string.Join(" ", r.Code.ToCharArray()), 120, Ui.Blue, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Label(p, "Скажите его другу", 32, Ui.Muted);
            Ui.Space(p, 40);
            bool meReady = false;
            for (int i = 0; i < 2; i++)
            {
                var row = Ui.Row(p, 140);
                row.GetComponent<HorizontalLayoutGroup>().childForceExpandWidth = false;
                if (i < r.Players.Count)
                {
                    var pl = r.Players[i];
                    if (i == r.You) meReady = pl.Ready;
                    Ui.Avatar(row, pl.Card.Avatar, pl.Card.Nickname, 110);
                    var name = Ui.Label(row, pl.Card.Nickname + (i == r.You ? "  (вы)" : ""), 44, Ui.Ink, TextAnchor.MiddleLeft, FontStyle.Bold);
                    name.GetComponent<LayoutElement>().flexibleWidth = 1;
                    Ui.Label(row, pl.Ready ? "ГОТОВ" : "ждёт", 34, pl.Ready ? Ui.Good : Ui.Muted, TextAnchor.MiddleRight, FontStyle.Bold);
                }
                else
                {
                    Ui.Dot(row, 110, Ui.Card);
                    var wait = Ui.Label(row, "Ждём друга…", 40, Ui.Muted, TextAnchor.MiddleLeft);
                    wait.GetComponent<LayoutElement>().flexibleWidth = 1;
                }
            }
            Ui.Flex(p);
            bool ready = meReady;
            var b = Ui.Button(p, ready ? "НЕ ГОТОВ" : "ГОТОВ", () => _net.Send(new SetRoomReady { Ready = !ready }), ready ? Ui.Style.Secondary : Ui.Style.Primary);
            b.interactable = r.Players.Count == 2 || ready;
            Ui.Button(p, "Покинуть комнату", () => { _net.Send(new LeaveRoom()); _room = null; ShowHome(); }, Ui.Style.Ghost, 110);
        }

        void ShowProfile()
        {
            var p = NewPage(View.Profile);
            var pr = _profile;
            int avatar = pr.Avatar, marker = pr.MarkerId;

            var head = Ui.Row(p, 200);
            head.GetComponent<HorizontalLayoutGroup>().childForceExpandWidth = false;
            RectTransform ava = null;
            var avaButton = Ui.Button(head, "", () =>
            {
                avatar = (avatar + 1) % 8;
                ava.GetComponent<Image>().color = Ui.AvatarColor(avatar);
            }, Ui.Style.Ghost, 180);
            avaButton.GetComponent<LayoutElement>().preferredWidth = 180;
            Ui.Clear(avaButton.transform);
            ava = Ui.Stretch(Ui.Avatar(avaButton.transform, avatar, pr.Nickname, 180));
            var nick = Ui.Input(head, "Ник", pr.Nickname);
            nick.characterLimit = 16;
            nick.GetComponent<LayoutElement>().flexibleWidth = 1;

            var stats = Ui.Row(p, 180);
            Ui.Tile(stats, pr.Rating.ToString(), "рейтинг", Ui.Blue);
            Ui.Tile(stats, pr.Level.ToString(), "уровень");
            Ui.Tile(stats, pr.Wins.ToString(), "побед");
            Ui.Tile(stats, pr.WinRatePercent + "%", "побед из " + pr.Matches);

            var mk = Ui.Row(p, 120);
            Text markerLabel = null;
            Ui.Chip(mk, "‹", false, () => { marker = (marker + Core.Vision.MarkerDictionary.Count - 1) % Core.Vision.MarkerDictionary.Count; markerLabel.text = "Маркер №" + marker; })
                .GetComponent<LayoutElement>().preferredWidth = 120;
            markerLabel = Ui.Label(mk, "Маркер №" + marker, 40, Ui.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Chip(mk, "›", false, () => { marker = (marker + 1) % Core.Vision.MarkerDictionary.Count; markerLabel.text = "Маркер №" + marker; })
                .GetComponent<LayoutElement>().preferredWidth = 120;
            Ui.Button(p, "Показать маркер", () => ShowMarker(marker), Ui.Style.Secondary, 110);

            Ui.Label(p, "Последние матчи", 34, Ui.Muted, TextAnchor.MiddleLeft);
            _historyBox = Ui.Rect("History", p);
            var col = _historyBox.gameObject.AddComponent<VerticalLayoutGroup>();
            col.spacing = 10; col.childControlWidth = col.childControlHeight = true; col.childForceExpandHeight = false;
            _historyBox.gameObject.AddComponent<LayoutElement>().flexibleHeight = 1;
            Ui.Label(_historyBox, "Загрузка…", 32, Ui.Muted);
            _net.Send(new GetHistory());

            Ui.Button(p, "СОХРАНИТЬ", () =>
            {
                _net.Send(new UpdateProfile { Nickname = nick.text.Trim(), Avatar = avatar, MarkerId = marker });
                ShowHome();
            });
            BackButton(p, ShowHome);
        }

        void FillHistory(History h)
        {
            if (_historyBox == null) return;
            Ui.Clear(_historyBox);
            if (h.Entries == null || h.Entries.Count == 0) { Ui.Label(_historyBox, "Матчей пока нет", 32, Ui.Muted); return; }
            for (int i = 0; i < h.Entries.Count && i < 6; i++)
            {
                var e = h.Entries[i];
                var row = Ui.Row(_historyBox, 90);
                row.GetComponent<HorizontalLayoutGroup>().childForceExpandWidth = false;
                Color c = e.Result == "win" ? Ui.Blue : e.Result == "loss" ? Ui.Orange : Ui.Muted;
                Ui.Label(row, e.Result == "win" ? "ПОБЕДА" : e.Result == "loss" ? "ПОРАЖЕНИЕ" : "НИЧЬЯ", 30, c, TextAnchor.MiddleLeft, FontStyle.Bold)
                    .GetComponent<LayoutElement>().preferredWidth = 260;
                Ui.Label(row, $"{e.RoundsWon}:{e.RoundsLost}  vs {e.Opponent}", 32, Ui.Ink, TextAnchor.MiddleLeft)
                    .GetComponent<LayoutElement>().flexibleWidth = 1;
                Ui.Label(row, Signed(e.RatingDelta), 32, c, TextAnchor.MiddleRight, FontStyle.Bold);
            }
        }

        void ShowMarker(int id)
        {
            var p = NewPage(View.Other);
            Ui.Label(p, "Маркер №" + id, 56, Ui.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
            var img = Ui.Picture(p, 760, Color.white);
            var tex = MarkerTexture.Create(id);
            img.sprite = Sprite.Create(tex, new UnityEngine.Rect(0, 0, tex.width, tex.height), new Vector2(0.5f, 0.5f));
            Ui.Label(p, "Распечатайте: чёрный квадрат 18 × 18 см, белые поля не обрезайте. Закрепите на груди — соперник целится сюда.", 32, Ui.Muted);
            Ui.Flex(p);
            BackButton(p, ShowProfile);
        }

        void ShowResult(MatchEnded e)
        {
            bool won = e.Winner == e.You, draw = e.Winner < 0;
            var p = NewPage(View.Result);
            var me = e.Fighters[e.You];
            var foe = e.Fighters[1 - e.You];
            Ui.Flex(p);
            Ui.Label(p, e.Reason == EndReason.Cancelled ? "МАТЧ ОТМЕНЁН" : won ? "ПОБЕДА" : draw ? "НИЧЬЯ" : "ПОРАЖЕНИЕ", 110,
                won ? Ui.Blue : draw ? Ui.Ink : Ui.Orange, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Label(p, ReasonText(e.Reason), 34, Ui.Muted);

            // Faces and the round score: you on the left in blue, the opponent on the right in orange.
            var vs = Ui.Row(p, 200);
            var left = Ui.Rect("You", vs);
            Ui.At(Ui.Avatar(left, me.Card.Avatar, me.Card.Nickname, 150), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(150, 150));
            Ui.Label(vs, $"<color={Ui.Html(Ui.Blue)}>{me.RoundsWon}</color> : <color={Ui.Html(Ui.Orange)}>{foe.RoundsWon}</color>", 110, Ui.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
            var right = Ui.Rect("Foe", vs);
            Ui.At(Ui.Avatar(right, foe.Card.Avatar, foe.Card.Nickname, 150), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(150, 150));

            var stats = Ui.Row(p, 180);
            Ui.Tile(stats, $"{me.Hits}/{me.Shots}", "попаданий");
            Ui.Tile(stats, (me.Shots == 0 ? 0 : Mathf.RoundToInt(100f * me.Hits / me.Shots)) + "%", "точность");
            Ui.Tile(stats, me.Crits.ToString(), "критов", Ui.Red);
            Ui.Tile(stats, me.Blocks.ToString(), "блоков", Ui.Blue);
            Ui.Label(p, $"Урон {me.DamageDealt}  ·  Время боя {e.DurationMs / 60000}:{e.DurationMs / 1000 % 60:00}", 32, Ui.Muted);
            if (e.Rated) Ui.Label(p, $"Рейтинг {Signed(e.RatingDelta)}   ·   Опыт +{e.XpGained}", 46, e.RatingDelta >= 0 ? Ui.Good : Ui.Orange, TextAnchor.MiddleCenter, FontStyle.Bold);
            else if (e.XpGained > 0) Ui.Label(p, $"Матч с другом без рейтинга  ·  Опыт +{e.XpGained}", 34, Ui.Muted);
            if (!e.Saved && e.Reason != EndReason.Cancelled) Ui.Label(p, "Статистика ещё сохраняется на сервере", 28, Ui.Muted);
            Ui.Flex(p);
            Ui.Button(p, "ЕЩЁ РАЗ", PlayAgain);
            Ui.Button(p, "В меню", () => { if (_room != null) { _net.Send(new LeaveRoom()); _room = null; } ShowHome(); }, Ui.Style.Ghost, 110);
        }

        void PlayAgain()
        {
            if (_lastMode == Mode.Room && _room != null) ShowRoom(_room);
            else FindNearby(Prefs.Radius);
        }

        // ───── match ─────

        void EnterMatch()
        {
            StopTraining(false);
            Session.enabled = true;
            _combat.ResetMatch();
            Ui.Clear(_pages);
            _view = View.Match;
            _countdown = null; _deadline = 0; _historyBox = null;
            _hud = new MatchHud(_pages, _net, _combat, Markers);
        }

        void ExitMatch()
        {
            Session.enabled = false;
            _match = null;
            _hud = null;
        }

        // ───── training ─────

        void StartTraining()
        {
            StopTraining(false);
            Ui.Clear(_pages);
            _view = View.Training;
            _countdown = null; _deadline = 0; _historyBox = null; _hud = null;
            Session.enabled = true;
            _training = new TrainingMode(_pages, ArCamera, ShowTrainingResult, () => StopTraining());
        }

        void StopTraining(bool goHome = true)
        {
            if (_training == null) return;
            _training.Dispose();
            _training = null;
            Session.enabled = false;
            if (goHome) { if (_profile != null) ShowHome(); else ShowConnecting(); }
        }

        void ShowTrainingResult(TrainingRange r)
        {
            StopTraining(false);
            bool record = r.Score > Prefs.BestTraining;
            if (record) Prefs.BestTraining = r.Score;
            var p = NewPage(View.Result);
            Ui.Flex(p);
            Ui.Label(p, record ? "НОВЫЙ РЕКОРД" : "ТРЕНИРОВКА", 84, record ? Ui.Orange : Ui.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Label(p, r.Score.ToString(), 160, Ui.Blue, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Label(p, "очков  ·  рекорд " + Prefs.BestTraining, 34, Ui.Muted);
            Ui.Space(p, 30);
            var stats = Ui.Row(p, 180);
            Ui.Tile(stats, r.Destroyed.ToString(), "дронов");
            Ui.Tile(stats, (r.Shots == 0 ? 0 : Mathf.RoundToInt(100f * r.Hits / r.Shots)) + "%", "точность");
            Ui.Tile(stats, r.BestCombo.ToString(), "лучшая серия", Ui.Orange);
            Ui.Label(p, "Тренировка идёт на телефоне и не влияет на рейтинг.", 28, Ui.Muted);
            Ui.Flex(p);
            Ui.Button(p, "ЕЩЁ РАЗ", StartTraining);
            Ui.Button(p, "В меню", () => { if (_profile != null) ShowHome(); else ShowConnecting(); }, Ui.Style.Ghost, 110);
        }

        // ───── helpers ─────

        void Toast(string text)
        {
            _toast.text = text;
            _toastUntil = Time.unscaledTime + 3.5f;
        }

        static string ReasonText(EndReason r)
        {
            switch (r)
            {
                case EndReason.Rounds: return "Решили раунды";
                case EndReason.Forfeit: return "Игрок покинул матч";
                case EndReason.Disconnect: return "Игрок не вернулся в сеть";
                case EndReason.Cancelled: return "Бой не начался, ничего не засчитано";
                case EndReason.PauseTimeout: return "Пауза длилась слишком долго";
                default: return "";
            }
        }

        static string Signed(int v) => v > 0 ? "+" + v : v.ToString();
    }
}
