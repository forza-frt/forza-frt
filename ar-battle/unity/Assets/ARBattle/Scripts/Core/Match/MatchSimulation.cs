using System;
using System.Collections.Generic;

namespace ARBattle.Core
{
    public enum MatchPhase { Calibrating, Countdown, Live, Paused, Finished }
    public enum EndReason { None, Rounds, Forfeit, Disconnect, Cancelled, PauseTimeout }
    public enum ShotOutcome { Hit, Miss, Blocked, NotLive, Cooldown, Reloading, NoAmmo, Shielded, Duplicate }

    /// <summary>What a client claims to see. Never trusted on its own; see <see cref="MatchSimulation"/>.</summary>
    public struct TargetEvidence
    {
        /// <summary>Decoded marker, or -1 when no marker is tracked.</summary>
        public int MarkerId;
        /// <summary>Crosshair position relative to the marker centre, metres. X right, Y down.</summary>
        public float AimX, AimY;
        public float RangeM;
        /// <summary>Time since the marker was last decoded by the camera.</summary>
        public int AgeMs;

        public static TargetEvidence None => new TargetEvidence { MarkerId = -1 };
    }

    public sealed class Combatant
    {
        public string Uid;
        public int MarkerId;
        public WeaponDef Weapon = Weapons.Pulse;
        public int Health, Ammo;
        public int Shots, Hits, Crits, Blocks, DamageDealt, RoundsWon;
        public int Charge;
        public int LastSeq;
        public long NextFireAt, ReloadEndsAt, ShieldUntil, ShieldReadyAt, OverdriveUntil;
        public long LockSince = -1, LastSeenAt = -1;
        public bool Calibrated, Connected = true, SafetyPaused;
        public long DisconnectedAt, SafetyPausedAt;

        public float Accuracy => Shots == 0 ? 0f : (float)Hits / Shots;
        public bool Shielded(long now) => ShieldUntil > now;
        public bool Overdrive(long now) => OverdriveUntil > now;
    }

    public struct ShotResult
    {
        public int Shooter;
        public int Seq;
        public ShotOutcome Outcome;
        public int Damage;
        public bool Crit;
        public bool Fired => Outcome == ShotOutcome.Hit || Outcome == ShotOutcome.Miss || Outcome == ShotOutcome.Blocked;
    }

    /// <summary>
    /// Deterministic authoritative 1v1 match, best of three rounds. No clock, no I/O: callers pass monotonic
    /// milliseconds. Runs on the server only; clients render the snapshots it produces.
    /// </summary>
    public sealed class MatchSimulation
    {
        readonly GameRules _r;
        long _phaseEndsAt, _remainingMs, _pausedAt = -1, _liveSince, _playedMs;

        public readonly Combatant[] Players;
        public MatchPhase Phase { get; private set; } = MatchPhase.Calibrating;
        public EndReason Reason { get; private set; }
        /// <summary>0 or 1, or -1 for a draw or a cancelled match.</summary>
        public int Winner { get; private set; } = -1;
        public int Round { get; private set; } = 1;
        /// <summary>Winner of each finished round: 0, 1, or -1 for a drawn round.</summary>
        public readonly List<int> RoundWinners = new List<int>();
        public GameRules Rules => _r;
        public long PhaseEndsAt => _phaseEndsAt;
        /// <summary>Time actually fought, excluding countdowns and pauses.</summary>
        public int PlayedMs => (int)_playedMs;

        public MatchSimulation(GameRules rules, string uidA, int markerA, string uidB, int markerB, long now)
        {
            if (uidA == uidB) throw new ArgumentException("A match needs two different players");
            _r = rules;
            _phaseEndsAt = now + rules.CalibrationTimeoutMs;
            _remainingMs = rules.RoundMs;
            Players = new[] { new Combatant { Uid = uidA, MarkerId = markerA }, new Combatant { Uid = uidB, MarkerId = markerB } };
            foreach (var p in Players) ResetForRound(p);
        }

        void ResetForRound(Combatant p)
        {
            p.Health = _r.MaxHealth;
            p.Ammo = p.Weapon.Magazine;
            p.NextFireAt = p.ReloadEndsAt = p.ShieldUntil = p.ShieldReadyAt = p.OverdriveUntil = 0;
        }

        public int SlotOf(string uid) => Players[0].Uid == uid ? 0 : Players[1].Uid == uid ? 1 : -1;

