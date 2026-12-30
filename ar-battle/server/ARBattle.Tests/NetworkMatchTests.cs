#nullable disable
using System.Diagnostics;
using ARBattle.Client;
using ARBattle.Core;
using ARBattle.Core.Protocol;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Xunit;

/// <summary>Two real clients (the same WebSocket transport the phone uses) against the real server on a TCP port.</summary>
public sealed class QuickServer : IDisposable
{
    public readonly WebApplicationFactory<Program> Factory;
    public readonly Uri Ws;
    public readonly string DataFile = Path.Combine(Path.GetTempPath(), "arbattle-test-" + Guid.NewGuid().ToString("N") + ".json");

    public QuickServer()
    {
        Factory = new WebApplicationFactory<Program>().WithWebHostBuilder(b =>
        {
            b.UseEnvironment("Development");
            b.UseSetting("Auth:Mode", "Dev");
            b.UseSetting("Storage:Mode", "File");
            b.UseSetting("Storage:FilePath", DataFile);
            b.UseSetting("Rules:CountdownMs", "300");
            b.UseSetting("Matchmaking:SearchTimeoutMs", "4000");
        });
        Factory.UseKestrel(0);
        Factory.StartServer();
        var http = Factory.ClientOptions.BaseAddress;
        Ws = new Uri($"ws://{http.Host}:{http.Port}/ws");
    }

    public void Dispose() { Factory.Dispose(); File.Delete(DataFile); }
}

public sealed class NetworkMatchTests(QuickServer server) : IClassFixture<QuickServer>
{
    sealed class Phone : IDisposable
    {
        public readonly WebSocketTransport Link;
        public readonly List<Message> Log = [];
        public Phone(Uri ws, string device)
        {
            Link = new WebSocketTransport(ws, _ => Task.FromResult("dev:" + device));
            Link.Start();
        }

        public async Task<T> Wait<T>(Func<T, bool> when = null, int ms = 5000) where T : Message
        {
            var sw = Stopwatch.StartNew();
            while (sw.ElapsedMilliseconds < ms)
            {
                while (Link.TryReceive(out var m)) Log.Add(m);
                var hit = Log.OfType<T>().FirstOrDefault(x => when == null || when(x));
                if (hit != null) { Log.Remove(hit); return hit; }
                await Task.Delay(10);
            }
            throw new TimeoutException($"No {typeof(T).Name}. Got: {string.Join(", ", Log.Select(l => l.GetType().Name))}");
        }

        public void Send(Message m) => Link.Send(m);

        /// <summary>Forget everything received so far, so the next Wait sees only newer messages.</summary>
        public void Forget() { while (Link.TryReceive(out var m)) Log.Add(m); Log.RemoveAll(m => m is MatchState); }
        public void Dispose() => Link.Dispose();
    }

    static LocationFix At(double lat, double lon, double speed = 0) => new() { Lat = lat, Lon = lon, AccuracyM = 12, SpeedMps = speed };

