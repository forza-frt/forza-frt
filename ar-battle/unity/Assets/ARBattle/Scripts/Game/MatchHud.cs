using System;
using System.Collections.Generic;
using ARBattle.Core;
using ARBattle.Core.Protocol;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.XR.ARFoundation;

namespace ARBattle.Game
{
    /// <summary>Round button with a progress ring: FIRE and SHIELD in a duel, FIRE in training.</summary>
    public sealed class RoundButton
    {
        public readonly RectTransform Rect;
        public readonly Press Press;
        public readonly Image Ring, Face;
        public readonly Text Big, Small;

        public RoundButton(RectTransform parent, Vector2 anchor, Vector2 pos, float size, Color color, string caption)
        {
            Rect = Ui.At(Ui.Rect("RoundButton", parent), anchor, pos, new Vector2(size, size));
            var back = Rect.gameObject.AddComponent<Image>();
            back.sprite = Ui.Circle; back.color = new Color(0, 0, 0, 0.45f); // the touch target is the whole circle
            Ring = Ui.Ring(Rect, color);
            var face = Ui.Stretch(Ui.Rect("Face", Rect), size * 0.07f);
            Face = face.gameObject.AddComponent<Image>();
            Face.sprite = Ui.Circle; Face.color = color; Face.raycastTarget = false;
            Big = Ui.Label(face, "", (int)(size * 0.3f), Ui.Background, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Stretch(Big.rectTransform).offsetMin = new Vector2(0, size * 0.12f);
            Small = Ui.Label(face, caption, (int)(size * 0.11f), Ui.Background, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Stretch(Small.rectTransform).offsetMax = new Vector2(0, -size * 0.5f);
            Press = Rect.gameObject.AddComponent<Press>();
        }

        public void SetReady(bool ready, float progress)
        {
            Ring.fillAmount = Mathf.Clamp01(progress);
            Face.color = Ui.Fade(Ring.color, ready ? 1f : 0.35f);
        }
    }

    /// <summary>
    /// The duel screen. Everything a player needs is in reach of the right thumb (fire) and the left (shield);
    /// reloading is automatic, the weapon choice has a sensible default, and the server state drives every number.
    /// </summary>
    public sealed class MatchHud
    {
        readonly GameNet _net;
        readonly Combat _combat;
        readonly MarkerCamera _markers;
        readonly GameRules _rules = new GameRules();
        readonly RectTransform _root, _safe;

        MatchState _m;
        float _at; // realtime when _m arrived
        int _roundsSeen;

        Text _timer, _banner, _sub, _ping, _feedback, _myHp, _foeHp, _chargeText, _weaponText, _targetName, _targetTag;
        RectTransform _myBar, _foeBar, _chargeBar, _bracket, _targetBar;
        Image _vignette, _shieldTint, _crossDot;
        readonly Image[] _cross = new Image[4];
        readonly List<Image> _pips = new List<Image>();
        readonly List<Image> _corners = new List<Image>();
        RectTransform _pipRow;
        RoundButton _fire, _shield;
        UnityEngine.UI.Button _overdrive, _ready, _pause;
        GameObject _picker, _confirm, _chargeRow;
        readonly Dictionary<string, Image> _weaponCards = new Dictionary<string, Image>();
        float _feedbackUntil, _vignetteUntil, _hitUntil;

        public MatchHud(RectTransform pages, GameNet net, Combat combat, MarkerCamera markers)
        {
            _net = net; _combat = combat; _markers = markers;
            _root = Ui.Stretch(Ui.Rect("Match", pages));
            _vignette = Ui.Stretch(Ui.Rect("Hurt", _root)).gameObject.AddComponent<Image>();
            _vignette.color = Ui.None; _vignette.raycastTarget = false;
            _shieldTint = Ui.Stretch(Ui.Rect("ShieldTint", _root)).gameObject.AddComponent<Image>();
            _shieldTint.color = Ui.None; _shieldTint.raycastTarget = false;
            BuildTarget();
            BuildCrosshair();
            _safe = Ui.Rect("Safe", _root);
            _safe.gameObject.AddComponent<SafeArea>();
            BuildTop();
            BuildCenterText();
            BuildControls();
            BuildPicker();
            BuildConfirm();
            // Your last weapon is picked for you; changing it is optional.
            _net.Send(new SetLoadout { Weapon = Prefs.Weapon });
        }

        // ───── layout ─────

        void BuildTop()
        {
            var close = Ui.Button(_safe, "×", () => _confirm.SetActive(true), Ui.Style.Secondary, 0);
            Ui.At((RectTransform)close.transform, new Vector2(0, 1), new Vector2(36, -30), new Vector2(110, 110));
            close.GetComponentInChildren<Text>().fontSize = 64;
            _pause = Ui.Button(_safe, "II", TogglePause, Ui.Style.Secondary, 0);
            Ui.At((RectTransform)_pause.transform, new Vector2(1, 1), new Vector2(-36, -30), new Vector2(110, 110));

            _timer = Ui.Overlay(_safe, "", 60);
            Ui.At(_timer.rectTransform, new Vector2(0.5f, 1), new Vector2(0, -26), new Vector2(300, 80));
            _pipRow = Ui.Row(_safe, 30, 18);
            _pipRow.GetComponent<HorizontalLayoutGroup>().childForceExpandWidth = false;
            Ui.At(_pipRow, new Vector2(0.5f, 1), new Vector2(0, -112), new Vector2(200, 30));
            _ping = Ui.Overlay(_safe, "", 26, Ui.Muted, FontStyle.Normal);
            Ui.At(_ping.rectTransform, new Vector2(1, 1), new Vector2(-36, -150), new Vector2(200, 40));

            _myBar = HealthBar(new Vector2(0, 1), new Vector2(36, -180), Ui.Blue, out _myHp);
            _foeBar = HealthBar(new Vector2(1, 1), new Vector2(-36, -180), Ui.Orange, out _foeHp);
        }

        RectTransform HealthBar(Vector2 anchor, Vector2 pos, Color color, out Text label)
        {
            var box = Ui.At(Ui.Rect("Health", _safe), anchor, pos, new Vector2(470, 96));
            label = Ui.Overlay(box, "", 32, Ui.Ink);
            label.alignment = anchor.x < 0.5f ? TextAnchor.UpperLeft : TextAnchor.UpperRight;
            Ui.Stretch(label.rectTransform);
            var back = Ui.Panel(box, new Color(0, 0, 0, 0.5f), true, "Back").rectTransform;
            Ui.Band(back, 0, 0, 34);
            var fill = Ui.Panel(back, color, true, "Fill").rectTransform;
            fill.anchorMin = Vector2.zero; fill.anchorMax = Vector2.one;
            fill.offsetMin = fill.offsetMax = Vector2.zero;
            // The opponent's bar drains towards the centre, like a fighting game.
            fill.pivot = new Vector2(anchor.x, 0.5f);
            return fill;
        }

        void BuildCrosshair()
        {
            var c = Ui.At(Ui.Rect("Crosshair", _root), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(120, 120));
            var arms = new[] { new Vector2(0, 34), new Vector2(0, -34), new Vector2(34, 0), new Vector2(-34, 0) };
            for (int i = 0; i < 4; i++)
            {
                var a = Ui.Panel(c, Ui.Ink, false, "Arm").rectTransform;
                Ui.At(a, new Vector2(0.5f, 0.5f), arms[i], i < 2 ? new Vector2(6, 30) : new Vector2(30, 6));
                a.gameObject.AddComponent<Outline>().effectColor = new Color(0, 0, 0, 0.6f);
                _cross[i] = a.GetComponent<Image>();
            }
            _crossDot = Ui.Dot(c, 12, Ui.Ink);
            Ui.At(_crossDot.rectTransform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(12, 12));
        }

        void BuildTarget()
        {
            _bracket = Ui.At(Ui.Rect("Target", _root), Vector2.zero, Vector2.zero, new Vector2(200, 200));
            _bracket.pivot = new Vector2(0.5f, 0.5f);
            // Four neon corners: a hologram frame rather than a box that hides the person.
            var corners = new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(1, 1) };
            foreach (var k in corners)
                for (int j = 0; j < 2; j++)
                {
                    var bar = Ui.Panel(_bracket, Ui.Orange, false, "Corner").rectTransform;
                    bar.anchorMin = bar.anchorMax = bar.pivot = k;
                    bar.sizeDelta = j == 0 ? new Vector2(54, 8) : new Vector2(8, 54);
                    bar.anchoredPosition = Vector2.zero;
                    _corners.Add(bar.GetComponent<Image>());
                }
            _targetName = Ui.Overlay(_bracket, "", 30, Ui.Ink);
            Ui.At(_targetName.rectTransform, new Vector2(0.5f, 1), new Vector2(0, 74), new Vector2(500, 40));
            var back = Ui.Panel(_bracket, new Color(0, 0, 0, 0.55f), true, "HpBack").rectTransform;
            Ui.At(back, new Vector2(0.5f, 1), new Vector2(0, 26), new Vector2(220, 16));
            _targetBar = Ui.Panel(back, Ui.Orange, true, "Hp").rectTransform;
            _targetBar.anchorMin = Vector2.zero; _targetBar.anchorMax = Vector2.one; _targetBar.offsetMin = _targetBar.offsetMax = Vector2.zero;
            _targetTag = Ui.Overlay(_bracket, "", 26, Ui.Orange);
            Ui.At(_targetTag.rectTransform, new Vector2(0.5f, 0), new Vector2(0, -50), new Vector2(400, 40));
        }

        void BuildCenterText()
        {
            _banner = Ui.Overlay(_safe, "", 110);
            Ui.Band(_banner.rectTransform, 0.5f, 380, 140, 40);
            _sub = Ui.Overlay(_safe, "", 38, Ui.Ink, FontStyle.Normal);
            Ui.Band(_sub.rectTransform, 0.5f, 250, 140, 70);
            _feedback = Ui.Overlay(_root, "", 58, Ui.Ink);
            Ui.At(_feedback.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0, -150), new Vector2(700, 80));
        }