        public long RemainingMs(long now) => Phase == MatchPhase.Live ? Math.Max(0, _phaseEndsAt - now)
            : Phase == MatchPhase.Finished ? 0 : _remainingMs;

        /// <summary>Weapon choice: before the match and between rounds only.</summary>
        public bool SetLoadout(int slot, string weaponId, long now)
        {
            Tick(now);
            var w = Weapons.Find(weaponId);
            if (w == null || (Phase != MatchPhase.Calibrating && Phase != MatchPhase.Countdown)) return false;
            var p = Players[slot];
            p.Weapon = w;
            p.Ammo = w.Magazine;
            p.ReloadEndsAt = 0;
            return true;
        }

        /// <summary>
        /// Both cameras run and each sees the other's marker. This is the last consent gate:
        /// the countdown cannot start until both sides report it.
        /// </summary>
        public void SetCalibrated(int slot, bool ready, long now)
        {
            if (Phase != MatchPhase.Calibrating) return;
            Players[slot].Calibrated = ready;
            TryLeaveWaiting(now);
        }

        void TryLeaveWaiting(long now)
        {
            if (!Players[0].Calibrated || !Players[1].Calibrated || AnyBlocker()) return;
            Phase = MatchPhase.Countdown;
            _phaseEndsAt = now + _r.CountdownMs;
        }

        bool AnyBlocker()
        {
            foreach (var p in Players) if (!p.Connected || p.SafetyPaused) return true;
            return false;
        }

        /// <summary>Periodic tracking report. Builds the continuous lock a hit requires.</summary>
        public void Observe(int slot, TargetEvidence e, long now)
        {
            var me = Players[slot];
            if (!IsOpponentVisible(slot, e)) { me.LockSince = -1; return; }
            if (me.LockSince < 0 || now - me.LastSeenAt > _r.LockStaleMs) me.LockSince = now;
            me.LastSeenAt = now;
        }

        bool IsOpponentVisible(int slot, TargetEvidence e) =>
            e.MarkerId >= 0 && e.MarkerId == Players[1 - slot].MarkerId
            && e.AgeMs >= 0 && e.AgeMs <= _r.MaxEvidenceAgeMs
            && e.RangeM >= _r.MinRangeM && e.RangeM <= _r.MaxRangeM // NaN fails both
            && !float.IsNaN(e.AimX) && !float.IsNaN(e.AimY);

        public ShotResult Fire(int slot, int seq, TargetEvidence e, long now)
        {
            Tick(now);
            var me = Players[slot];
            var w = me.Weapon;
            var res = new ShotResult { Shooter = slot, Seq = seq };
            if (seq <= me.LastSeq) { res.Outcome = ShotOutcome.Duplicate; return res; }
            me.LastSeq = seq;
            bool od = me.Overdrive(now);

            if (Phase != MatchPhase.Live) res.Outcome = ShotOutcome.NotLive;
            else if (me.Shielded(now)) res.Outcome = ShotOutcome.Shielded;
            else if (me.ReloadEndsAt > 0) res.Outcome = ShotOutcome.Reloading;
            else if (me.Ammo <= 0) res.Outcome = ShotOutcome.NoAmmo;
            else if (now < me.NextFireAt - _r.FireJitterMs) res.Outcome = ShotOutcome.Cooldown;
            else
            {
                if (!od) me.Ammo--;
                me.Shots++;
                me.NextFireAt = Math.Max(now, me.NextFireAt) + (od ? (int)(w.CooldownMs * _r.OverdriveCooldown) : w.CooldownMs);
                var foe = Players[1 - slot];
                if (!IsHit(slot, e, now)) res.Outcome = ShotOutcome.Miss;
                else if (foe.Shielded(now)) { res.Outcome = ShotOutcome.Blocked; foe.Blocks++; }
                else
                {
                    res.Outcome = ShotOutcome.Hit;
                    res.Crit = e.AimX * e.AimX + e.AimY * e.AimY <= _r.CritRadiusM * _r.CritRadiusM;
                    double dmg = w.Damage * (res.Crit ? _r.CritDamage : 1) * (od ? _r.OverdriveDamage : 1);
                    res.Damage = Math.Min((int)Math.Round(dmg, MidpointRounding.AwayFromZero), foe.Health);
                    foe.Health -= res.Damage;
                    me.Hits++;
                    if (res.Crit) me.Crits++;
                    me.DamageDealt += res.Damage;
                    if (!od) me.Charge = Math.Min(_r.ChargeMax, me.Charge + _r.ChargePerHitDealt);
                    if (!foe.Overdrive(now)) foe.Charge = Math.Min(_r.ChargeMax, foe.Charge + _r.ChargePerHitTaken);
                    if (foe.Health == 0) { EndRound(slot, now); return res; }
                }
                // Empty magazine reloads by itself: one button less to think about.
                if (me.Ammo == 0) me.ReloadEndsAt = now + w.ReloadMs;
            }
            return res;
        }

