using System;
using System.Collections.Generic;
using ARBattle.Core.Tracking;

namespace ARBattle.Core
{
    public enum DroneKind { Scout, Swift, Heavy }

    public sealed class Drone
    {
        public int Id;
        public DroneKind Kind;
        public Vec3 Anchor;
        public float OrbitM, Speed, Phase, RadiusM;
        public int Health, Points;
        public long SpawnedAt, ExpiresAt;
        public bool Alive;
    }

    public struct TrainingShot
    {
        public ShotOutcome Outcome;
        public int DroneId;
        public bool Destroyed;
        public int Points;
    }

    /// <summary>
    /// Solo mode: virtual drones hover in front of the player in AR space. No second phone, no person in view,
    /// nothing to chase: drones only appear ahead, within a few metres, and the player stays where they are.
    /// Runs on the phone; scores are a personal best and never enter the rating.
    /// </summary>
    public sealed class TrainingRange
    {
        public const int DurationMs = 60_000;
        const int MaxAlive = 3, SpawnEveryMs = 1100;

        readonly Random _rng;
        readonly Vec3 _origin, _forward, _right;
        readonly long _endsAt;
        long _nextSpawn, _nextFireAt, _reloadEndsAt;
        int _nextId = 1;

        public readonly WeaponDef Weapon;
        public readonly List<Drone> Drones = new List<Drone>();
        public int Score, Combo, BestCombo, Shots, Hits, Destroyed, Ammo;
        public bool Finished { get; private set; }
        public long ReloadEndsAt => _reloadEndsAt;
        public int RemainingMs(long now) => (int)Math.Max(0, _endsAt - now);
        public float Multiplier => 1f + Math.Min(Combo, 10) * 0.1f;

        /// <param name="forward">Camera forward when the round starts; flattened to the ground.</param>
        public TrainingRange(int seed, WeaponDef weapon, Vec3 origin, Vec3 forward, long now)
        {
            _rng = new Random(seed);
            Weapon = weapon;
            Ammo = weapon.Magazine;
            _origin = origin;
            var f = new Vec3(forward.X, 0, forward.Z);
            _forward = f.Length < 1e-3f ? new Vec3(0, 0, 1) : f * (1 / f.Length);
            _right = new Vec3(_forward.Z, 0, -_forward.X);
            _endsAt = now + DurationMs;
            _nextSpawn = now + 600;
        }

        public Vec3 PositionOf(Drone d, long now)
        {
            double a = d.Phase + (now - d.SpawnedAt) / 1000.0 * d.Speed;
            return d.Anchor + _right * (float)(Math.Cos(a) * d.OrbitM) + new Vec3(0, (float)(Math.Sin(a * 1.3) * d.OrbitM * 0.5), 0);
        }

        public void Tick(long now)
        {
            if (Finished) return;
            if (now >= _endsAt) { Finished = true; Drones.Clear(); return; }
            if (_reloadEndsAt > 0 && now >= _reloadEndsAt) { _reloadEndsAt = 0; Ammo = Weapon.Magazine; }
            for (int i = Drones.Count - 1; i >= 0; i--)
                if (now >= Drones[i].ExpiresAt) { Drones.RemoveAt(i); Combo = 0; } // an escaped drone breaks the combo
            while (now >= _nextSpawn && Drones.Count < MaxAlive) { Spawn(now); _nextSpawn = now + SpawnEveryMs; }
            if (Drones.Count >= MaxAlive && now >= _nextSpawn) _nextSpawn = now + SpawnEveryMs;
        }

        void Spawn(long now)
        {
            // Later in the round, faster and tougher drones appear more often.
            double progress = 1 - (_endsAt - now) / (double)DurationMs, roll = _rng.NextDouble();
            var kind = roll < 0.15 + 0.25 * progress ? DroneKind.Swift : roll > 0.85 - 0.1 * progress ? DroneKind.Heavy : DroneKind.Scout;
            double yaw = (_rng.NextDouble() * 2 - 1) * 55 * Math.PI / 180;
            float dist = 2.5f + (float)_rng.NextDouble() * 2.5f;
            var dir = _forward * (float)Math.Cos(yaw) + _right * (float)Math.Sin(yaw);
            var d = new Drone
            {
                Id = _nextId++, Kind = kind, SpawnedAt = now, Alive = true, Phase = (float)(_rng.NextDouble() * Math.PI * 2),
                Anchor = _origin + dir * dist + new Vec3(0, (float)(_rng.NextDouble() * 1.0 - 0.3), 0),
            };
            switch (kind)
            {
                case DroneKind.Scout: d.RadiusM = 0.22f; d.Health = 20; d.Points = 100; d.OrbitM = 0.35f; d.Speed = 1.2f; d.ExpiresAt = now + 6500; break;
                case DroneKind.Swift: d.RadiusM = 0.16f; d.Health = 20; d.Points = 150; d.OrbitM = 0.6f; d.Speed = 2.6f; d.ExpiresAt = now + 4500; break;
                default: d.RadiusM = 0.30f; d.Health = 60; d.Points = 300; d.OrbitM = 0.2f; d.Speed = 0.7f; d.ExpiresAt = now + 9000; break;
            }
            Drones.Add(d);
        }

        public bool Reload(long now)
        {
            if (Finished || _reloadEndsAt > 0 || Ammo == Weapon.Magazine) return false;
            _reloadEndsAt = now + Weapon.ReloadMs;
            return true;
        }

        /// <param name="origin">Camera position in AR world space</param>
        /// <param name="dir">Camera forward, unit length</param>
        public TrainingShot Fire(Vec3 origin, Vec3 dir, long now)
        {
            Tick(now);
            var r = new TrainingShot { DroneId = -1 };
            if (Finished) { r.Outcome = ShotOutcome.NotLive; return r; }
            if (_reloadEndsAt > 0) { r.Outcome = ShotOutcome.Reloading; return r; }
            if (now < _nextFireAt) { r.Outcome = ShotOutcome.Cooldown; return r; }
            Ammo--; Shots++;
            _nextFireAt = now + Weapon.CooldownMs;
            if (Ammo == 0) _reloadEndsAt = now + Weapon.ReloadMs;

            Drone best = null; float bestT = float.MaxValue;
            foreach (var d in Drones)
            {
                var c = PositionOf(d, now) - origin;
                float t = Vec3.Dot(c, dir);
                if (t <= 0 || t > Weapon.MaxRangeM) continue;
                float miss = (c - dir * t).Length, radius = d.RadiusM * (float)Math.Sqrt(Weapon.HitScale);
                if (miss <= radius && t < bestT) { best = d; bestT = t; }
            }
            if (best == null) { r.Outcome = ShotOutcome.Miss; Combo = 0; return r; }

            r.Outcome = ShotOutcome.Hit;
            r.DroneId = best.Id;
            Hits++;
            best.Health -= Weapon.Damage;
            if (best.Health <= 0)
            {
                r.Destroyed = true;
                r.Points = (int)Math.Round(best.Points * Multiplier);
                Score += r.Points;
                Destroyed++;
                Combo++;
                BestCombo = Math.Max(BestCombo, Combo);
                best.Alive = false;
                Drones.Remove(best);
            }
            return r;
        }
    }
}