        void BuildControls()
        {
            _fire = new RoundButton(_safe, new Vector2(1, 0), new Vector2(-50, 170), 330, Ui.Orange, "ОГОНЬ");
            _fire.Press.Down = () => FireOnce();
            _shield = new RoundButton(_safe, new Vector2(0, 0), new Vector2(60, 190), 210, Ui.Blue, "ЩИТ");
            _shield.Big.text = "◊";
            _shield.Press.Down = () => _net.Send(new UseShield());

            _overdrive = Ui.Button(_safe, "OVERDRIVE", () => _net.Send(new UseOverdrive()), Ui.Style.Accent, 0);
            Ui.At((RectTransform)_overdrive.transform, new Vector2(1, 0), new Vector2(-50, 530), new Vector2(330, 110));

            _chargeRow = Ui.Rect("Charge", _safe).gameObject;
            var row = Ui.At((RectTransform)_chargeRow.transform, new Vector2(0.5f, 0), new Vector2(-20, 70), new Vector2(380, 70));
            _chargeText = Ui.Overlay(row, "", 26, Ui.Muted, FontStyle.Bold);
            Ui.Band(_chargeText.rectTransform, 1, 0, 34);
            var back = Ui.Panel(row, new Color(0, 0, 0, 0.5f), true, "Back").rectTransform;
            Ui.Band(back, 0, 6, 16);
            _chargeBar = Ui.Panel(back, Ui.Orange, true, "Fill").rectTransform;
            _chargeBar.anchorMin = Vector2.zero; _chargeBar.offsetMin = _chargeBar.offsetMax = Vector2.zero; _chargeBar.pivot = new Vector2(0, 0.5f);

            _weaponText = Ui.Overlay(_safe, "", 30, Ui.Muted);
            Ui.At(_weaponText.rectTransform, new Vector2(1, 0), new Vector2(-50, 120), new Vector2(330, 44));

            _ready = Ui.Button(_safe, "ГОТОВ", () => _net.Send(new Calibration { Ready = true }), Ui.Style.Primary, 0);
            Ui.Band((RectTransform)_ready.transform, 0, 60, 150, 70);
        }

