using ARBattle.Core;
using ARBattle.Core.Protocol;
using ARBattle.Core.Tracking;
using UnityEngine;

namespace ARBattle.Game
{
    /// <summary>
    /// Client half of a fight: follows the opponent's marker and reports what the crosshair is on.
    /// The server decides every hit; nothing here changes health.
    /// </summary>
    public sealed class Combat
    {
        const float ObserveInterval = 0.1f;

        readonly GameNet _net;
        readonly Camera _camera;
        readonly GameRules _rules = new GameRules();
        readonly TargetTracker _tracker = new TargetTracker();
        int _targetId = -1, _seq;
        double _lastSighting = double.NegativeInfinity;
        float _nextObserve, _nextShotAt;

        public Combat(GameNet net, Camera camera) { _net = net; _camera = camera; }

        public TargetState State => _tracker.State;
        public bool Locked => _tracker.State == TargetState.Locked;
        public bool SeesTarget => _tracker.State == TargetState.Detected || _tracker.State == TargetState.Locked;
        /// <summary>True when a shot now would most likely hit, for the crosshair colour and auto-fire.</summary>
        public bool OnTarget { get; private set; }
        /// <summary>Crosshair on the marker itself: a core hit.</summary>
        public bool OnCore { get; private set; }
        public float RangeM { get; private set; }
        public Vector3? TargetWorld { get; private set; }

        public void SetOpponentMarker(int id)
        {
            if (id == _targetId) return;
            _targetId = id;
            _tracker.Reset();
        }

        /// <summary>Clears per-match state; sequence numbers start again for every match.</summary>
        public void ResetMatch() { _tracker.Reset(); _seq = 0; _targetId = -1; _nextShotAt = 0; }

        public void OnSighting(MarkerSighting s)
        {
            if (s.Id != _targetId) return;
            _tracker.Observe(ToVec(s.World), s.Time);
            _lastSighting = s.Time;
        }

        public void Tick(bool live, WeaponDef weapon)
        {
            double now = Time.realtimeSinceStartupAsDouble;
            _tracker.Update(now);
            var e = Evidence(now);
            float k = weapon.HitScale;
            OnTarget = e.MarkerId >= 0 && e.RangeM <= weapon.MaxRangeM && Mathf.Abs(e.AimX) <= _rules.HitHalfWidthM * k
                       && e.AimY >= -_rules.HitAboveM * k && e.AimY <= _rules.HitBelowM * k;
            OnCore = OnTarget && e.AimX * e.AimX + e.AimY * e.AimY <= _rules.CritRadiusM * _rules.CritRadiusM;
            RangeM = e.MarkerId >= 0 ? e.RangeM : 0;
            if (live && Time.unscaledTime >= _nextObserve)
            {
                _nextObserve = Time.unscaledTime + ObserveInterval;
                _net.Send(new Observe { Target = e });
            }
        }

        /// <summary>
        /// Fires if the weapon is ready as far as the phone can tell. The server checks again; this only keeps
        /// a held trigger from flooding it with shots it would refuse.
        /// </summary>
        public bool TryFire(FighterState me, WeaponDef weapon, int msSinceState)
        {
            bool overdrive = me.OverdriveLeftMs - msSinceState > 0;
            if (Time.unscaledTime < _nextShotAt || me.ShieldLeftMs - msSinceState > 0) return false;
            if (!overdrive && (me.Ammo <= 0 || me.ReloadLeftMs - msSinceState > 0)) return false;
            _nextShotAt = Time.unscaledTime + weapon.CooldownMs * (overdrive ? _rules.OverdriveCooldown : 1f) / 1000f;
            _net.Send(new Fire { Seq = ++_seq, Target = Evidence(Time.realtimeSinceStartupAsDouble) });
            return true;
        }

        TargetEvidence Evidence(double now)
        {
            TargetWorld = null;
            if (_targetId < 0 || _tracker.State == TargetState.None || _tracker.State == TargetState.Lost) return TargetEvidence.None;
            var p = _tracker.PositionAt(now);
            var target = new Vector3(p.X, p.Y, p.Z);
            TargetWorld = target;

            var cam = _camera.transform;
            float range = Vector3.Distance(cam.position, target);
            // Where the crosshair ray passes at the target's distance, relative to the marker centre.
            var offset = cam.position + cam.forward * range - target;
            return new TargetEvidence
            {
                MarkerId = _targetId,
                AimX = Vector3.Dot(offset, cam.right),
                AimY = -Vector3.Dot(offset, cam.up),
                RangeM = range,
                AgeMs = (int)((now - _lastSighting) * 1000),
            };
        }

        static Vec3 ToVec(Vector3 v) => new Vec3(v.x, v.y, v.z);
    }
}
