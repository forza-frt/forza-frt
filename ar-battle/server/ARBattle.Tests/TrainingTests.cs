#nullable disable
using ARBattle.Core;
using ARBattle.Core.Tracking;
using Xunit;

public class TrainingTests
{
    static readonly Vec3 Eye = new(0, 1.5f, 0), Fwd = new(0, 0, 1);

    static Vec3 Dir(Vec3 to) { var d = to - Eye; return d * (1 / d.Length); }

    [Fact]
    public void Drones_spawn_ahead_within_reach_and_can_be_destroyed()
    {
        var t = new TrainingRange(42, Weapons.Pulse, Eye, Fwd, 0);
        long now = 0;
        int destroyed = 0;
        while (now < TrainingRange.DurationMs)
        {
            now += 50;
            t.Tick(now);
            foreach (var d in t.Drones)
            {
                var p = t.PositionOf(d, now);
                var flat = new Vec3(p.X, 0, p.Z);
                Assert.True(p.Z > 0, "only in front of the player");
                Assert.InRange(flat.Length, 1.4f, 5.6f);
            }
            if (t.Drones.Count > 0 && t.ReloadEndsAt == 0)
            {
                var r = t.Fire(Eye, Dir(t.PositionOf(t.Drones[0], now)), now);
                if (r.Destroyed) destroyed++;
            }
        }
        t.Tick(now);
        Assert.True(t.Finished);
        Assert.True(destroyed > 15, $"destroyed {destroyed}");
        Assert.Equal(t.Destroyed, destroyed);
        Assert.True(t.Score >= destroyed * 100);
        Assert.Equal(ShotOutcome.NotLive, t.Fire(Eye, Fwd, now + 1).Outcome);
    }

    [Fact]
    public void Miss_breaks_combo()
    {
        var t = new TrainingRange(1, Weapons.Pulse, Eye, Fwd, 0);
        t.Tick(1000);
        var d = t.Drones[0];
        d.Health = 1;
        Assert.True(t.Fire(Eye, Dir(t.PositionOf(d, 1000)), 1000).Destroyed);
        Assert.Equal(1, t.Combo);
        Assert.Equal(ShotOutcome.Miss, t.Fire(Eye, new Vec3(0, -1, 0), 2000).Outcome);
        Assert.Equal(0, t.Combo);
    }
}
