using ARBattle.Client;
using ARBattle.Core;
using ARBattle.Core.Protocol;

namespace ARBattle.Tests;

/// <summary>Whole matches over real WebSockets: matchmaking, calibration, shooting, results and history.</summary>
public class EndToEndTests(ServerFixture server) : IClassFixture<ServerFixture>
{
    static readonly LocationFix Riga = new() { Lat = 56.9496, Lon = 24.1052, AccuracyM = 15 };
    static LocationFix Near(double dLat) => new() { Lat = Riga.Lat + dLat, Lon = Riga.Lon, AccuracyM = 15 };

    static TargetEvidence On(int marker) => new() { MarkerId = marker, AimX = 0.05f, AimY = 0.2f, RangeM = 4, AgeMs = 40 };

    async Task<(Bot a, Bot b, Welcome wa, Welcome wb)> Pair()
    {
        var a = server.Bot();
        var b = server.Bot();
        return (a, b, await a.Next<Welcome>(), await b.Next<Welcome>());
    }

    /// <summary>Calibrates both phones and waits through the countdown.</summary>
    static async Task GoLive(Bot a, Bot b)
    {
        await a.Next<MatchState>(s => s.Phase == MatchPhase.Calibrating);
        await b.Next<MatchState>(s => s.Phase == MatchPhase.Calibrating);
        a.Send(new Calibration { Ready = true });
        b.Send(new Calibration { Ready = true });
        await a.Next<MatchState>(s => s.Phase == MatchPhase.Countdown);
        await a.Next<MatchState>(s => s.Phase == MatchPhase.Live, 6000);
        await b.WaitFor(() => b.LastMatch?.Phase == MatchPhase.Live);
    }

    [Fact]
    public async Task Bad_tokens_are_rejected_for_good()
    {
        using var bot = server.Bot("dev:x"); // too short
        await bot.WaitFor(() => bot.State == LinkState.Rejected);
        Assert.Equal("sign in again", bot.LastError);
    }

    [Fact]
    public async Task Healthz_answers()
    {
        using var http = new HttpClient();
        var text = await http.GetStringAsync(new Uri(server.WsUri.ToString().Replace("ws://", "http://").Replace("/ws", "/healthz")));
        Assert.Contains("\"status\":\"ok\"", text);
    }

    [Fact]
    public async Task Nearby_players_find_each_other_and_win_two_rounds()
    {
        var (a, b, wa, wb) = await Pair();
        using var _a = a; using var _b = b;
        Assert.Equal(Progression.StartRating, wa.Profile.Rating);

        // Different markers so each side clearly aims at the other.
        a.Send(new UpdateProfile { Nickname = "Alpha", Avatar = 1, MarkerId = 2 });
        b.Send(new UpdateProfile { Nickname = "Bravo", Avatar = 2, MarkerId = 9 });
        await a.Next<ProfileChanged>();
        await b.Next<ProfileChanged>();

        a.Send(new FindMatch { RadiusM = 100, Location = Riga });
        await a.Next<SearchStarted>();
        b.Send(new FindMatch { RadiusM = 200, Location = Near(0.0005) }); // ~55 m away
        var ia = await a.Next<Invite>();
        var ib = await b.Next<Invite>();
        Assert.Equal("Bravo", ia.Opponent.Nickname);
        Assert.Equal("Alpha", ib.Opponent.Nickname);
        a.Send(new RespondInvite { InviteId = ia.InviteId, Accept = true });
        b.Send(new RespondInvite { InviteId = ib.InviteId, Accept = true });
        await GoLive(a, b);

        // A tracks B's marker the way the phone does, then fires once per cooldown, round after round.
        var aim = On(9);
        int seq = 0;
        for (int i = 0; i < 200 && a.LastMatch?.Phase != MatchPhase.Finished; i++)
        {
            a.Send(new Observe { Target = aim });
            await Task.Delay(100);
            if (i >= 3 && i % 9 == 0 && a.LastMatch?.Phase == MatchPhase.Live) a.Send(new Fire { Seq = ++seq, Target = aim });
            a.Poll();
        }

        var ea = await a.Next<MatchEnded>();
        var eb = await b.Next<MatchEnded>();
        Assert.Equal(EndReason.Rounds, ea.Reason);
        Assert.Equal(new[] { ea.You, ea.You }, ea.RoundWinners);
        Assert.Equal(0, ea.Winner == ea.You ? 0 : 1);
        Assert.NotEqual(eb.You, eb.Winner);
        Assert.True(ea.Rated);
        Assert.True(ea.Saved);
        Assert.Equal(16, ea.RatingDelta);
        Assert.Equal(-16, eb.RatingDelta);
        Assert.Equal(10, ea.Fighters[ea.You].Hits);
        Assert.Equal(2, ea.Fighters[ea.You].RoundsWon);

        var pa = await a.Next<ProfileChanged>();
        Assert.Equal(1, pa.Profile.Wins);
        Assert.Equal(Progression.StartRating + 16, pa.Profile.Rating);

        b.Send(new GetHistory());
        var h = await b.Next<History>();
        var entry = Assert.Single(h.Entries);
        Assert.Equal("loss", entry.Result);
        Assert.Equal("Alpha", entry.Opponent);
        Assert.Equal(10, entry.HitsTaken);
        Assert.Equal((0, 2), (entry.RoundsWon, entry.RoundsLost));
    }

