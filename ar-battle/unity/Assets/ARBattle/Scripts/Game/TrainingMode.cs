using System;
using System.Collections.Generic;
using ARBattle.Core;
using ARBattle.Core.Tracking;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.XR.ARFoundation;

namespace ARBattle.Game
{
    /// <summary>
    /// Solo drone range: works on one phone, without a server or a second player, and without anyone in view.
    /// Drones only appear ahead within a few metres; arrows point at the ones off screen, so the player turns
    /// instead of walking. The score is a personal best on this phone.
    /// </summary>
    public sealed class TrainingMode : IDisposable
    {
        sealed class View { public GameObject Root; public Renderer Core; public Color Color; public float HitUntil; }

        readonly Camera _camera;
        readonly Action<TrainingRange> _finished;
        readonly RectTransform _root;
        readonly Dictionary<int, View> _views = new Dictionary<int, View>();
        readonly List<(GameObject go, float until)> _bursts = new List<(GameObject, float)>();
        TrainingRange _range;
        GameObject _light;

        Text _timer, _score, _combo, _banner, _sub, _feedback, _arrow;
        RoundButton _fire;
        UnityEngine.UI.Button _start;
        float _feedbackUntil;

        static long NowMs => (long)(Time.realtimeSinceStartupAsDouble * 1000);

        public TrainingMode(RectTransform pages, Camera camera, Action<TrainingRange> finished, Action quit)
        {
            _camera = camera;
            _finished = finished;
            _root = Ui.Stretch(Ui.Rect("Training", pages));

            var c = Ui.At(Ui.Rect("Crosshair", _root), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(16, 16));
            Ui.Stretch(Ui.Dot(c, 16, Ui.Ink).rectTransform);
            var ring = Ui.At(Ui.Rect("Ring", _root), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(90, 90));
            var ringImg = ring.gameObject.AddComponent<Image>();
            ringImg.sprite = Ui.Circle; ringImg.color = Ui.Fade(Ui.Ink, 0.25f); ringImg.raycastTarget = false;

            var safe = Ui.Rect("Safe", _root);
            safe.gameObject.AddComponent<SafeArea>();
            var close = Ui.Button(safe, "×", () => quit(), Ui.Style.Secondary, 0);
            Ui.At((RectTransform)close.transform, new Vector2(0, 1), new Vector2(36, -30), new Vector2(110, 110));
            close.GetComponentInChildren<Text>().fontSize = 64;
            _timer = Ui.Overlay(safe, "1:00", 60);
            Ui.At(_timer.rectTransform, new Vector2(0.5f, 1), new Vector2(0, -26), new Vector2(300, 80));
            _score = Ui.Overlay(safe, "0", 72, Ui.Blue);
            Ui.At(_score.rectTransform, new Vector2(0.5f, 1), new Vector2(0, -110), new Vector2(500, 100));
            _combo = Ui.Overlay(safe, "", 34, Ui.Orange);
            Ui.At(_combo.rectTransform, new Vector2(0.5f, 1), new Vector2(0, -205), new Vector2(500, 50));

            _banner = Ui.Overlay(safe, "ТРЕНИРОВКА", 84);
            Ui.Band(_banner.rectTransform, 0.5f, 380, 120, 40);
            _sub = Ui.Overlay(safe, "", 38, Ui.Ink, FontStyle.Normal);
            Ui.Band(_sub.rectTransform, 0.5f, 240, 180, 70);
            _feedback = Ui.Overlay(_root, "", 56, Ui.Orange);
            Ui.At(_feedback.rectTransform, new Vector2(0.5f, 0.5f), new Vector2(0, -140), new Vector2(600, 80));
            _arrow = Ui.Overlay(_root, "", 120, Ui.Orange);
            Ui.At(_arrow.rectTransform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(160, 160));

            _fire = new RoundButton(safe, new Vector2(1, 0), new Vector2(-50, 170), 330, Ui.Orange, "ОГОНЬ");
            _fire.Press.Down = Fire;
            _start = Ui.Button(safe, "СТАРТ", Begin, Ui.Style.Primary, 0);
            Ui.Band((RectTransform)_start.transform, 0, 60, 150, 70);

            // Drones need a little light to look solid; AR scenes usually have none.
            if (UnityEngine.Object.FindAnyObjectByType<Light>() == null)
            {
                _light = new GameObject("Training light");
                var l = _light.AddComponent<Light>();
                l.type = LightType.Directional; l.intensity = 1.1f;
                _light.transform.rotation = Quaternion.Euler(50, -30, 0);
            }
        }