        bool IsHit(int slot, TargetEvidence e, long now)
        {
            var me = Players[slot];
            float s = me.Weapon.HitScale;
            return IsOpponentVisible(slot, e)
                && e.RangeM <= me.Weapon.MaxRangeM
                && me.LockSince >= 0
                && now - me.LastSeenAt <= _r.LockStaleMs
                && now - me.LockSince >= me.Weapon.LockMinMs
                && Math.Abs(e.AimX) <= _r.HitHalfWidthM * s
                && e.AimY >= -_r.HitAboveM * s && e.AimY <= _r.HitBelowM * s;
        }

        public bool Reload(int slot, long now)
        {
            Tick(now);
            var me = Players[slot];
            if (Phase != MatchPhase.Live || me.ReloadEndsAt > 0 || me.Ammo == me.Weapon.Magazine || me.Overdrive(now)) return false;
            me.ReloadEndsAt = now + me.Weapon.ReloadMs;
            return true;
        }

        public bool UseShield(int slot, long now)
        {
            Tick(now);
            var me = Players[slot];
            if (Phase != MatchPhase.Live || now < me.ShieldReadyAt) return false;
            me.ShieldUntil = now + _r.ShieldMs;
            me.ShieldReadyAt = me.ShieldUntil + _r.ShieldCooldownMs;
            return true;
        }

        public bool UseOverdrive(int slot, long now)
        {
            Tick(now);
            var me = Players[slot];
            if (Phase != MatchPhase.Live || me.Charge < _r.ChargeMax) return false;
            me.Charge = 0;
            me.OverdriveUntil = now + _r.OverdriveMs;
            me.ReloadEndsAt = 0;
            me.Ammo = me.Weapon.Magazine;
            return true;
        }

        public void SetSafetyPause(int slot, bool paused, long now)
        {
            Tick(now);
            var p = Players[slot];
            if (Phase == MatchPhase.Finished || p.SafetyPaused == paused) return;
            p.SafetyPaused = paused;
            p.SafetyPausedAt = now;
            BlockersChanged(now);
        }

        public void SetConnected(int slot, bool connected, long now)
        {
            Tick(now);
            var p = Players[slot];
            if (Phase == MatchPhase.Finished || p.Connected == connected) return;
            p.Connected = connected;
            p.DisconnectedAt = now;
            if (!connected) { p.LockSince = -1; if (Phase == MatchPhase.Calibrating) p.Calibrated = false; }
            BlockersChanged(now);
        }

        void BlockersChanged(long now)
        {
            if (Phase == MatchPhase.Calibrating) { TryLeaveWaiting(now); return; }
            if (AnyBlocker())
            {
                if (Phase == MatchPhase.Paused) return;
                if (Phase == MatchPhase.Live) LeaveLive(now);
                if (_pausedAt < 0) _pausedAt = now;
                Phase = MatchPhase.Paused;
                _phaseEndsAt = 0;
            }
            else if (Phase == MatchPhase.Paused)
            {
                Phase = MatchPhase.Countdown;
                _phaseEndsAt = now + _r.CountdownMs;
            }
        }

        void LeaveLive(long now)
        {
            long end = Math.Min(now, _phaseEndsAt);
            _playedMs += Math.Max(0, end - _liveSince);
            _remainingMs = Math.Max(0, _phaseEndsAt - now);
        }

        /// <summary>Immediate exit. Always available, in any phase.</summary>
        public void Leave(int slot, long now)
        {
            Tick(now);
            if (Phase == MatchPhase.Finished) return;
            // Nobody has played yet: walking away costs nothing.
            if (Phase == MatchPhase.Calibrating) Finish(-1, EndReason.Cancelled, now);
            else Finish(1 - slot, EndReason.Forfeit, now);
        }

