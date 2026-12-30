#nullable disable
using ARBattle.Core;
using Xunit;

public class MatchTests
{
    static readonly GameRules R = new();
    static TargetEvidence See(int marker, float x = 0, float y = 0, float range = 3) =>
        new() { MarkerId = marker, AimX = x, AimY = y, RangeM = range, AgeMs = 30 };

    /// <summary>Started match, now = first live millisecond.</summary>
    static MatchSimulation Live(out long now)
    {
        now = 0;
        var m = new MatchSimulation(R, "a", 3, "b", 7, now);
        m.SetCalibrated(0, true, now);
        m.SetCalibrated(1, true, now);
        Assert.Equal(MatchPhase.Countdown, m.Phase);
        now += R.CountdownMs;
        m.Tick(now);
        Assert.Equal(MatchPhase.Live, m.Phase);
        return m;
    }

    /// <summary>Keeps the marker in view for <paramref name="ms"/>, reporting it ten times a second like the phone does.</summary>
    static void Hold(MatchSimulation m, int slot, int marker, ref long now, int ms = 500, float range = 3)
    {
        for (int t = 0; t <= ms; t += 100) m.Observe(slot, See(marker, range: range), now + t);
        now += ms;
    }

    static void Lock(MatchSimulation m, int slot, int marker, ref long now) => Hold(m, slot, marker, ref now);

    [Fact]
    public void Countdown_needs_both_players()
    {
        var m = new MatchSimulation(R, "a", 3, "b", 7, 0);
        m.SetCalibrated(0, true, 0);
        Assert.Equal(MatchPhase.Calibrating, m.Phase);
        Assert.Equal(ShotOutcome.NotLive, m.Fire(0, 1, See(7), 10).Outcome);
    }

    [Fact]
    public void Hit_requires_opponents_marker_and_a_held_lock()
    {
        var m = Live(out long now);
        m.Observe(0, See(7), now);
        Assert.Equal(ShotOutcome.Miss, m.Fire(0, 1, See(7), now).Outcome);          // seen, but no lock yet
        Hold(m, 0, 7, ref now, 900);
        Assert.Equal(ShotOutcome.Miss, m.Fire(0, 2, See(3), now).Outcome);          // own marker: never a target
        Hold(m, 0, 7, ref now, 900);
        Assert.Equal(ShotOutcome.Miss, m.Fire(0, 3, See(5), now).Outcome);          // a stranger's marker
        Hold(m, 0, 7, ref now, 900);
        Assert.Equal(ShotOutcome.Miss, m.Fire(0, 4, See(7, x: 1.2f), now).Outcome); // aim far off the body
        now += 900;
        Assert.Equal(ShotOutcome.Miss, m.Fire(0, 5, See(7), now).Outcome);          // lock went stale
        Assert.Equal(100, m.Players[1].Health);
        Hold(m, 0, 7, ref now, 900);
        var hit = m.Fire(0, 6, See(7, 0.3f, 0.3f), now);
        Assert.Equal(ShotOutcome.Hit, hit.Outcome);
        Assert.False(hit.Crit);
        Assert.Equal(80, m.Players[1].Health);
    }

    [Fact]
    public void Core_hit_deals_extra_damage()
    {
        var m = Live(out long now);
        Lock(m, 0, 7, ref now);
        var r = m.Fire(0, 1, See(7, 0.05f, 0.02f), now);
        Assert.True(r.Crit);
        Assert.Equal(30, r.Damage);
    }

    [Fact]
    public void Duplicates_cooldown_ammo_and_auto_reload()
    {
        var m = Live(out long now);
        Assert.True(m.Fire(0, 1, See(7), now).Fired);
        Assert.Equal(ShotOutcome.Duplicate, m.Fire(0, 1, See(7), now + 900).Outcome);
        Assert.Equal(ShotOutcome.Cooldown, m.Fire(0, 2, See(7), now + 100).Outcome);
        for (int s = 3; s <= 11; s++) Assert.True(m.Fire(0, s, See(7), now += 800).Fired);
        Assert.Equal(0, m.Players[0].Ammo);
        Assert.Equal(ShotOutcome.Reloading, m.Fire(0, 12, See(7), now += 800).Outcome);
        m.Tick(now += 2000);
        Assert.Equal(10, m.Players[0].Ammo);
    }

    [Fact]
    public void Jitter_allowance_cannot_raise_fire_rate()
    {
        var m = Live(out long now);
        long start = now;
        int fired = 0;
        for (int i = 1; i < 400 && fired < 10; i++) if (m.Fire(0, i, See(7), now += 20).Fired) fired++;
        Assert.True(now - start >= 9 * 800 - R.FireJitterMs, $"10 shots in {now - start} ms");
    }

