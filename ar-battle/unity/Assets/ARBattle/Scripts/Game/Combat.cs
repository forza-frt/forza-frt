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
        const float ObserveInterval = 0.125f;

        readonly GameNet _net;
        readonly Camera _camera;
        readonly GameRules _rules = new GameRules();
        readonly TargetTracker _tracker = new TargetTracker();
        int _targetId = -1, _seq;
        double _lastSighting = double.NegativeInfinity;
        float _nextObserve;

        public Combat(GameNet net, Camera camera) { _net = net; _camera = camera; }

        public TargetState State => _tracker.State;
        /// <summary>True when a shot now would most likely hit, for the crosshair colour.</summary>
        public bool OnTarget { get; private set; }
        public Vector3? TargetWorld { get; private set; }

        public void SetOpponentMarker(int id)
        {
            if (id == _targetId) return;
            _targetId = id;
            _tracker.Reset();
        }

        /// <summary>Clears per-match state; sequence numbers start again for every match.</summary>
        public void ResetMatch() { _tracker.Reset(); _seq = 0; _targetId = -1; }

        public void OnSighting(MarkerSighting s)
        {
            if (s.Id != _targetId) return;
            _tracker.Observe(ToVec(s.World), s.Time);
            _lastSighting = s.Time;
        }

        public void Tick(bool live)
        {
            double now = Time.realtimeSinceStartupAsDouble;
            _tracker.Update(now);
            var e = Evidence(now);
            OnTarget = e.MarkerId >= 0 && Mathf.Abs(e.AimX) <= _rules.HitHalfWidthM
                       && e.AimY >= -_rules.HitAboveM && e.AimY <= _rules.HitBelowM;
            if (live && Time.unscaledTime >= _nextObserve)
            {
                _nextObserve = Time.unscaledTime + ObserveInterval;
                _net.Send(new Observe { Target = e });
            }
        }

        public void Fire() => _net.Send(new Fire { Seq = ++_seq, Target = Evidence(Time.realtimeSinceStartupAsDouble) });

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