    [Fact]
    public async Task Full_nearby_match_both_phones_agree()
    {
        using var a = new Phone(server.Ws, "alice-" + Guid.NewGuid().ToString("N")[..8]);
        using var b = new Phone(server.Ws, "bob-" + Guid.NewGuid().ToString("N")[..8]);
        var pa = (await a.Wait<Welcome>()).Profile;
        var pb = (await b.Wait<Welcome>()).Profile;
        a.Send(new UpdateProfile { Nickname = "Alice", Avatar = 1, MarkerId = 2 });
        b.Send(new UpdateProfile { Nickname = "Bob", Avatar = 2, MarkerId = 9 });
        await a.Wait<ProfileChanged>(); await b.Wait<ProfileChanged>();

        a.Send(new FindMatch { RadiusM = 100, Location = At(56.9496, 24.1052) });
        await a.Wait<SearchStarted>();
        b.Send(new FindMatch { RadiusM = 200, Location = At(56.9498, 24.1054) }); // ≈ 25 m away
        var ia = await a.Wait<Invite>();
        var ib = await b.Wait<Invite>();
        Assert.Equal("Bob", ia.Opponent.Nickname);
        // The opponent card carries no location of any kind.
        Assert.DoesNotContain("Lat", Codec.Encode(ia));

        a.Send(new RespondInvite { InviteId = ia.InviteId, Accept = true });
        b.Send(new RespondInvite { InviteId = ib.InviteId, Accept = true });
        var sa = await a.Wait<MatchState>();
        Assert.Equal(MatchPhase.Calibrating, sa.Phase);
        int bMarker = sa.Fighters[1 - sa.You].MarkerId, aMarker = sa.Fighters[sa.You].MarkerId;
        Assert.Equal((2, 9), (aMarker, bMarker));

        a.Send(new SetLoadout { Weapon = "rail" });
        a.Send(new Calibration { Ready = true });
        b.Send(new Calibration { Ready = true });
        await a.Wait<MatchState>(s => s.Phase == MatchPhase.Live && s.Round == 1);

        var see = new TargetEvidence { MarkerId = bMarker, AimX = 0.02f, AimY = 0.01f, RangeM = 4, AgeMs = 40 };
        int seq = 0;
        // The phone reports what it sees ten times a second, also while waiting between shots.
        async Task Track(int ms) { for (int t = 0; t < ms; t += 100) { a.Send(new Observe { Target = see }); await Task.Delay(100); } }
        Task Lock() => Track(600);

        // Cheats first: wrong marker, replayed sequence number. Neither may cost Bob health.
        await Lock();
        a.Send(new Fire { Seq = ++seq, Target = see with { MarkerId = aMarker } });
        Assert.Equal(ShotOutcome.Miss, (await b.Wait<ShotFired>()).Shot.Outcome);
        await Task.Delay(1700);

        // Bob raises his shield: the next shot is blocked.
        await Lock();
        b.Send(new UseShield());
        await b.Wait<MatchState>(s => s.Fighters[s.You].ShieldLeftMs > 0);
        a.Send(new Observe { Target = see });
        a.Send(new Fire { Seq = ++seq, Target = see });
        Assert.Equal(ShotOutcome.Blocked, (await b.Wait<ShotFired>()).Shot.Outcome);
        a.Send(new Fire { Seq = seq, Target = see }); // replay
        await Task.Delay(1650);
        a.Send(new Fire { Seq = ++seq, Target = see }); // third and last RAIL charge; lock went stale meanwhile
        Assert.Equal(ShotOutcome.Miss, (await a.Wait<ShotFired>(s => s.Shot.Seq == seq)).Shot.Outcome);
        a.Send(new Fire { Seq = ++seq, Target = see }); // empty: refused, and only Alice hears of it
        Assert.Equal(ShotOutcome.Reloading, (await a.Wait<ShotFired>(s => s.Shot.Seq == seq)).Shot.Outcome);
        a.Forget();
        await a.Wait<MatchState>(s => s.Fighters[s.You].Ammo == 3 && s.Fighters[s.You].ReloadLeftMs == 0, 4000); // reloaded by itself

        for (int round = 1; round <= 2; round++)
        {
            if (round > 1) a.Forget();
            await a.Wait<MatchState>(s => s.Phase == MatchPhase.Live && s.Round == round, 8000);
            await Lock();
            for (int shot = 0; shot < 2; shot++)
            {
                a.Send(new Observe { Target = see });
                a.Send(new Fire { Seq = ++seq, Target = see });
                var mine = await a.Wait<ShotFired>(s => s.Shot.Seq == seq);
                Assert.True(mine.Shot.Fired, $"round {round} shot {shot}: {mine.Shot.Outcome}");
                var hit = await b.Wait<ShotFired>(s => s.Shot.Seq == seq);
                Assert.Equal(ShotOutcome.Hit, hit.Shot.Outcome);
                Assert.True(hit.Shot.Crit);
                Assert.Equal(shot == 0 ? 60 : 40, hit.Shot.Damage); // 60 crit, then capped at the 40 left
                if (shot == 0) await Track(1700);
            }
        }

        var ea = await a.Wait<MatchEnded>(ms: 8000);
        var eb = await b.Wait<MatchEnded>(ms: 8000);
        Assert.Equal(ea.Winner, eb.Winner);
        Assert.Equal(ea.You, ea.Winner);
        Assert.Equal(EndReason.Rounds, ea.Reason);
        Assert.Equal(new[] { ea.You, ea.You }, ea.RoundWinners);
        Assert.True(ea.Saved && eb.Saved);
        Assert.Equal(16, ea.RatingDelta);
        Assert.Equal(-16, eb.RatingDelta);
        Assert.Equal(1, ea.Fighters[eb.You].Blocks);
        Assert.DoesNotContain(b.Log.OfType<ShotFired>(), s => s.Shot.Outcome == ShotOutcome.Reloading);

        a.Send(new GetHistory());
        var h = await a.Wait<History>();
        var entry = Assert.Single(h.Entries);
        Assert.Equal(("win", "Bob", 2, 0), (entry.Result, entry.Opponent, entry.RoundsWon, entry.RoundsLost));
        var after = await b.Wait<ProfileChanged>(p => p.Profile.Losses == 1);
        Assert.Equal(pb.Rating - 16, after.Profile.Rating);
    }