        void Begin()
        {
            var cam = _camera.transform;
            var weapon = Weapons.Find(Prefs.Weapon) ?? Weapons.Pulse;
            _range = new TrainingRange(Environment.TickCount, weapon, V(cam.position), V(cam.forward), NowMs);
            _start.gameObject.SetActive(false);
            _banner.text = ""; _sub.text = "";
        }

        void Fire()
        {
            if (_range == null || _range.Finished) return;
            var cam = _camera.transform;
            var r = _range.Fire(V(cam.position), V(cam.forward), NowMs);
            if (r.Outcome == ShotOutcome.Reloading) { Feedback("ПЕРЕЗАРЯДКА", Ui.Muted); return; }
            if (r.Outcome == ShotOutcome.Miss) { Feedback("мимо", Ui.Muted); return; }
            if (r.Outcome != ShotOutcome.Hit) return;
            if (_views.TryGetValue(r.DroneId, out var v)) v.HitUntil = Time.unscaledTime + 0.12f;
            if (r.Destroyed) Feedback("+" + r.Points, Ui.Orange);
        }

        public void Update()
        {
            bool tracking = ARSession.state == ARSessionState.SessionTracking;
            if (_range == null)
            {
                _sub.text = tracking ? "Встаньте на месте. Дроны появятся впереди — поворачивайтесь, не ходите."
                                     : "Медленно поведите телефоном вокруг, чтобы AR нашёл пространство";
                _start.interactable = tracking;
                _fire.Rect.gameObject.SetActive(false);
                return;
            }

            long now = NowMs;
            _range.Tick(now);
            if (_range.Finished) { var r = _range; _range = null; _finished(r); return; }
            _fire.Rect.gameObject.SetActive(true);
            if (_fire.Press.Held) Fire();

            int left = _range.RemainingMs(now);
            _timer.text = $"{left / 60000}:{left / 1000 % 60:00}";
            _timer.color = left < 10_000 ? Ui.Orange : Ui.Ink;
            _score.text = _range.Score.ToString();
            _combo.text = _range.Combo >= 2 ? $"СЕРИЯ {_range.Combo} · x{_range.Multiplier:0.0}" : "";
            bool reloading = _range.ReloadEndsAt > 0;
            _fire.Big.text = reloading ? "…" : _range.Ammo.ToString();
            _fire.Small.text = reloading ? "ЗАРЯДКА" : "ОГОНЬ";
            _fire.SetReady(!reloading, reloading ? 1f - (_range.ReloadEndsAt - now) / (float)_range.Weapon.ReloadMs : 1f);
            _feedback.enabled = Time.unscaledTime < _feedbackUntil;
            SyncDrones(now);
        }