    [Fact]
    public async Task Players_too_far_apart_are_not_matched()
    {
        var (a, b, _, _) = await Pair();
        using var _a = a; using var _b = b;
        a.Send(new FindMatch { RadiusM = 100, Location = Riga });
        b.Send(new FindMatch { RadiusM = 300, Location = Near(0.002) }); // ~220 m: outside A's radius
        await a.Next<SearchStarted>();
        await b.Next<SearchStarted>();
        await Assert.ThrowsAsync<TimeoutException>(() => a.Next<Invite>(timeoutMs: 1000));
        a.Send(new CancelFind());
        Assert.Equal("cancelled", (await a.Next<SearchEnded>()).Reason);
    }

    [Fact]
    public async Task Bad_location_is_refused()
    {
        using var a = server.Bot();
        await a.Next<Welcome>();
        a.Send(new FindMatch { RadiusM = 100, Location = new LocationFix { Lat = 56.9, Lon = 24.1, AccuracyM = 500 } });
        Assert.Equal("accuracy", (await a.Next<ErrorMessage>()).Code);
        a.Send(new FindMatch { RadiusM = 100, Location = new LocationFix { Lat = 56.9, Lon = 24.1, AccuracyM = 10, SpeedMps = 10 } });
        Assert.Equal("moving", (await a.Next<ErrorMessage>()).Code);
        a.Send(new FindMatch { RadiusM = 150, Location = Riga });
        Assert.Equal("radius", (await a.Next<ErrorMessage>()).Code);
    }

    [Fact]
    public async Task Private_room_match_times_out_unrated_and_room_survives()
    {
        var (a, b, _, _) = await Pair();
        using var _a = a; using var _b = b;
        a.Send(new CreateRoom());
        var room = await a.Next<RoomState>();
        Assert.Matches("^[A-Z2-9]{6}$", room.Code);

        b.Send(new JoinRoom { Code = room.Code.ToLowerInvariant() });
        await b.Next<RoomState>(r => r.Players.Count == 2);
        a.Send(new SetRoomReady { Ready = true });
        b.Send(new SetRoomReady { Ready = true });
        await GoLive(a, b);

        // Nobody shoots: three shortened 7 s rounds end on time, and the match is a draw.
        for (int i = 0; i < 120 && a.LastMatch?.Phase != MatchPhase.Finished; i++) { a.Send(new Ping()); b.Send(new Ping()); await Task.Delay(250); a.Poll(); }
        var end = await a.Next<MatchEnded>();
        Assert.Equal(EndReason.Rounds, end.Reason);
        Assert.Equal(-1, end.Winner);
        Assert.False(end.Rated);
        Assert.Equal(0, end.RatingDelta);
        Assert.Equal(3 * 7000, end.DurationMs);

        // Both are back in the room and can play again.
        await a.Next<RoomState>(r => r.Players.Count == 2 && r.Players.All(p => !p.Ready));
    }