        void BuildPicker()
        {
            var box = Ui.Band(Ui.Rect("Weapons", _safe), 0, 240, 300, 40);
            _picker = box.gameObject;
            var row = box.gameObject.AddComponent<HorizontalLayoutGroup>();
            row.spacing = 18; row.childControlWidth = row.childControlHeight = true; row.childForceExpandWidth = row.childForceExpandHeight = true;
            foreach (var w in Weapons.All)
            {
                var id = w.Id;
                var card = Ui.Button(box, "", () => { Prefs.Weapon = id; _net.Send(new SetLoadout { Weapon = id }); }, Ui.Style.Secondary, 280);
                Ui.Clear(card.transform);
                var col = card.gameObject.AddComponent<VerticalLayoutGroup>();
                col.childAlignment = TextAnchor.MiddleCenter; col.childControlHeight = col.childControlWidth = true;
                col.childForceExpandHeight = false; col.padding = new RectOffset(8, 8, 18, 18);
                Ui.Label(card.transform, w.Name, 40, Ui.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
                Ui.Label(card.transform, w.Role, 26, Ui.Muted);
                Ui.Label(card.transform, $"{w.Damage} урона · {w.Magazine} зар.", 26, Ui.Muted);
                _weaponCards[id] = card.GetComponent<Image>();
            }
        }

        void BuildConfirm()
        {
            var shade = Ui.Stretch(Ui.Rect("Confirm", _root));
            shade.gameObject.AddComponent<Image>().color = new Color(0, 0, 0, 0.82f);
            _confirm = shade.gameObject;
            var col = Ui.Page(shade, "Column", false);
            Ui.Flex(col);
            Ui.Label(col, "Выйти из матча?", 60, Ui.Ink, TextAnchor.MiddleCenter, FontStyle.Bold);
            Ui.Label(col, "Если бой уже начался, засчитается поражение.", 36, Ui.Muted);
            Ui.Space(col, 30);
            Ui.Button(col, "ВЫЙТИ", () => { _confirm.SetActive(false); _net.Send(new LeaveMatch()); }, Ui.Style.Danger);
            Ui.Button(col, "Остаться", () => _confirm.SetActive(false), Ui.Style.Secondary);
            Ui.Flex(col);
            _confirm.SetActive(false);
        }

        // ───── state ─────

        public void SetState(MatchState s)
        {
            // A finished round shows up as one more winner in the list: announce it once.
            if (s.RoundWinners != null && s.RoundWinners.Count > _roundsSeen)
            {
                int w = s.RoundWinners[s.RoundWinners.Count - 1];
                Flash(w == s.You ? "РАУНД ЗА ВАМИ" : w < 0 ? "НИЧЬЯ В РАУНДЕ" : "РАУНД ЗА СОПЕРНИКОМ", w == s.You ? Ui.Blue : Ui.Orange, 2.5f);
                _roundsSeen = s.RoundWinners.Count;
            }
            _m = s;
            _at = Time.realtimeSinceStartup;
            _combat.SetOpponentMarker(s.Fighters[1 - s.You].MarkerId);
        }

        void TogglePause()
        {
            var me = _m?.Fighters[_m.You];
            if (me != null) _net.Send(new SafetyPause { Paused = !me.SafetyPaused, Reason = "manual" });
        }

        void FireOnce()
        {
            if (_m == null || _m.Phase != MatchPhase.Live) return;
            var me = _m.Fighters[_m.You];
            int since = (int)((Time.realtimeSinceStartup - _at) * 1000);
            if (!_combat.TryFire(me, Weapons.Find(me.Weapon) ?? Weapons.Pulse, since)
                && me.ReloadLeftMs - since > 0) Flash("ПЕРЕЗАРЯДКА", Ui.Muted, 0.6f);
        }

        public void Update(int rttMs)
        {
            var m = _m;
            if (m == null) return;
            var me = m.Fighters[m.You];
            var foe = m.Fighters[1 - m.You];
            var weapon = Weapons.Find(me.Weapon) ?? Weapons.Pulse;
            int since = (int)((Time.realtimeSinceStartup - _at) * 1000);
            bool live = m.Phase == MatchPhase.Live;
            _combat.Tick(live, weapon);

            // Top: time, rounds, health.
            int remaining = Mathf.Max(0, m.RemainingMs - (live ? since : 0));
            _timer.text = $"{remaining / 60000}:{remaining / 1000 % 60:00}";
            _timer.color = live && remaining < 10_000 ? Ui.Orange : Ui.Ink;
            UpdatePips(m);
            _ping.text = rttMs >= 0 ? rttMs + " мс" : "нет связи";
            _myBar.anchorMax = new Vector2(me.Health / (float)_rules.MaxHealth, 1);
            _foeBar.anchorMin = new Vector2(1 - foe.Health / (float)_rules.MaxHealth, 0);
            _foeBar.anchorMax = Vector2.one;
            _myHp.text = $"ВЫ  {me.Health}";
            _foeHp.text = $"{foe.Health}  {foe.Card.Nickname}" + (foe.Connected ? "" : " · нет связи");

            // Middle: what to do now.
            int phaseLeft = Mathf.Max(0, m.PhaseLeftMs - since);
            bool tracking = ARSession.state == ARSessionState.SessionTracking;
            bool flashing = Time.unscaledTime < _feedbackUntil && _feedback.fontSize > 70;
            switch (m.Phase)
            {
                case MatchPhase.Calibrating:
                    _banner.text = me.Calibrated ? "ГОТОВО" : "ПРИЦЕЛЬТЕСЬ";
                    // Both sides must actually see each other before the countdown: the last consent gate.
                    _sub.text = me.Calibrated ? (foe.Calibrated ? "Начинаем" : "Ждём соперника…")
                        : !tracking ? "Медленно поведите телефоном вокруг"
                        : !_combat.SeesTarget ? "Наведите камеру на маркер соперника"
                        : "Соперник в рамке. Выберите оружие и нажмите «Готов»";
                    break;
                case MatchPhase.Countdown:
                    _banner.text = flashing ? "" : Mathf.Max(1, Mathf.CeilToInt(phaseLeft / 1000f)).ToString();
                    _sub.text = $"РАУНД {m.Round} из {m.MaxRounds}";
                    break;
                case MatchPhase.Paused:
                    _banner.text = "ПАУЗА";
                    _sub.text = me.SafetyPaused ? "Нажмите II, чтобы продолжить" : !foe.Connected ? "Соперник переподключается…" : "Соперник поставил паузу";
                    break;
                case MatchPhase.Finished:
                    _banner.text = "ФИНИШ";
                    _sub.text = "Подводим итоги…";
                    break;
                default:
                    _banner.text = ""; _sub.text = "";
                    break;
            }
            if (flashing) _banner.text = "";

            bool picking = (m.Phase == MatchPhase.Calibrating && !me.Calibrated) || m.Phase == MatchPhase.Countdown;
            _picker.SetActive(picking);
            foreach (var kv in _weaponCards) kv.Value.color = kv.Key == me.Weapon ? Ui.Fade(Ui.Blue, 0.35f) : Ui.Card;
            _ready.gameObject.SetActive(m.Phase == MatchPhase.Calibrating && !me.Calibrated);
            _ready.interactable = tracking && _combat.SeesTarget;
            Ui.SetText(_pause, me.SafetyPaused ? "►" : "II");
            _pause.gameObject.SetActive(m.Phase != MatchPhase.Calibrating);

            // Bottom: fire, shield, overdrive.
            _fire.Rect.gameObject.SetActive(live);
            _shield.Rect.gameObject.SetActive(live);
            _chargeRow.SetActive(live);
            _weaponText.gameObject.SetActive(live);
            int reloadLeft = me.ReloadLeftMs - since, shieldLeft = me.ShieldLeftMs - since, shieldWait = me.ShieldReadyInMs - since,
                overdriveLeft = me.OverdriveLeftMs - since;
            bool overdrive = overdriveLeft > 0, reloading = reloadLeft > 0;
            _fire.Big.text = overdrive ? "∞" : reloading ? "…" : me.Ammo.ToString();
            _fire.Small.text = reloading ? "ЗАРЯДКА" : "ОГОНЬ";
            _fire.SetReady(!reloading && me.Ammo > 0 || overdrive, reloading ? 1f - reloadLeft / (float)weapon.ReloadMs : 1f);
            _weaponText.text = weapon.Name + (Prefs.AutoFire ? " · АВТО" : "");
            if (live && (_fire.Press.Held || (Prefs.AutoFire && _combat.Locked && _combat.OnTarget)))
                _combat.TryFire(me, weapon, since);

            _shield.Big.text = shieldLeft > 0 ? Mathf.CeilToInt(shieldLeft / 1000f).ToString() : shieldWait > 0 ? Mathf.CeilToInt(shieldWait / 1000f).ToString() : "◊";
            _shield.SetReady(shieldWait <= 0 || shieldLeft > 0,
                shieldLeft > 0 ? shieldLeft / (float)_rules.ShieldMs : shieldWait > 0 ? 1f - shieldWait / (float)_rules.ShieldCooldownMs : 1f);
            _shieldTint.color = shieldLeft > 0 ? Ui.Fade(Ui.Blue, 0.12f) : overdrive ? Ui.Fade(Ui.Orange, 0.1f) : Ui.None;

            _chargeBar.anchorMax = new Vector2(overdrive ? overdriveLeft / (float)_rules.OverdriveMs : me.Charge / (float)_rules.ChargeMax, 1);
            _chargeText.text = overdrive ? $"OVERDRIVE {Mathf.CeilToInt(overdriveLeft / 1000f)} с" : $"ЗАРЯД {me.Charge}%";
            _chargeText.color = overdrive || me.Charge >= _rules.ChargeMax ? Ui.Orange : Ui.Muted;
            _overdrive.gameObject.SetActive(live && !overdrive && me.Charge >= _rules.ChargeMax);

            UpdateTarget(foe);

            // Fading effects.
            float now = Time.unscaledTime;
            _feedback.enabled = now < _feedbackUntil;
            float hurt = Mathf.Clamp01((_vignetteUntil - now) / 0.45f);
            _vignette.color = Ui.Fade(Ui.Red, hurt * 0.35f);
        }

        void UpdatePips(MatchState m)
        {
            while (_pips.Count < m.MaxRounds) _pips.Add(Ui.Dot(_pipRow, 26, Ui.Line));
            for (int i = 0; i < _pips.Count; i++)
            {
                Color c = Ui.Line;
                if (m.RoundWinners != null && i < m.RoundWinners.Count)
                    c = m.RoundWinners[i] == m.You ? Ui.Blue : m.RoundWinners[i] < 0 ? Ui.Muted : Ui.Orange;
                else if (i == m.Round - 1) c = Ui.Ink;
                _pips[i].color = c;
            }
        }

        void UpdateTarget(FighterState foe)
        {
            Color cross = _combat.OnCore ? Ui.Red : _combat.OnTarget ? Ui.Orange : _combat.SeesTarget ? Ui.Hex(0xFFD23F) : Ui.Ink;
            if (Time.unscaledTime < _hitUntil) cross = Ui.Red;
            foreach (var a in _cross) a.color = cross;
            _crossDot.color = cross;
            float spread = Time.unscaledTime < _hitUntil ? 46 : _combat.OnTarget ? 26 : 34;
            ((RectTransform)_cross[0].transform).anchoredPosition = new Vector2(0, spread);
            ((RectTransform)_cross[1].transform).anchoredPosition = new Vector2(0, -spread);
            ((RectTransform)_cross[2].transform).anchoredPosition = new Vector2(spread, 0);
            ((RectTransform)_cross[3].transform).anchoredPosition = new Vector2(-spread, 0);

            var world = _combat.TargetWorld;
            var centre = world.HasValue ? _markers.ToScreen(world.Value) : null;
            var cam = _markers.Camera != null ? _markers.Camera.transform : null;
            var side = world.HasValue && cam != null ? _markers.ToScreen(world.Value + cam.right * 0.3f) : null;
            bool show = centre.HasValue && side.HasValue;
            _bracket.gameObject.SetActive(show);
            if (!show) return;

            var canvas = _root.rect;
            Vector2 ToCanvas(Vector2 p) => new Vector2(p.x / UnityEngine.Screen.width * canvas.width, p.y / UnityEngine.Screen.height * canvas.height);
            Vector2 c = ToCanvas(centre.Value), s = ToCanvas(side.Value);
            float half = Mathf.Clamp((s - c).magnitude, 50, 360);
            // Smooth the frame on screen too: tracking is already filtered, this removes the last jitter.
            var target = new Vector2(c.x, c.y);
            _bracket.anchoredPosition = Vector2.Lerp(_bracket.anchoredPosition, target, (_bracket.anchoredPosition - target).sqrMagnitude > 160000 ? 1f : 0.5f);
            _bracket.sizeDelta = Vector2.Lerp(_bracket.sizeDelta, new Vector2(half * 2, half * 2.2f), 0.4f);

            var color = _combat.Locked ? Ui.Orange : Ui.Hex(0xFFD23F);
            foreach (var img in _corners) img.color = color;
            _targetName.text = foe.Card.Nickname;
            _targetBar.anchorMax = new Vector2(foe.Health / (float)_rules.MaxHealth, 1);
            _targetTag.text = foe.ShieldLeftMs > 0 ? "ЩИТ" : _combat.Locked ? (_combat.OnCore ? "ЯДРО" : "ЗАХВАТ") : "ЦЕЛЬ";
            _targetTag.color = foe.ShieldLeftMs > 0 ? Ui.Blue : color;
        }

        // ───── events ─────

        public void OnShot(ShotResult s)
        {
            if (_m == null) return;
            bool mine = s.Shooter == _m.You;
            switch (s.Outcome)
            {
                case ShotOutcome.Hit when mine:
                    Feedback((s.Crit ? "КРИТ −" : "−") + s.Damage, s.Crit ? Ui.Red : Ui.Orange, 0.9f);
                    _hitUntil = Time.unscaledTime + 0.18f;
                    break;
                case ShotOutcome.Hit:
                    Feedback("−" + s.Damage, Ui.Red, 0.7f);
                    _vignetteUntil = Time.unscaledTime + 0.45f;
                    Ui.Haptic(true);
                    break;
                case ShotOutcome.Blocked:
                    Feedback(mine ? "ЩИТ" : "БЛОК!", Ui.Blue, 0.8f);
                    break;
                case ShotOutcome.Miss when mine:
                    Feedback("мимо", Ui.Muted, 0.4f, 40);
                    break;
            }
        }

        void Feedback(string text, Color color, float seconds, int size = 58)
        {
            _feedback.text = text; _feedback.color = color; _feedback.fontSize = size;
            _feedbackUntil = Time.unscaledTime + seconds;
        }

        /// <summary>Big centred message, e.g. who won the round.</summary>
        void Flash(string text, Color color, float seconds) => Feedback(text, color, seconds, 76);
    }
}
