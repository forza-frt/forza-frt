using ARBattle.Core;

namespace ARBattle.Tests;

public class MatchSimulationTests
{
    readonly GameRules _r = new();
    const int MarkerA = 3, MarkerB = 7;

    MatchSimulation Live(out long now)
    {
        var sim = new MatchSimulation(_r, "a", MarkerA, "b", MarkerB, 0);
        sim.SetCalibrated(0, true, 0);
        sim.SetCalibrated(1, true, 0);
        Assert.Equal(MatchPhase.Countdown, sim.Phase);
        now = _r.CountdownMs;
        Assert.True(sim.Tick(now));
        Assert.Equal(MatchPhase.Live, sim.Phase);
        return sim;
    }

    /// <summary>Evidence of slot 0 looking at slot 1's marker.</summary>
    static TargetEvidence OnB(float aimX = 0, float aimY = 0, float range = 3, int age = 40) =>
        new() { MarkerId = MarkerB, AimX = aimX, AimY = aimY, RangeM = range, AgeMs = age };

    /// <summary>Holds a lock for <paramref name="ms"/>, reporting every 100 ms as a phone does.</summary>
    static long Track(MatchSimulation sim, long now, int ms, TargetEvidence e)
    {
        for (int t = 0; t <= ms; t += 100) sim.Observe(0, e, now + t);
        return now + ms;
    }

    [Fact]
    public void Countdown_waits_for_both_calibrations()
    {
        var sim = new MatchSimulation(_r, "a", MarkerA, "b", MarkerB, 0);
        sim.SetCalibrated(0, true, 0);
        Assert.Equal(MatchPhase.Calibrating, sim.Phase);
        sim.Tick(10_000);
        Assert.Equal(MatchPhase.Calibrating, sim.Phase);
        sim.SetCalibrated(1, true, 10_000);
        Assert.Equal(MatchPhase.Countdown, sim.Phase);
    }

    [Fact]
    public void Calibration_timeout_cancels()
    {
        var sim = new MatchSimulation(_r, "a", MarkerA, "b", MarkerB, 0);
        sim.Tick(_r.CalibrationTimeoutMs);
        Assert.Equal(MatchPhase.Finished, sim.Phase);
        Assert.Equal(EndReason.Cancelled, sim.Reason);
        Assert.Equal(-1, sim.Winner);
    }

    [Fact]
    public void Five_locked_hits_knock_out()
    {
        var sim = Live(out long now);
        now = Track(sim, now, 300, OnB());
        for (int i = 1; i <= 5; i++)
        {
            var r = sim.Fire(0, i, OnB(), now);
            Assert.Equal(ShotOutcome.Hit, r.Outcome);
            Assert.Equal(_r.Damage, r.Damage);
            now = Track(sim, now, _r.FireCooldownMs, OnB());
        }
        Assert.Equal(MatchPhase.Finished, sim.Phase);
        Assert.Equal(EndReason.Knockout, sim.Reason);
        Assert.Equal(0, sim.Winner);
        Assert.Equal(0, sim.Players[1].Health);
        Assert.Equal(5, sim.Players[0].Hits);
    }

    [Fact]
    public void Hit_needs_a_held_lock()
    {
        var sim = Live(out long now);
        sim.Observe(0, OnB(), now);
        Assert.Equal(ShotOutcome.Miss, sim.Fire(0, 1, OnB(), now + 100).Outcome); // lock only 100 ms old
        Assert.Equal(_r.MaxHealth, sim.Players[1].Health);
    }

    [Fact]
    public void Stale_lock_misses()
    {
        var sim = Live(out long now);
        now = Track(sim, now, 300, OnB());
        Assert.Equal(ShotOutcome.Miss, sim.Fire(0, 1, OnB(), now + _r.LockStaleMs + 1).Outcome);
    }

    [Theory]
    [InlineData(0.36f, 0f)]   // beside the body
    [InlineData(0f, -0.56f)]  // above the head
    [InlineData(0f, 0.91f)]   // below the knees
    public void Aim_outside_the_body_misses(float x, float y)
    {
        var sim = Live(out long now);
        now = Track(sim, now, 300, OnB());
        Assert.Equal(ShotOutcome.Miss, sim.Fire(0, 1, OnB(x, y), now).Outcome);
    }

    [Theory]
    [InlineData(MarkerA, 3f, 40)]    // own marker
    [InlineData(MarkerB, 0.5f, 40)]  // too close
    [InlineData(MarkerB, 16f, 40)]   // too far
    [InlineData(MarkerB, float.NaN, 40)]
    [InlineData(MarkerB, 3f, 301)]   // old sighting
    public void Implausible_evidence_misses(int marker, float range, int age)
    {
        var sim = Live(out long now);
        var e = new TargetEvidence { MarkerId = marker, RangeM = range, AgeMs = age };
        now = Track(sim, now, 300, e);
        Assert.Equal(ShotOutcome.Miss, sim.Fire(0, 1, e, now).Outcome);
    }

