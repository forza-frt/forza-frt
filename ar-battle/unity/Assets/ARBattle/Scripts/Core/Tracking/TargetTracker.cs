using System;

namespace ARBattle.Core.Tracking
{
    public enum TargetState { None, Detected, Locked, Lost }

    public struct Vec3
    {
        public float X, Y, Z;
        public Vec3(float x, float y, float z) { X = x; Y = y; Z = z; }
        public static Vec3 operator +(Vec3 a, Vec3 b) => new Vec3(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Vec3 operator -(Vec3 a, Vec3 b) => new Vec3(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Vec3 operator *(Vec3 a, float k) => new Vec3(a.X * k, a.Y * k, a.Z * k);
        public float Length => (float)Math.Sqrt(X * X + Y * Y + Z * Z);
        public static float Dot(Vec3 a, Vec3 b) => a.X * b.X + a.Y * b.Y + a.Z * b.Z;
    }

    /// <summary>
    /// Follows the opponent's marker in AR world space. Because the filter works on a world position,
    /// turning the phone never adds lag: only the opponent's own movement is smoothed and predicted.
    /// </summary>
    public sealed class TargetTracker
    {
        const double LockAfter = 0.25, LoseAfter = 0.40, ForgetAfter = 1.2, MaxPredict = 0.15;
        const int LockSamples = 3;
        const float JumpM = 2.5f, MaxSpeed = 8f;

        Vec3 _pos, _vel, _candidate;
        double _firstSeen, _lastSeen = double.NegativeInfinity;
        int _samples, _jumps;

        public TargetState State { get; private set; }
        public double SecondsSinceSeen(double t) => t - _lastSeen;

        public void Reset() { State = TargetState.None; _samples = 0; _jumps = 0; _lastSeen = double.NegativeInfinity; }

        public void Observe(Vec3 p, double t)
        {
            double dt = t - _lastSeen;
            if (State == TargetState.None || dt > ForgetAfter) { Start(p, t); return; }
            if (dt <= 0) return;

            var predicted = _pos + _vel * (float)Math.Min(dt, 0.3);
            var error = p - predicted;
            if (error.Length > JumpM)
            {
                // One wild range estimate is noise; two agreeing ones mean the target really is there.
                bool agree = _jumps > 0 && (p - _candidate).Length < JumpM;
                _candidate = p;
                if (++_jumps < 2 || !agree) return;
                Start(p, t);
                return;
            }
            _jumps = 0;

            // Adaptive alpha-beta filter: steady when still, quick when the error grows.
            float a = Clamp(0.35f + error.Length * 1.2f, 0.35f, 0.9f);
            _pos = predicted + error * a;
            _vel += error * (float)(a * a * 0.5 / Math.Max(dt, 0.03));
            if (_vel.Length > MaxSpeed) _vel *= MaxSpeed / _vel.Length;

            _lastSeen = t;
            _samples++;
            if (State == TargetState.Lost) { State = TargetState.Detected; _firstSeen = t; _samples = 1; }
            if (State == TargetState.Detected && _samples >= LockSamples && t - _firstSeen >= LockAfter)
                State = TargetState.Locked;
        }

        void Start(Vec3 p, double t)
        {
            _pos = p; _vel = new Vec3(); _firstSeen = _lastSeen = t; _samples = 1; _jumps = 0;
            State = TargetState.Detected;
        }

        public void Update(double t)
        {
            if (State == TargetState.None) return;
            double age = t - _lastSeen;
            if (age > ForgetAfter) Reset();
            else if (age > LoseAfter) State = TargetState.Lost;
        }

        public Vec3 PositionAt(double t) =>
            _pos + _vel * (float)Math.Max(0, Math.Min(t - _lastSeen, MaxPredict));

        static float Clamp(float v, float a, float b) => v < a ? a : v > b ? b : v;
    }
}