    [Fact]
    public async Task Far_away_or_moving_players_are_not_matched()
    {
        using var a = new Phone(server.Ws, "far-a-" + Guid.NewGuid().ToString("N")[..8]);
        using var b = new Phone(server.Ws, "far-b-" + Guid.NewGuid().ToString("N")[..8]);
        using var c = new Phone(server.Ws, "far-c-" + Guid.NewGuid().ToString("N")[..8]);
        await a.Wait<Welcome>(); await b.Wait<Welcome>(); await c.Wait<Welcome>();
        a.Send(new FindMatch { RadiusM = 300, Location = At(40.0, -3.0) });
        b.Send(new FindMatch { RadiusM = 300, Location = At(40.005, -3.0) }); // ≈ 550 m
        await b.Wait<SearchStarted>();
        c.Send(new FindMatch { RadiusM = 300, Location = At(40.0001, -3.0, speed: 4) });
        Assert.Equal("moving", (await c.Wait<ErrorMessage>()).Code);
        Assert.Equal("timeout", (await a.Wait<SearchEnded>(ms: 6000)).Reason);
        Assert.Empty(a.Log.OfType<Invite>());
    }

    [Fact]
    public async Task Private_room_by_code_and_declined_nothing_rated()
    {
        using var a = new Phone(server.Ws, "room-a-" + Guid.NewGuid().ToString("N")[..8]);
        using var b = new Phone(server.Ws, "room-b-" + Guid.NewGuid().ToString("N")[..8]);
        await a.Wait<Welcome>(); await b.Wait<Welcome>();
        a.Send(new CreateRoom());
        var room = await a.Wait<RoomState>();
        Assert.Matches("^[A-Z2-9]{6}$", room.Code);
        b.Send(new JoinRoom { Code = "WRONG1" });
        Assert.Equal("no_room", (await b.Wait<ErrorMessage>()).Code);
        b.Send(new JoinRoom { Code = room.Code.ToLowerInvariant() });
        await a.Wait<RoomState>(r => r.Players.Count == 2);
        a.Send(new SetRoomReady { Ready = true });
        b.Send(new SetRoomReady { Ready = true });
        await b.Wait<MatchState>();
        b.Send(new LeaveMatch()); // leaving during calibration cancels without a loss
        var e = await a.Wait<MatchEnded>();
        Assert.Equal(EndReason.Cancelled, e.Reason);
        Assert.Equal(0, e.RatingDelta);
        await a.Wait<RoomState>(r => r.Players.Count == 2); // the friends are back in their room
    }

    [Fact]
    public async Task Second_device_takes_over_the_account()
    {
        string id = "dual-" + Guid.NewGuid().ToString("N")[..8];
        using var first = new Phone(server.Ws, id);
        await first.Wait<Welcome>();
        using var second = new Phone(server.Ws, id);
        await second.Wait<Welcome>();
        var sw = Stopwatch.StartNew();
        while (first.Link.State != LinkState.Rejected && sw.ElapsedMilliseconds < 3000) await Task.Delay(20);
        Assert.Equal(LinkState.Rejected, first.Link.State);
    }
}