    [Fact]
    public void Fire_rate_and_sequence_are_enforced()
    {
        var sim = Live(out long now);
        Assert.True(sim.Fire(0, 1, OnB(), now).Fired);
        Assert.Equal(ShotOutcome.Duplicate, sim.Fire(0, 1, OnB(), now + 1000).Outcome);
        Assert.Equal(ShotOutcome.Cooldown, sim.Fire(0, 2, OnB(), now + 100).Outcome);
        Assert.True(sim.Fire(0, 3, OnB(), now + _r.FireCooldownMs - _r.FireJitterMs).Fired);
        Assert.Equal(2, sim.Players[0].Shots);
    }

    [Fact]
    public void Magazine_empties_and_reloads()
    {
        var sim = Live(out long now);
        for (int i = 1; i <= _r.MagazineSize; i++, now += _r.FireCooldownMs) Assert.True(sim.Fire(0, i, OnB(), now).Fired);
        Assert.Equal(ShotOutcome.NoAmmo, sim.Fire(0, 100, OnB(), now).Outcome);
        Assert.True(sim.Reload(0, now));
        Assert.Equal(ShotOutcome.Reloading, sim.Fire(0, 101, OnB(), now + 100).Outcome);
        sim.Tick(now + _r.ReloadMs);
        Assert.Equal(_r.MagazineSize, sim.Players[0].Ammo);
        Assert.True(sim.Fire(0, 102, OnB(), now + _r.ReloadMs).Fired);
    }

    [Fact]
    public void Shots_before_live_are_rejected()
    {
        var sim = new MatchSimulation(_r, "a", MarkerA, "b", MarkerB, 0);
        Assert.Equal(ShotOutcome.NotLive, sim.Fire(0, 1, OnB(), 0).Outcome);
    }

    [Fact]
    public void Pause_stops_the_clock_and_resumes_with_a_countdown()
    {
        var sim = Live(out long now);
        now += 10_000;
        sim.SetSafetyPause(1, true, now);
        Assert.Equal(MatchPhase.Paused, sim.Phase);
        long left = sim.RemainingMs(now);
        Assert.Equal(_r.MatchMs - 10_000, left);
        now += 20_000;
        Assert.Equal(left, sim.RemainingMs(now));
        Assert.Equal(ShotOutcome.NotLive, sim.Fire(0, 1, OnB(), now).Outcome);
        sim.SetSafetyPause(1, false, now);
        Assert.Equal(MatchPhase.Countdown, sim.Phase);
        sim.Tick(now + _r.CountdownMs);
        Assert.Equal(MatchPhase.Live, sim.Phase);
        Assert.Equal(left, sim.RemainingMs(now + _r.CountdownMs));
    }

    [Fact]
    public void Long_safety_pause_is_decided_on_health()
    {
        var sim = Live(out long now);
        now = Track(sim, now, 300, OnB());
        Assert.Equal(ShotOutcome.Hit, sim.Fire(0, 1, OnB(), now).Outcome);
        sim.SetSafetyPause(1, true, now);
        sim.Tick(now + _r.SafetyPauseMaxMs);
        Assert.Equal(EndReason.PauseTimeout, sim.Reason);
        Assert.Equal(0, sim.Winner);
    }

    [Fact]
    public void Disconnect_past_grace_loses()
    {
        var sim = Live(out long now);
        sim.SetConnected(0, false, now);
        Assert.Equal(MatchPhase.Paused, sim.Phase);
        sim.Tick(now + _r.DisconnectGraceMs - 1);
        Assert.Equal(MatchPhase.Paused, sim.Phase);
        sim.Tick(now + _r.DisconnectGraceMs);
        Assert.Equal(EndReason.Disconnect, sim.Reason);
        Assert.Equal(1, sim.Winner);
    }

    [Fact]
    public void Reconnect_within_grace_resumes()
    {
        var sim = Live(out long now);
        sim.SetConnected(0, false, now);
        sim.SetConnected(0, true, now + 5000);
        Assert.Equal(MatchPhase.Countdown, sim.Phase);
    }

    [Fact]
    public void Leaving_before_play_cancels_and_after_forfeits()
    {
        var early = new MatchSimulation(_r, "a", MarkerA, "b", MarkerB, 0);
        early.Leave(0, 10);
        Assert.Equal(EndReason.Cancelled, early.Reason);

        var sim = Live(out long now);
        sim.Leave(0, now + 1000);
        Assert.Equal(EndReason.Forfeit, sim.Reason);
        Assert.Equal(1, sim.Winner);
        Assert.Equal(1000, sim.PlayedMs);
    }

    [Fact]
    public void Time_up_goes_to_the_healthier_player_or_draws()
    {
        var even = Live(out long now);
        even.Tick(now + _r.MatchMs);
        Assert.Equal(EndReason.TimeUp, even.Reason);
        Assert.Equal(-1, even.Winner);
        Assert.Equal(_r.MatchMs, even.PlayedMs);

        var sim = Live(out now);
        now = Track(sim, now, 300, OnB());
        sim.Fire(0, 1, OnB(), now);
        sim.Tick(_r.CountdownMs + _r.MatchMs);
        Assert.Equal(0, sim.Winner);
    }

    [Fact]
    public void Same_player_twice_is_refused() =>
        Assert.Throws<ArgumentException>(() => new MatchSimulation(_r, "a", 1, "a", 2, 0));
}