        /// <summary>Advance timers. Returns true when something visible changed.</summary>
        public bool Tick(long now)
        {
            bool changed = false;
            switch (Phase)
            {
                case MatchPhase.Calibrating:
                    if (now >= _phaseEndsAt) { Finish(-1, EndReason.Cancelled, now); changed = true; }
                    break;

                case MatchPhase.Countdown:
                    if (now < _phaseEndsAt) break;
                    long liveAt = _phaseEndsAt;
                    if (_pausedAt >= 0)
                    {
                        // Freeze every timer for the whole pause, so nobody reloads or recharges for free.
                        long frozen = liveAt - _pausedAt;
                        foreach (var p in Players)
                        {
                            p.NextFireAt = Shift(p.NextFireAt, frozen);
                            p.ReloadEndsAt = Shift(p.ReloadEndsAt, frozen);
                            p.ShieldUntil = Shift(p.ShieldUntil, frozen);
                            p.ShieldReadyAt = Shift(p.ShieldReadyAt, frozen);
                            p.OverdriveUntil = Shift(p.OverdriveUntil, frozen);
                        }
                        _pausedAt = -1;
                    }
                    Phase = MatchPhase.Live;
                    _liveSince = liveAt;
                    _phaseEndsAt = liveAt + _remainingMs;
                    Tick(now);
                    return true;

                case MatchPhase.Live:
                    foreach (var p in Players)
                        if (p.ReloadEndsAt > 0 && now >= p.ReloadEndsAt)
                        {
                            p.ReloadEndsAt = 0;
                            p.Ammo = p.Weapon.Magazine;
                            changed = true;
                        }
                    if (now >= _phaseEndsAt) { EndRound(HealthLeader(), _phaseEndsAt); changed = true; }
                    break;

                case MatchPhase.Paused:
                    for (int i = 0; i < 2; i++)
                        if (!Players[i].Connected && now - Players[i].DisconnectedAt >= _r.DisconnectGraceMs)
                        {
                            bool both = !Players[1 - i].Connected;
                            Finish(both ? MatchLeader() : 1 - i, EndReason.Disconnect, now);
                            return true;
                        }
                    foreach (var p in Players)
                        if (p.SafetyPaused && now - p.SafetyPausedAt >= _r.SafetyPauseMaxMs)
                        {
                            // Decided on the score so far, so pausing can never dodge a loss.
                            Finish(MatchLeader(), EndReason.PauseTimeout, now);
                            return true;
                        }
                    break;
            }
            return changed;
        }

        long Shift(long t, long by) => t > _pausedAt ? t + by : t;

        void EndRound(int winner, long now)
        {
            LeaveLive(now);
            Phase = MatchPhase.Countdown; // no longer live, so Finish does not count this time twice
            RoundWinners.Add(winner);
            if (winner >= 0) Players[winner].RoundsWon++;
            if (winner >= 0 && Players[winner].RoundsWon >= _r.RoundsToWin) { Finish(winner, EndReason.Rounds, now); return; }
            if (Round >= _r.MaxRounds) { Finish(MatchLeader(), EndReason.Rounds, now); return; }
            Round++;
            foreach (var p in Players) ResetForRound(p);
            _remainingMs = _r.RoundMs;
            Phase = MatchPhase.Countdown;
            _phaseEndsAt = now + _r.CountdownMs;
        }

        int HealthLeader() => Compare(Players[0].Health, Players[1].Health);

        /// <summary>Rounds won, then the current round's health, then total damage.</summary>
        int MatchLeader()
        {
            int r = Compare(Players[0].RoundsWon, Players[1].RoundsWon);
            if (r >= 0) return r;
            if (Phase == MatchPhase.Live || Phase == MatchPhase.Paused) { r = HealthLeader(); if (r >= 0) return r; }
            return Compare(Players[0].DamageDealt, Players[1].DamageDealt);
        }

        static int Compare(int a, int b) => a > b ? 0 : a < b ? 1 : -1;

        void Finish(int winner, EndReason reason, long now)
        {
            if (Phase == MatchPhase.Live) LeaveLive(now);
            Phase = MatchPhase.Finished;
            Winner = winner;
            Reason = reason;
            _phaseEndsAt = 0;
        }
    }
}