    [Fact]
    public void Shield_blocks_damage_but_stops_your_own_fire()
    {
        var m = Live(out long now);
        Lock(m, 0, 7, ref now);
        Assert.True(m.UseShield(1, now));
        Assert.False(m.UseShield(1, now + 10));
        Assert.Equal(ShotOutcome.Blocked, m.Fire(0, 1, See(7), now).Outcome);
        Assert.Equal(100, m.Players[1].Health);
        Assert.Equal(ShotOutcome.Shielded, m.Fire(1, 1, See(3), now).Outcome);
        Hold(m, 0, 7, ref now, R.ShieldMs);
        Assert.Equal(ShotOutcome.Hit, m.Fire(0, 2, See(7), now).Outcome);
        Assert.False(m.UseShield(1, now + R.ShieldCooldownMs - 10));
        Assert.True(m.UseShield(1, now + R.ShieldCooldownMs));
    }

    [Fact]
    public void Overdrive_charges_from_hits_and_boosts()
    {
        var m = Live(out long now);
        Lock(m, 0, 7, ref now);
        Assert.False(m.UseOverdrive(0, now));
        for (int s = 1; s <= 4; s++) { Assert.Equal(ShotOutcome.Hit, m.Fire(0, s, See(7, 0.3f), now).Outcome); Hold(m, 0, 7, ref now, 800); }
        Assert.Equal(60, m.Players[0].Charge);
        Assert.Equal(40, m.Players[1].Charge);
        // Health ran low, so set it back to test the boost alone.
        m.Players[1].Health = 100;
        m.Players[0].Charge = R.ChargeMax;
        Assert.True(m.UseOverdrive(0, now));
        int ammo = m.Players[0].Ammo;
        var r = m.Fire(0, 5, See(7, 0.3f), now);
        Assert.Equal(25, r.Damage);
        Assert.Equal(ammo, m.Players[0].Ammo);
        Hold(m, 0, 7, ref now, (int)(800 * R.OverdriveCooldown));
        Assert.Equal(ShotOutcome.Hit, m.Fire(0, 6, See(7, 0.3f), now).Outcome);
    }

    [Fact]
    public void Best_of_three_rounds()
    {
        var m = Live(out long now);
        m.SetLoadout(0, "rail", now); // refused while live
        Assert.Equal("pulse", m.Players[0].Weapon.Id);
        KnockOut(m, 0, 7, ref now);
        Assert.Equal(MatchPhase.Countdown, m.Phase);
        Assert.Equal(2, m.Round);
        Assert.Equal(100, m.Players[1].Health);
        Assert.True(m.SetLoadout(1, "scatter", now));
        Assert.Equal(6, m.Players[1].Ammo);

        m.Tick(now += R.CountdownMs);
        KnockOut(m, 1, 3, ref now);
        Assert.Equal(3, m.Round);
        m.Tick(now += R.CountdownMs);
        KnockOut(m, 0, 7, ref now);

        Assert.Equal(MatchPhase.Finished, m.Phase);
        Assert.Equal(0, m.Winner);
        Assert.Equal(EndReason.Rounds, m.Reason);
        Assert.Equal(new[] { 0, 1, 0 }, m.RoundWinners);
        Assert.Equal(ShotOutcome.NotLive, m.Fire(1, 999, See(3), now + 5000).Outcome);
    }

    static void KnockOut(MatchSimulation m, int slot, int marker, ref long now)
    {
        Lock(m, slot, marker, ref now);
        int round = m.Round, seq = m.Players[slot].LastSeq;
        for (int i = 0; i < 30 && m.Round == round && m.Phase == MatchPhase.Live; i++)
        {
            m.Fire(slot, ++seq, See(marker), now);
            if (m.Phase != MatchPhase.Live) break;
            Hold(m, slot, marker, ref now, 800);
        }
        Assert.True(m.Phase is MatchPhase.Countdown or MatchPhase.Finished);
        Assert.Equal(slot, m.RoundWinners[^1]);
    }

    [Fact]
    public void Time_up_round_goes_to_healthier_player_and_draw_rounds_count_for_nobody()
    {
        var m = Live(out long now);
        Lock(m, 0, 7, ref now);
        m.Fire(0, 1, See(7), now);
        m.Tick(now = 3000 + R.RoundMs);
        Assert.Equal(new[] { 0 }, m.RoundWinners);
        m.Tick(now += R.CountdownMs);
        m.Tick(now += R.RoundMs);
        Assert.Equal(new[] { 0, -1 }, m.RoundWinners);
        m.Tick(now += R.CountdownMs);
        m.Tick(now += R.RoundMs);
        Assert.Equal(MatchPhase.Finished, m.Phase);
        Assert.Equal(0, m.Winner);
        Assert.Equal(3 * R.RoundMs, m.PlayedMs);
    }

