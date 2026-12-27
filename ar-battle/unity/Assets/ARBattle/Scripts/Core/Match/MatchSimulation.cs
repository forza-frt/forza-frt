using System;
using System.Collections.Generic;

namespace ARBattle.Core
{
    public enum MatchPhase { Calibrating, Countdown, Live, Paused, Finished }
    public enum EndReason { None, Knockout, TimeUp, Forfeit, Disconnect, Cancelled, PauseTimeout }
    public enum ShotOutcome { Hit, Miss, NotLive, Cooldown, Reloading, NoAmmo, Duplicate }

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
        public int Health;
        public int Ammo;
        public int Shots;
        public int Hits;
        public int LastSeq;
        public long NextFireAt;
        public long ReloadEndsAt;
        public long LockSince = -1;
        public long LastSeenAt = -1;
        public bool Calibrated;
        public bool Connected = true;
        public bool SafetyPaused;
        public long DisconnectedAt;
        public long SafetyPausedAt;

        public float Accuracy => Shots == 0 ? 0f : (float)Hits / Shots;
    }

    public struct ShotResult
    {
        public int Shooter;
        public int Seq;
        public ShotOutcome Outcome;
        public int Damage;
        public bool Fired => Outcome == ShotOutcome.Hit || Outcome == ShotOutcome.Miss;
    }

    /// <summary>
    /// Deterministic authoritative 1v1 match. No clock, no I/O: callers pass monotonic milliseconds.
    /// Runs on the server only; clients render the snapshots it produces.
    /// </summary>
    public sealed class MatchSimulation
    {
        readonly GameRules _r;
        readonly long _createdAt;
        long _phaseEndsAt;
        long _remainingMs;
        long _pausedAt = -1;

        public readonly Combatant[] Players;
        public MatchPhase Phase { get; private set; } = MatchPhase.Calibrating;
        public EndReason Reason { get; private set; }
        /// <summary>0 or 1, or -1 for a draw or a cancelled match.</summary>
        public int Winner { get; private set; } = -1;
        public GameRules Rules => _r;

        public MatchSimulation(GameRules rules, string uidA, int markerA, string uidB, int markerB, long now)
        {
            if (uidA == uidB) throw new ArgumentException("A match needs two different players");
            _r = rules;
            _createdAt = now;
            _phaseEndsAt = now + rules.CalibrationTimeoutMs;
            _remainingMs = rules.MatchMs;
            Players = new[] { New(uidA, markerA), New(uidB, markerB) };
        }

        Combatant New(string uid, int marker) => new Combatant
        { Uid = uid, MarkerId = marker, Health = _r.MaxHealth, Ammo = _r.MagazineSize };

        public int SlotOf(string uid) => Players[0].Uid == uid ? 0 : Players[1].Uid == uid ? 1 : -1;
        public long PhaseEndsAt => _phaseEndsAt;

        public long RemainingMs(long now) => Phase == MatchPhase.Live
            ? Math.Max(0, _phaseEndsAt - now)
            : Phase == MatchPhase.Finished ? 0 : _remainingMs;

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
            && e.RangeM >= _r.MinRangeM && e.RangeM <= _r.MaxRangeM; // NaN fails both

        public ShotResult Fire(int slot, int seq, TargetEvidence e, long now)
        {
            Tick(now);
            var me = Players[slot];
            var res = new ShotResult { Shooter = slot, Seq = seq };
            if (seq <= me.LastSeq) { res.Outcome = ShotOutcome.Duplicate; return res; }
            me.LastSeq = seq;

            if (Phase != MatchPhase.Live) res.Outcome = ShotOutcome.NotLive;
            else if (me.ReloadEndsAt > 0) res.Outcome = ShotOutcome.Reloading;
            else if (me.Ammo <= 0) res.Outcome = ShotOutcome.NoAmmo;
            else if (now < me.NextFireAt - _r.FireJitterMs) res.Outcome = ShotOutcome.Cooldown;
            else
            {
                me.Ammo--;
                me.Shots++;
                me.NextFireAt = Math.Max(now, me.NextFireAt) + _r.FireCooldownMs;
                if (IsHit(slot, e, now))
                {
                    var foe = Players[1 - slot];
                    res.Outcome = ShotOutcome.Hit;
                    res.Damage = Math.Min(_r.Damage, foe.Health);
                    foe.Health -= res.Damage;
                    me.Hits++;
                    if (foe.Health == 0) Finish(slot, EndReason.Knockout, now);
                }
                else res.Outcome = ShotOutcome.Miss;
            }
            return res;
        }

        bool IsHit(int slot, TargetEvidence e, long now)
        {
            var me = Players[slot];
            return IsOpponentVisible(slot, e)
                && me.LockSince >= 0
                && now - me.LastSeenAt <= _r.LockStaleMs
                && now - me.LockSince >= _r.LockMinMs
                && Math.Abs(e.AimX) <= _r.HitHalfWidthM
                && e.AimY >= -_r.HitAboveM && e.AimY <= _r.HitBelowM;
        }

        public bool Reload(int slot, long now)
        {
            Tick(now);
            var me = Players[slot];
            if (Phase != MatchPhase.Live || me.ReloadEndsAt > 0 || me.Ammo == _r.MagazineSize) return false;
            me.ReloadEndsAt = now + _r.ReloadMs;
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
                if (Phase == MatchPhase.Live) _remainingMs = Math.Max(0, _phaseEndsAt - now);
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
                        // Freeze weapon timers for the whole pause so nobody reloads for free.
                        long frozen = liveAt - _pausedAt;
                        foreach (var p in Players)
                        {
                            if (p.ReloadEndsAt > 0) p.ReloadEndsAt += frozen;
                            p.NextFireAt += frozen;
                        }
                        _pausedAt = -1;
                    }
                    Phase = MatchPhase.Live;
                    _phaseEndsAt = liveAt + _remainingMs;
                    Tick(now);
                    return true;

                case MatchPhase.Live:
                    foreach (var p in Players)
                        if (p.ReloadEndsAt > 0 && now >= p.ReloadEndsAt)
                        {
                            p.ReloadEndsAt = 0;
                            p.Ammo = _r.MagazineSize;
                            changed = true;
                        }
                    if (now >= _phaseEndsAt) { Finish(Leader(), EndReason.TimeUp, now); changed = true; }
                    break;

                case MatchPhase.Paused:
                    for (int i = 0; i < 2; i++)
                        if (!Players[i].Connected && now - Players[i].DisconnectedAt >= _r.DisconnectGraceMs)
                        {
                            bool both = !Players[1 - i].Connected;
                            Finish(both ? Leader() : 1 - i, EndReason.Disconnect, now);
                            return true;
                        }
                    foreach (var p in Players)
                        if (p.SafetyPaused && now - p.SafetyPausedAt >= _r.SafetyPauseMaxMs)
                        {
                            // Decided on health, exactly like the timer, so pausing can never dodge a loss.
                            Finish(Leader(), EndReason.PauseTimeout, now);
                            return true;
                        }
                    break;
            }
            return changed;
        }

        int Leader()
        {
            int d = Players[0].Health - Players[1].Health;
            return d > 0 ? 0 : d < 0 ? 1 : -1;
        }

        long _finishedRemaining;
        void Finish(int winner, EndReason reason, long now)
        {
            _finishedRemaining = Phase == MatchPhase.Live ? Math.Max(0, _phaseEndsAt - now) : _remainingMs;
            Phase = MatchPhase.Finished;
            Winner = winner;
            Reason = reason;
            _phaseEndsAt = 0;
        }

        /// <summary>Time actually played, excluding pauses.</summary>
        public int PlayedMs => Phase == MatchPhase.Finished ? (int)(_r.MatchMs - _finishedRemaining) : 0;
    }
}