    [Fact]
    public async Task Wrong_room_code_and_leaving_during_calibration()
    {
        var (a, b, _, _) = await Pair();
        using var _a = a; using var _b = b;
        b.Send(new JoinRoom { Code = "ZZZZZZ" });
        Assert.Equal("no_room", (await b.Next<ErrorMessage>()).Code);

        a.Send(new CreateRoom());
        var room = await a.Next<RoomState>();
        b.Send(new JoinRoom { Code = room.Code });
        await a.Next<RoomState>(r => r.Players.Count == 2);
        a.Send(new SetRoomReady { Ready = true });
        b.Send(new SetRoomReady { Ready = true });
        await a.Next<MatchState>(s => s.Phase == MatchPhase.Calibrating);
        b.Send(new LeaveMatch());
        var end = await a.Next<MatchEnded>();
        Assert.Equal(EndReason.Cancelled, end.Reason);
    }

    [Fact]
    public async Task Server_judges_hits_not_the_client()
    {
        var (a, b, _, _) = await Pair();
        using var _a = a; using var _b = b;
        a.Send(new UpdateProfile { Nickname = "Shooter", Avatar = 0, MarkerId = 1 });
        b.Send(new UpdateProfile { Nickname = "Target", Avatar = 0, MarkerId = 5 });
        await a.Next<ProfileChanged>();
        await b.Next<ProfileChanged>();
        a.Send(new CreateRoom());
        var room = await a.Next<RoomState>();
        b.Send(new JoinRoom { Code = room.Code });
        await a.Next<RoomState>(r => r.Players.Count == 2);
        a.Send(new SetRoomReady { Ready = true });
        b.Send(new SetRoomReady { Ready = true });
        await GoLive(a, b);

        // A claims a perfect hit without ever having tracked the marker.
        a.Send(new Fire { Seq = 1, Target = On(5) });
        var shot = await a.Next<ShotFired>();
        Assert.Equal(ShotOutcome.Miss, shot.Shot.Outcome);
        // B's phone sees the shot too.
        Assert.Equal(ShotOutcome.Miss, (await b.Next<ShotFired>()).Shot.Outcome);
        // Firing again at once is too fast.
        a.Send(new Fire { Seq = 2, Target = On(5) });
        Assert.Equal(ShotOutcome.Cooldown, (await a.Next<ShotFired>()).Shot.Outcome);
        b.Send(new LeaveMatch());
        Assert.Equal(EndReason.Forfeit, (await a.Next<MatchEnded>()).Reason);
    }

    [Fact]
    public async Task Reconnecting_mid_match_restores_it()
    {
        var token = "dev:" + Guid.NewGuid().ToString("N");
        var a = server.Bot(token);
        using var b = server.Bot();
        await a.Next<Welcome>();
        await b.Next<Welcome>();
        a.Send(new CreateRoom());
        var room = await a.Next<RoomState>();
        b.Send(new JoinRoom { Code = room.Code });
        await a.Next<RoomState>(r => r.Players.Count == 2);
        a.Send(new SetRoomReady { Ready = true });
        b.Send(new SetRoomReady { Ready = true });
        await GoLive(a, b);

        a.Dispose(); // phone drops off the network
        await b.Next<MatchState>(s => s.Phase == MatchPhase.Paused && !s.Fighters[1 - s.You].Connected);

        using var again = server.Bot(token);
        var w = await again.Next<Welcome>();
        Assert.True(w.InMatch);
        await again.Next<MatchState>(s => s.Fighters[s.You].Connected);
        await b.Next<MatchState>(s => s.Phase == MatchPhase.Countdown);
        again.Send(new LeaveMatch());
        Assert.Equal(EndReason.Forfeit, (await b.Next<MatchEnded>()).Reason);
    }
}