    [Fact]
    public void Pause_freezes_clock_and_weapon_timers()
    {
        var m = Live(out long now);
        for (int s = 1; s <= 10; s++) m.Fire(0, s, See(7), now += 800);
        long reloadLeft = m.Players[0].ReloadEndsAt - now;
        long remaining = m.RemainingMs(now);
        m.SetSafetyPause(1, true, now);
        Assert.Equal(MatchPhase.Paused, m.Phase);
        m.Tick(now += 30_000);
        Assert.Equal(remaining, m.RemainingMs(now));
        m.SetSafetyPause(1, false, now);
        m.Tick(now += R.CountdownMs);
        Assert.Equal(MatchPhase.Live, m.Phase);
        Assert.Equal(reloadLeft, m.Players[0].ReloadEndsAt - now);
    }

    [Fact]
    public void Long_safety_pause_ends_on_score_and_cannot_dodge_a_loss()
    {
        var m = Live(out long now);
        Lock(m, 0, 7, ref now);
        m.Fire(0, 1, See(7), now);
        m.SetSafetyPause(1, true, now);
        m.Tick(now + R.SafetyPauseMaxMs);
        Assert.Equal(EndReason.PauseTimeout, m.Reason);
        Assert.Equal(0, m.Winner);
    }

    [Fact]
    public void Disconnect_waits_for_reconnect_then_awards_the_match()
    {
        var m = Live(out long now);
        m.SetConnected(1, false, now);
        m.SetConnected(1, true, now + 10_000);
        m.Tick(now += 10_000 + R.CountdownMs);
        Assert.Equal(MatchPhase.Live, m.Phase);
        m.SetConnected(1, false, now);
        m.Tick(now + R.DisconnectGraceMs);
        Assert.Equal(EndReason.Disconnect, m.Reason);
        Assert.Equal(0, m.Winner);
    }

    [Fact]
    public void Leaving_before_start_cancels_and_after_start_forfeits()
    {
        var a = new MatchSimulation(R, "a", 3, "b", 7, 0);
        a.Leave(0, 10);
        Assert.Equal(EndReason.Cancelled, a.Reason);
        var b = Live(out long now);
        b.Leave(0, now);
        Assert.Equal((EndReason.Forfeit, 1), (b.Reason, b.Winner));
    }

    [Fact]
    public void Invalid_evidence_is_never_a_hit()
    {
        var m = Live(out long now);
        Lock(m, 0, 7, ref now);
        foreach (var e in new[] { See(7, float.NaN), See(7, range: float.NaN), See(7, range: 0.2f), See(7, range: 50),
                                  new TargetEvidence { MarkerId = 7, AgeMs = 5000, RangeM = 3 } })
        {
            now += 900;
            m.Observe(0, See(7), now - 10);
            Assert.NotEqual(ShotOutcome.Hit, m.Fire(0, (int)now, e, now).Outcome);
        }
        Assert.Equal(100, m.Players[1].Health);
    }

    [Fact]
    public void Scatter_is_short_range_only()
    {
        var m = new MatchSimulation(R, "a", 3, "b", 7, 0);
        m.SetLoadout(0, "scatter", 0);
        m.SetCalibrated(0, true, 0); m.SetCalibrated(1, true, 0);
        long now = R.CountdownMs; m.Tick(now);
        Hold(m, 0, 7, ref now, 300, range: 8);
        Assert.Equal(ShotOutcome.Miss, m.Fire(0, 1, See(7, range: 8), now).Outcome);
        Hold(m, 0, 7, ref now, 600, range: 4);
        Assert.Equal(ShotOutcome.Hit, m.Fire(0, 2, See(7, 0.5f, range: 4), now).Outcome); // wide hit area
    }

    [Fact]
    public void Rating_and_levels()
    {
        Assert.Equal(16, Progression.RatingDelta(1000, 1000, 1));
        Assert.Equal(-16, Progression.RatingDelta(1000, 1000, 0));
        Assert.Equal(0, Progression.RatingDelta(1000, 1000, 0.5));
        Assert.True(Progression.RatingDelta(1400, 1000, 1) < 5);
        Assert.Equal(1, Progression.LevelFor(0));
        Assert.Equal(3, Progression.LevelFor(500));
    }
}