        void SyncDrones(long now)
        {
            var alive = new HashSet<int>();
            Drone nearestOff = null; float bestAngle = float.MaxValue;
            int visible = 0;
            foreach (var d in _range.Drones)
            {
                alive.Add(d.Id);
                if (!_views.TryGetValue(d.Id, out var v)) _views[d.Id] = v = Make(d);
                var p = _range.PositionOf(d, now);
                v.Root.transform.position = new Vector3(p.X, p.Y, p.Z);
                v.Root.transform.Rotate(0, 120 * Time.deltaTime, 0, Space.Self);
                v.Core.material.color = Time.unscaledTime < v.HitUntil ? Color.white : v.Color;

                var vp = _camera.WorldToViewportPoint(v.Root.transform.position);
                if (vp.z > 0 && vp.x >= 0 && vp.x <= 1 && vp.y >= 0 && vp.y <= 1) visible++;
                else
                {
                    float a = Vector3.Angle(_camera.transform.forward, v.Root.transform.position - _camera.transform.position);
                    if (a < bestAngle) { bestAngle = a; nearestOff = d; }
                }
            }
            foreach (var id in new List<int>(_views.Keys))
                if (!alive.Contains(id))
                {
                    Burst(_views[id]);
                    UnityEngine.Object.Destroy(_views[id].Root);
                    _views.Remove(id);
                }
            for (int i = _bursts.Count - 1; i >= 0; i--)
            {
                var (go, until) = _bursts[i];
                float t = 1 - (until - Time.unscaledTime) / 0.25f;
                if (t >= 1) { UnityEngine.Object.Destroy(go); _bursts.RemoveAt(i); continue; }
                go.transform.localScale = Vector3.one * Mathf.Lerp(0.3f, 0.9f, t) * (1 - t * 0.8f);
            }

            // Only when nothing is on screen: point at the nearest drone so the player turns towards it.
            _arrow.enabled = visible == 0 && nearestOff != null;
            if (_arrow.enabled)
            {
                var local = _camera.transform.InverseTransformPoint(_views[nearestOff.Id].Root.transform.position);
                bool sideways = Mathf.Abs(local.x) >= Mathf.Abs(local.y) || local.z < 0;
                _arrow.text = sideways ? (local.x < 0 ? "◄" : "►") : (local.y > 0 ? "▲" : "▼");
                _arrow.rectTransform.anchoredPosition = sideways ? new Vector2(local.x < 0 ? -380 : 380, 0) : new Vector2(0, local.y > 0 ? 560 : -440);
            }
        }

        View Make(Drone d)
        {
            var root = new GameObject("Drone " + d.Id);
            var color = d.Kind == DroneKind.Swift ? Ui.Orange : d.Kind == DroneKind.Heavy ? Ui.Red : Ui.Blue;
            var core = Primitive(PrimitiveType.Sphere, root.transform, Vector3.one * d.RadiusM * 1.3f, color);
            Primitive(PrimitiveType.Cylinder, root.transform, new Vector3(d.RadiusM * 2.4f, 0.006f, d.RadiusM * 2.4f), Color.Lerp(color, Color.white, 0.4f));
            Primitive(PrimitiveType.Cube, root.transform, new Vector3(d.RadiusM * 2.9f, 0.012f, 0.03f), Ui.Graphite);
            return new View { Root = root, Core = core.GetComponent<Renderer>(), Color = color };
        }

        static GameObject Primitive(PrimitiveType type, Transform parent, Vector3 scale, Color color)
        {
            var go = GameObject.CreatePrimitive(type);
            UnityEngine.Object.Destroy(go.GetComponent<Collider>());
            go.transform.SetParent(parent, false);
            go.transform.localScale = scale;
            go.GetComponent<Renderer>().material.color = color;
            return go;
        }

        void Burst(View v)
        {
            var go = Primitive(PrimitiveType.Sphere, null, Vector3.one * 0.3f, Color.Lerp(v.Color, Color.white, 0.5f));
            go.transform.position = v.Root.transform.position;
            _bursts.Add((go, Time.unscaledTime + 0.25f));
        }

        void Feedback(string text, Color color)
        {
            _feedback.text = text; _feedback.color = color;
            _feedbackUntil = Time.unscaledTime + 0.6f;
        }

        static Vec3 V(Vector3 v) => new Vec3(v.x, v.y, v.z);

        public void Dispose()
        {
            foreach (var v in _views.Values) UnityEngine.Object.Destroy(v.Root);
            _views.Clear();
            foreach (var (go, _) in _bursts) UnityEngine.Object.Destroy(go);
            _bursts.Clear();
            if (_light != null) UnityEngine.Object.Destroy(_light);
        }
    }
}
