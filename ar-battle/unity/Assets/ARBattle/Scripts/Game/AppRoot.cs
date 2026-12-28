using System;
using System.Collections.Generic;
using ARBattle.Client;
using ARBattle.Core;
using ARBattle.Core.Protocol;
using ARBattle.Core.Tracking;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.XR.ARFoundation;

namespace ARBattle.Game
{
    /// <summary>The whole app: screens, server messages and the match HUD.</summary>
    public sealed class AppRoot : MonoBehaviour
    {
        public ARSession Session;
        public MarkerCamera Markers;
        public Camera ArCamera;

        enum View { Login, Connecting, Lobby, Searching, Invite, Room, Match, Result, Other }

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

        RectTransform _pages;
        Text _status, _toast;
        float _toastUntil;
        View _view;
        LinkState _lastLink;

        Profile _profile;
        int _radius = 100;
        string _inviteId;
        float _deadline; // realtime when the current search or invite expires
        Text _countdown;

        MatchState _match;
        float _matchAt; // realtime when _match arrived
        Hud _hud;

        sealed class Hud
        {
            public Text Top, Center, Ammo, Feedback, Crosshair, Opponent;
            public RectTransform MyHealth, FoeHealth, MarkerBox;
            public Button Fire, Reload, Ready, Pause;
            public float FeedbackUntil;
        }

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
            var overlay = Ui.Stretch(Ui.Rect("Overlay", canvas.transform));
            _status = Ui.Label(overlay, "", 34, Color.white);
            Place(_status.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, -60), 90);
            _status.gameObject.AddComponent<Outline>();
            _toast = Ui.Label(overlay, "", 40, Color.white);
            Place(_toast.rectTransform, new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 420), 200);
            _toast.gameObject.AddComponent<Outline>().effectDistance = new Vector2(2, -2);

            if (_net.CanConnect) Connect(); else ShowLogin();
        }

        void OnDestroy() => _net?.Dispose();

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
            if (link == LinkState.Online) _status.text = _view == View.Match && _net.RttMs >= 0 ? _net.RttMs + " мс" : "";
            else if (link == LinkState.Rejected || _view == View.Login || _view == View.Other) _status.text = "";
            else _status.text = "Нет связи с сервером…" + (_net.LastError != null ? "\n" + _net.LastError : "");
            _toast.enabled = Time.unscaledTime < _toastUntil;

            if (_countdown != null && _deadline > 0)
                _countdown.text = Mathf.Max(0, Mathf.CeilToInt(_deadline - Time.realtimeSinceStartup)) + " с";

            if (_view == View.Match && _match != null) UpdateHud();
        }

        void OnApplicationPause(bool paused)
        {
            // A phone in a pocket must not be shot at: tell the server before Android suspends the app.
            if (paused && _match != null && (_match.Phase == MatchPhase.Live || _match.Phase == MatchPhase.Countdown))
                _net.Send(new SafetyPause { Paused = true, Reason = "background" });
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
                    if (!w.InMatch && _match == null) ShowLobby();
                    break;
                case ProfileChanged p:
                    _profile = p.Profile;
                    if (_view == View.Lobby) ShowLobby();
                    break;
                case ErrorMessage e:
                    Toast(Errors.TryGetValue(e.Code ?? "", out var text) ? text : e.Text);
                    break;
                case SearchStarted s: ShowSearching(s); break;
                case SearchEnded s:
                    if (s.Reason != "cancelled" && s.Reason != "matched") Toast(s.Reason == "timeout" ? "Рядом никого не нашлось" : "Поиск остановлен");
                    if (_view == View.Searching) ShowLobby();
                    break;
                case Invite i: ShowInvite(i); break;
                case InviteClosed c:
                    if (_view == View.Invite && c.InviteId == _inviteId)
                    {
                        if (c.Reason != "accepted") Toast("Приглашение закрыто");
                        ShowLobby();
                    }
                    break;
                case RoomState r: ShowRoom(r); break;
                case RoomClosed _:
                    Toast("Комната закрыта");
                    if (_view == View.Room) ShowLobby();
                    break;
                case MatchState s:
                    if (_match == null || _match.MatchId != s.MatchId) EnterMatch();
                    _match = s;
                    _matchAt = Time.realtimeSinceStartup;
                    _combat.SetOpponentMarker(s.Fighters[1 - s.You].MarkerId);
                    break;
                case ShotFired f: OnShot(f.Shot); break;
                case MatchEnded e: ExitMatch(); ShowResult(e); break;
                case History h: ShowHistory(h); break;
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

        // ───── pages ─────

        RectTransform NewPage(View view, string title, bool opaque = true)
        {
            Ui.Clear(_pages);
            _view = view;
            _countdown = null;
            _deadline = 0;
            _hud = null;
            var page = Ui.Page(_pages, view.ToString(), opaque);
            if (title != null) Ui.Label(page, title, 64, Color.white, TextAnchor.MiddleCenter, FontStyle.Bold);
            return page;
        }

        void ShowLogin()
        {
            var p = NewPage(View.Login, "AR BATTLE");
            Ui.Label(p, "Вход в аккаунт", 40, Ui.Muted);
            var email = Ui.Input(p, "Email", "", InputField.ContentType.EmailAddress);
            var password = Ui.Input(p, "Пароль", "", InputField.ContentType.Password);
            Ui.Button(p, "Войти", () => SignIn(() => _net.Auth.Login(email.text, password.text)));
            Ui.Button(p, "Зарегистрироваться", () => SignIn(() => _net.Auth.Register(email.text, password.text)), Ui.Card);
            Ui.Button(p, "Играть как гость", () => SignIn(() => _net.Auth.LoginAsGuest()), Ui.Card);
            Ui.Button(p, "Сервер", ShowSettings, Ui.Card, 100);
        }

        async void SignIn(Func<System.Threading.Tasks.Task> action)
        {
            try { await action(); Connect(); }
            catch (AuthException e) { Toast(e.Message); }
        }

        void ShowConnecting()
        {
            var p = NewPage(View.Connecting, "AR BATTLE");
            Ui.Label(p, "Подключение к серверу…", 44, Ui.Muted);
            Ui.Label(p, _cfg.ServerUrl, 34, Ui.Muted);
            Ui.Button(p, "Изменить сервер", ShowSettings, Ui.Card);
        }

        void ShowSettings()
        {
            var p = NewPage(View.Other, "Сервер");
            Ui.Label(p, "Адрес вида ws://192.168.1.10:5000/ws", 34, Ui.Muted);
            var url = Ui.Input(p, "ws://…", _cfg.ServerUrl, InputField.ContentType.Standard);
            Ui.Button(p, "Сохранить и подключиться", () => { _cfg.ServerUrl = url.text; Connect(); });
            Ui.Space(p, 30);
            Ui.Label(p, "Если жёлтая рамка в бою не совпадает с маркером, а уезжает зеркально вверх или вниз, переверните изображение камеры.", 30, Ui.Muted);
            Ui.Button(p, _cfg.FlipImageY ? "Изображение перевёрнуто: да" : "Изображение перевёрнуто: нет", () =>
            {
                _cfg.FlipImageY = !_cfg.FlipImageY;
                Markers.FlipImageY = _cfg.FlipImageY;
                ShowSettings();
            }, Ui.Card);
            if (!_cfg.IsDev && !_net.CanConnect) Ui.Button(p, "Назад", ShowLogin, Ui.Card);
        }

        void ShowLobby()
        {
            if (_profile == null) { ShowConnecting(); return; }
            var p = NewPage(View.Lobby, "AR BATTLE");
            var pr = _profile;
            Ui.Label(p, pr.Nickname, 52, Color.white, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Label(p, $"Уровень {pr.Level} · Рейтинг {pr.Rating}", 38, Ui.Muted);
            Ui.Label(p, $"Победы {pr.Wins} · Поражения {pr.Losses} · Ничьи {pr.Draws} · {pr.WinRatePercent}%", 34, Ui.Muted);
            Ui.Space(p, 20);

            Ui.Button(p, "Найти соперника рядом", () =>
                WithLocation(true, fix => _net.Send(new FindMatch { RadiusM = _radius, Location = fix })));
            var row = Ui.Row(p, 110);
            foreach (int r in new[] { 100, 200, 300 })
            {
                int radius = r;
                Ui.Button(row, r + " м", () => { _radius = radius; ShowLobby(); }, _radius == r ? Ui.Good : Ui.Card, 110);
            }
            Ui.Space(p, 10);
            Ui.Button(p, "Создать комнату", () => WithLocation(false, fix => _net.Send(new CreateRoom { Location = fix })), Ui.Card);
            var join = Ui.Row(p, 130);
            var code = Ui.Input(join, "Код комнаты");
            code.characterValidation = InputField.CharacterValidation.Alphanumeric;
            Ui.Button(join, "Войти", () =>
                WithLocation(false, fix => _net.Send(new JoinRoom { Code = code.text, Location = fix })), Ui.Card, 130);
            Ui.Space(p, 10);
            var more = Ui.Row(p, 120);
            Ui.Button(more, "Маркер", ShowMarker, Ui.Card, 120);
            Ui.Button(more, "Профиль", ShowProfile, Ui.Card, 120);
            Ui.Button(more, "История", () => { _net.Send(new GetHistory()); ShowHistory(null); }, Ui.Card, 120);
            var last = Ui.Row(p, 100);
            Ui.Button(last, "Сервер", ShowSettings, Ui.Card, 100);
            if (!_cfg.IsDev)
                Ui.Button(last, "Выйти", () => { _net.Disconnect(); _net.Auth.SignOut(); _profile = null; ShowLogin(); }, Ui.Card, 100);
        }

        void ShowSearching(SearchStarted s)
        {
            var p = NewPage(View.Searching, "Поиск соперника");
            Ui.Label(p, $"Ищем игрока в радиусе {s.RadiusM} м.\nМестоположение соперника вам не показывается.", 40, Ui.Muted);
            _countdown = Ui.Label(p, "", 80, Color.white, TextAnchor.MiddleCenter, FontStyle.Bold);
            _deadline = Time.realtimeSinceStartup + s.TimeoutMs / 1000f;
            Ui.Button(p, "Отменить", () => _net.Send(new CancelFind()), Ui.Card);
        }

        void ShowInvite(Invite i)
        {
            var p = NewPage(View.Invite, "Соперник найден");
            _inviteId = i.InviteId;
            Ui.Picture(p, 160, AvatarColor(i.Opponent.Avatar));
            Ui.Label(p, i.Opponent.Nickname, 56, Color.white, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Label(p, $"Уровень {i.Opponent.Level} · Рейтинг {i.Opponent.Rating}", 40, Ui.Muted);
            _countdown = Ui.Label(p, "", 60, Color.white);
            _deadline = Time.realtimeSinceStartup + i.TimeoutMs / 1000f;
            Ui.Button(p, "Принять бой", () => _net.Send(new RespondInvite { InviteId = i.InviteId, Accept = true }), Ui.Good);
            Ui.Button(p, "Отказаться", () => _net.Send(new RespondInvite { InviteId = i.InviteId, Accept = false }), Ui.Card);
        }

        void ShowRoom(RoomState r)
        {
            var p = NewPage(View.Room, "Комната");
            Ui.Label(p, r.Code, 110, Ui.Accent, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Label(p, "Сообщите код сопернику", 36, Ui.Muted);
            bool meReady = false;
            for (int i = 0; i < r.Players.Count; i++)
            {
                var pl = r.Players[i];
                if (i == r.You) meReady = pl.Ready;
                Ui.Label(p, (pl.Ready ? "✓ " : "… ") + pl.Card.Nickname + (i == r.You ? " (вы)" : "") + $" · ур. {pl.Card.Level}",
                    44, pl.Ready ? Ui.Good : Color.white);
            }
            if (r.Players.Count < 2) Ui.Label(p, "Ждём второго игрока…", 40, Ui.Muted);
            bool ready = meReady;
            Ui.Button(p, ready ? "Не готов" : "Готов", () => _net.Send(new SetRoomReady { Ready = !ready }), ready ? Ui.Card : Ui.Good);
            Ui.Button(p, "Покинуть комнату", () => { _net.Send(new LeaveRoom()); ShowLobby(); }, Ui.Card);
        }

        void ShowMarker()
        {
            var p = NewPage(View.Other, "Ваш маркер №" + _profile.MarkerId);
            var img = Ui.Picture(p, 760, Color.white);
            var tex = MarkerTexture.Create(_profile.MarkerId);
            img.sprite = Sprite.Create(tex, new Rect(0, 0, tex.width, tex.height), new Vector2(0.5f, 0.5f));
            Ui.Label(p, "Распечатайте так, чтобы чёрный квадрат был 18 × 18 см, и закрепите на груди. " +
                        "Соперник целится в этот маркер.", 36, Ui.Muted);
            Ui.Button(p, "Назад", ShowLobby, Ui.Card);
        }

        void ShowProfile()
        {
            var p = NewPage(View.Other, "Профиль");
            int avatar = _profile.Avatar, marker = _profile.MarkerId;
            var nick = Ui.Input(p, "Ник", _profile.Nickname);
            nick.characterLimit = 16;
            var pic = Ui.Picture(p, 140, AvatarColor(avatar));
            Button av = null, mk = null;
            av = Ui.Button(p, "Аватар " + (avatar + 1), () =>
            {
                avatar = (avatar + 1) % 8; pic.color = AvatarColor(avatar); Ui.SetText(av, "Аватар " + (avatar + 1));
            }, Ui.Card);
            mk = Ui.Button(p, "Маркер №" + marker, () =>
            {
                marker = (marker + 1) % Core.Vision.MarkerDictionary.Count; Ui.SetText(mk, "Маркер №" + marker);
            }, Ui.Card);
            Ui.Button(p, "Сохранить", () =>
            {
                _net.Send(new UpdateProfile { Nickname = nick.text.Trim(), Avatar = avatar, MarkerId = marker });
                ShowLobby();
            });
            Ui.Button(p, "Назад", ShowLobby, Ui.Card);
        }

        void ShowHistory(History h)
        {
            var p = NewPage(View.Other, "История матчей");
            if (h == null) Ui.Label(p, "Загрузка…", 40, Ui.Muted);
            else if (h.Entries == null || h.Entries.Count == 0) Ui.Label(p, "Матчей пока нет", 40, Ui.Muted);
            else
                for (int i = 0; i < h.Entries.Count && i < 12; i++)
                {
                    var e = h.Entries[i];
                    string result = e.Result == "win" ? "Победа" : e.Result == "loss" ? "Поражение" : "Ничья";
                    var when = DateTimeOffset.FromUnixTimeMilliseconds(e.EndedAtUnixMs).ToLocalTime();
                    Ui.Label(p, $"{when:dd.MM HH:mm} · {result} vs {e.Opponent} · {e.Hits}/{e.Shots} · {Signed(e.RatingDelta)}",
                        34, e.Result == "win" ? Ui.Good : e.Result == "loss" ? Ui.Accent : Color.white, TextAnchor.MiddleLeft);
                }
            Ui.Button(p, "Назад", ShowLobby, Ui.Card);
        }

        void ShowResult(MatchEnded e)
        {
            string title = e.Winner == e.You ? "ПОБЕДА" : e.Winner < 0 ? "НИЧЬЯ" : "ПОРАЖЕНИЕ";
            var p = NewPage(View.Result, title);
            Ui.Label(p, ReasonText(e.Reason), 40, Ui.Muted);
            var me = e.Fighters[e.You];
            var foe = e.Fighters[1 - e.You];
            Ui.Label(p, $"Попадания: {me.Hits} из {me.Shots}", 44);
            Ui.Label(p, $"Здоровье: {me.Health} · у соперника {foe.Health}", 40, Ui.Muted);
            Ui.Label(p, $"Время: {e.DurationMs / 1000} с", 40, Ui.Muted);
            if (e.Rated) Ui.Label(p, $"Рейтинг {Signed(e.RatingDelta)} · опыт +{e.XpGained}", 46, e.RatingDelta >= 0 ? Ui.Good : Ui.Accent);
            else Ui.Label(p, "Матч без рейтинга", 40, Ui.Muted);
            if (!e.Saved) Ui.Label(p, "Статистика ещё сохраняется на сервере", 34, Ui.Muted);
            Ui.Button(p, "В лобби", ShowLobby);
        }

        // ───── match ─────

        void EnterMatch()
        {
            Session.enabled = true;
            _combat.ResetMatch();
            BuildHud();
        }

        void ExitMatch()
        {
            Session.enabled = false;
            _match = null;
        }

        void BuildHud()
        {
            var root = NewPage(View.Match, null, false);
            Destroy(root.GetComponent<VerticalLayoutGroup>());
            var h = _hud = new Hud();

            h.Top = Ui.Label(root, "", 48, Color.white, TextAnchor.MiddleCenter, FontStyle.Bold);
            Place(h.Top.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, -120), 80);
            h.MyHealth = Bar(root, "Вы", -230, Ui.Good);
            h.FoeHealth = Bar(root, "Соперник", -300, Ui.Accent);
            h.Opponent = Ui.Label(root, "", 34, Ui.Muted);
            Place(h.Opponent.rectTransform, new Vector2(0, 1), new Vector2(1, 1), new Vector2(0, -370), 60);

            h.MarkerBox = Ui.Rect("MarkerBox", root);
            h.MarkerBox.sizeDelta = new Vector2(120, 120);
            h.MarkerBox.anchorMin = h.MarkerBox.anchorMax = Vector2.zero;
            var box = h.MarkerBox.gameObject.AddComponent<Image>();
            box.color = new Color(1, 1, 0, 0.25f); box.raycastTarget = false;

            h.Crosshair = Ui.Label(root, "+", 160, Color.white, TextAnchor.MiddleCenter, FontStyle.Bold);
            Place(h.Crosshair.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, 200, 200);
            h.Crosshair.gameObject.AddComponent<Outline>();

            h.Center = Ui.Label(root, "", 52, Color.white, TextAnchor.MiddleCenter, FontStyle.Bold);
            Place(h.Center.rectTransform, new Vector2(0, 0.5f), new Vector2(1, 0.5f), new Vector2(0, 300), 300);
            h.Center.gameObject.AddComponent<Outline>();
            h.Feedback = Ui.Label(root, "", 60, Color.white, TextAnchor.MiddleCenter, FontStyle.Bold);
            Place(h.Feedback.rectTransform, new Vector2(0, 0.5f), new Vector2(1, 0.5f), new Vector2(0, -200), 100);
            h.Feedback.gameObject.AddComponent<Outline>();

            h.Ammo = Ui.Label(root, "", 46, Color.white, TextAnchor.MiddleLeft, FontStyle.Bold);
            Place(h.Ammo.rectTransform, new Vector2(0, 0), new Vector2(0.5f, 0), new Vector2(40, 470), 80);
            h.Ammo.gameObject.AddComponent<Outline>();

            h.Fire = Ui.Button(root, "ОГОНЬ", () => _combat.Fire(), Ui.Accent);
            Place((RectTransform)h.Fire.transform, new Vector2(0.5f, 0), new Vector2(1, 0), new Vector2(-40, 140), 300);
            h.Reload = Ui.Button(root, "Перезарядка", () => _net.Send(new Reload()), Ui.Card);
            Place((RectTransform)h.Reload.transform, new Vector2(0, 0), new Vector2(0.5f, 0), new Vector2(40, 290), 140);
            h.Pause = Ui.Button(root, "Пауза", () =>
            {
                var me = _match?.Fighters[_match.You];
                if (me != null) _net.Send(new SafetyPause { Paused = !me.SafetyPaused, Reason = "manual" });
            }, Ui.Card);
            Place((RectTransform)h.Pause.transform, new Vector2(0, 0), new Vector2(0.5f, 0), new Vector2(40, 130), 140);
            h.Ready = Ui.Button(root, "Готов", () => _net.Send(new Calibration { Ready = true }), Ui.Good);
            Place((RectTransform)h.Ready.transform, new Vector2(0.1f, 0), new Vector2(0.9f, 0), new Vector2(0, 140), 160);

            var leave = Ui.Button(root, "Сдаться", () => _net.Send(new LeaveMatch()), new Color(0, 0, 0, 0.5f), 90);
            Place((RectTransform)leave.transform, new Vector2(0.7f, 1), new Vector2(1, 1), new Vector2(-30, -40), 90);
        }

        RectTransform Bar(RectTransform root, string name, float y, Color color)
        {
            var back = Ui.Rect(name, root);
            Place(back, new Vector2(0.1f, 1), new Vector2(0.9f, 1), new Vector2(0, y), 44);
            back.gameObject.AddComponent<Image>().color = new Color(0, 0, 0, 0.5f);
            var fill = Ui.Rect("Fill", back);
            fill.anchorMin = Vector2.zero; fill.anchorMax = Vector2.one; fill.offsetMin = fill.offsetMax = Vector2.zero;
            fill.gameObject.AddComponent<Image>().color = color;
            var label = Ui.Label(back, name, 30, Color.white);
            Ui.Stretch(label.rectTransform);
            return fill;
        }

        void UpdateHud()
        {
            var m = _match;
            var h = _hud;
            var me = m.Fighters[m.You];
            var foe = m.Fighters[1 - m.You];
            int since = (int)((Time.realtimeSinceStartup - _matchAt) * 1000);
            bool live = m.Phase == MatchPhase.Live;
            _combat.Tick(live);

            h.MyHealth.anchorMax = new Vector2(me.Health / (float)_rules.MaxHealth, 1);
            h.FoeHealth.anchorMax = new Vector2(foe.Health / (float)_rules.MaxHealth, 1);
            h.Opponent.text = foe.Card.Nickname + (foe.Connected ? "" : " — нет связи") + (foe.SafetyPaused ? " — пауза" : "");

            int remaining = Mathf.Max(0, m.RemainingMs - (live ? since : 0));
            h.Top.text = $"{remaining / 60000}:{remaining / 1000 % 60:00}";

            int phaseLeft = Mathf.Max(0, m.PhaseLeftMs - since);
            bool tracking = ARSession.state == ARSessionState.SessionTracking;
            // The countdown is the last consent gate, so each side must actually see the other before it starts.
            bool seesFoe = _combat.State == TargetState.Detected || _combat.State == TargetState.Locked;
            switch (m.Phase)
            {
                case MatchPhase.Calibrating:
                    h.Center.text = me.Calibrated
                        ? (foe.Calibrated ? "Оба готовы" : "Ждём соперника…")
                        : !tracking ? "Медленно поведите телефоном вокруг, чтобы AR нашёл пространство"
                        : !seesFoe ? "Наденьте маркер и наведите камеру на маркер соперника"
                        : "Маркер соперника виден — жёлтая рамка должна быть на нём. Нажмите «Готов»";
                    break;
                case MatchPhase.Countdown: h.Center.text = Mathf.CeilToInt(phaseLeft / 1000f).ToString(); break;
                case MatchPhase.Paused: h.Center.text = "ПАУЗА\n" + (me.SafetyPaused ? "Нажмите «Продолжить»" : "Соперник приостановил матч"); break;
                default: h.Center.text = ""; break;
            }

            h.Ready.gameObject.SetActive(m.Phase == MatchPhase.Calibrating && !me.Calibrated);
            h.Ready.interactable = tracking && seesFoe;
            h.Fire.gameObject.SetActive(live);
            h.Reload.gameObject.SetActive(live);
            h.Pause.gameObject.SetActive(live || m.Phase == MatchPhase.Paused || m.Phase == MatchPhase.Countdown);
            Ui.SetText(h.Pause, me.SafetyPaused ? "Продолжить" : "Пауза");

            bool reloading = me.ReloadLeftMs - since > 0;
            h.Ammo.text = reloading ? "Перезарядка…" : $"Патроны {me.Ammo}/{_rules.MagazineSize}";
            h.Fire.interactable = live && !reloading && me.Ammo > 0;

            h.Crosshair.color = _combat.OnTarget ? Ui.Accent : _combat.State == TargetState.None ? Color.white : Color.yellow;
            var screen = _combat.TargetWorld.HasValue ? Markers.ToScreen(_combat.TargetWorld.Value) : null;
            h.MarkerBox.gameObject.SetActive(screen.HasValue);
            if (screen.HasValue)
            {
                var canvas = (RectTransform)h.MarkerBox.parent;
                h.MarkerBox.anchoredPosition = new Vector2(screen.Value.x / UnityEngine.Screen.width * canvas.rect.width,
                                                           screen.Value.y / UnityEngine.Screen.height * canvas.rect.height);
            }
            h.Feedback.enabled = Time.unscaledTime < h.FeedbackUntil;
        }

        void OnShot(ShotResult s)
        {
            if (_hud == null || _match == null) return;
            string text; Color color;
            if (s.Shooter == _match.You)
                switch (s.Outcome)
                {
                    case ShotOutcome.Hit: text = "ПОПАДАНИЕ −" + s.Damage; color = Ui.Good; break;
                    case ShotOutcome.Miss: text = "Промах"; color = Color.white; break;
                    case ShotOutcome.Duplicate: return;
                    default: text = "Оружие не готово"; color = Ui.Muted; break;
                }
            else if (s.Outcome == ShotOutcome.Hit)
            {
                text = "В ВАС ПОПАЛИ −" + s.Damage; color = Ui.Accent;
#if UNITY_ANDROID || UNITY_IOS
                Handheld.Vibrate();
#endif
            }
            else return;
            _hud.Feedback.text = text;
            _hud.Feedback.color = color;
            _hud.FeedbackUntil = Time.unscaledTime + 1.2f;
        }

        // ───── helpers ─────

        void Toast(string text)
        {
            _toast.text = text;
            _toastUntil = Time.unscaledTime + 3.5f;
        }

        static void Place(RectTransform r, Vector2 min, Vector2 max, Vector2 pos, float height, float width = 0)
        {
            r.anchorMin = min; r.anchorMax = max;
            // Stretched horizontally: width is an inset (0 = full span). Pivot on the anchored edge.
            r.pivot = new Vector2(0.5f, min.y);
            r.sizeDelta = new Vector2(min.x == max.x ? width : -Mathf.Abs(pos.x) * 2, height);
            if (min.x != max.x) pos.x = 0;
            r.anchoredPosition = pos;
        }

        static string ReasonText(EndReason r)
        {
            switch (r)
            {
                case EndReason.Knockout: return "Нокаут";
                case EndReason.TimeUp: return "Время вышло";
                case EndReason.Forfeit: return "Игрок сдался";
                case EndReason.Disconnect: return "Игрок отключился";
                case EndReason.Cancelled: return "Матч отменён";
                case EndReason.PauseTimeout: return "Пауза длилась слишком долго";
                default: return "";
            }
        }

        static string Signed(int v) => v > 0 ? "+" + v : v.ToString();

        static Color AvatarColor(int i) => Color.HSVToRGB((i % 8) / 8f, 0.6f, 0.9f);
    }
}
