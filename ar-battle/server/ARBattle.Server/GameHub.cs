using System.Security.Cryptography;
using System.Text.RegularExpressions;
using ARBattle.Core;
using ARBattle.Core.Protocol;
using ARBattle.Core.Vision;

namespace ARBattle.Server;

public sealed record RestrictedZone { public string Name { get; init; } = ""; public double Lat { get; init; } public double Lon { get; init; } public double RadiusM { get; init; } }

public sealed class HubOptions
{
    public GameRules Rules = new();
    public int SearchTimeoutMs = 60_000;
    public int InviteTimeoutMs = 20_000;
    public int RoomTimeoutMs = 15 * 60_000;
    public int SilenceTimeoutMs = 8_000;
    public List<RestrictedZone> RestrictedZones = [];
}

/// <summary>
/// All live game state: presence, search, invites, rooms and matches. One lock guards everything; handlers only
/// touch memory, so it is held for microseconds. Storage runs outside of it.
/// </summary>
public sealed partial class GameHub(HubOptions opt, IProfileStore store, ILogger<GameHub> log) : BackgroundService
{
    sealed class Player(Profile profile)
    {
        public Profile Profile = profile;
        public Connection? Link;
        public SearchTicket? Search;
        public PendingInvite? Invite;
        public Room? Room;
        public Match? Match;
        public readonly Dictionary<string, long> Avoid = [];
        public int BadCodes;
        public long BadCodesReset;
        public string Uid => Profile.Uid;
        public bool Busy => Search != null || Invite != null || Room != null || Match != null;
        public void Send(Message m) => Link?.Send(m);
        public PlayerCard Card => new() { Nickname = Profile.Nickname, Avatar = Profile.Avatar, Level = Profile.Level, Rating = Profile.Rating };
    }

    /// <summary>The only place coordinates live: in memory, only while searching.</summary>
    sealed record SearchTicket(double Lat, double Lon, int RadiusM, long ExpiresAt);
    sealed class PendingInvite
    {
        public readonly string Id = NewId();
        public required Player[] Players;
        public required SearchTicket[] Tickets;
        public readonly bool[] Accepted = new bool[2];
        public long ExpiresAt;
    }
    sealed class Room { public required string Code; public readonly List<Player> Players = []; public readonly HashSet<Player> Ready = []; public long ExpiresAt; }
    sealed class Match
    {
        public readonly string Id = NewId();
        public required Player[] Players;
        public required MatchSimulation Sim;
        public Room? Room;
        public bool Rated;
        public long NextBroadcast;
    }

    readonly Lock _lock = new();
    readonly Dictionary<string, Player> _players = [];
    readonly Dictionary<string, Room> _rooms = [];
    readonly HashSet<Match> _matches = [];

    [GeneratedRegex(@"^[\p{L}\p{Nd}_\-]{3,16}$")] private static partial Regex NicknameFormat();
    static long Now => Environment.TickCount64;
    static string NewId() => Convert.ToHexString(RandomNumberGenerator.GetBytes(12));

    public (int players, int matches) Load { get { lock (_lock) return (_players.Count, _matches.Count); } }

    // ───── presence ─────

    public async Task Connect(string uid, Connection link)
    {
        var profile = await store.GetOrCreate(uid);
        lock (_lock)
        {
            if (_players.TryGetValue(uid, out var p))
            {
                var old = p.Link;
                p.Link = link;
                old?.Reject("signed in on another device");
            }
            else _players[uid] = p = new Player(profile) { Link = link };

            p.Send(new Welcome { Profile = p.Profile, ServerMs = Now, InMatch = p.Match != null });
            if (p.Match is { } m)
            {
                m.Sim.SetConnected(m.Sim.SlotOf(uid), true, Now);
                Broadcast(m);
            }
            else if (p.Room != null) SendRoom(p.Room);
        }
    }

    public void Disconnect(string uid, Connection link)
    {
        lock (_lock)
        {
            if (!_players.TryGetValue(uid, out var p) || p.Link != link) return; // already replaced by a newer socket
            p.Link = null;
            p.Search = null;
            if (p.Invite != null) CloseInvite(p.Invite, p, "opponent_left");
            if (p.Match is { } m)
            {
                m.Sim.SetConnected(m.Sim.SlotOf(uid), false, Now);
                Broadcast(m);
            }
            else
            {
                LeaveRoom(p);
                _players.Remove(uid);
            }
        }
    }

    // ───── messages ─────

    public async Task Handle(string uid, Connection link, Message msg)
    {
        if (msg is GetHistory)
        {
            var entries = await store.GetHistory(uid, 30);
            link.Send(new History { Entries = entries });
            return;
        }
        Profile? changed = null;
        lock (_lock)
        {
            if (!_players.TryGetValue(uid, out var p) || p.Link != link) return;
            switch (msg)
            {
                case Ping x: p.Send(new Pong { ClientMs = x.ClientMs, ServerMs = Now }); break;
                case FindMatch x: Find(p, x); break;
                case CancelFind: if (p.Search != null) { p.Search = null; p.Send(new SearchEnded { Reason = "cancelled" }); } break;
                case RespondInvite x: Respond(p, x); break;
                case CreateRoom x: Create(p, x.Location); break;
                case JoinRoom x: Join(p, x); break;
                case SetRoomReady x: Ready(p, x.Ready); break;
                case ARBattle.Core.Protocol.LeaveRoom: LeaveRoom(p); break;
                case UpdateProfile x: changed = Update(p, x); break;
                default: if (p.Match != null) InMatch(p, p.Match, msg); break;
            }
        }
        if (changed != null)
        {
            await store.SaveIdentity(changed);
            link.Send(new ProfileChanged { Profile = changed });
        }
    }

    Profile? Update(Player p, UpdateProfile x)
    {
        if (p.Busy) { Error(p, "busy", "Finish the match first"); return null; }
        if (x.Nickname == null || !NicknameFormat().IsMatch(x.Nickname)) { Error(p, "nickname", "Nickname: 3–16 letters, digits, _ or -"); return null; }
        if (x.Avatar is < 0 or > 7 || x.MarkerId < 0 || x.MarkerId >= MarkerDictionary.Count) { Error(p, "profile", "Invalid avatar or marker"); return null; }
        (p.Profile.Nickname, p.Profile.Avatar, p.Profile.MarkerId) = (x.Nickname, x.Avatar, x.MarkerId);
        return p.Profile.Clone();
    }

    static void Error(Player p, string code, string text) => p.Send(new ErrorMessage { Code = code, Text = text });

    // ───── nearby search ─────

    bool LocationAllowed(Player p, LocationFix? f, bool required)
    {
        if (f == null)
        {
            if (required) Error(p, "location", "Location is required to find nearby players");
            return !required;
        }
        if (!Geo.IsValid(f.Lat, f.Lon) || !(f.AccuracyM >= 0)) Error(p, "location", "Invalid location");
        else if (required && f.AccuracyM > Geo.MaxAccuracyM) Error(p, "accuracy", "Location is too imprecise. Step outside and try again");
        else if (f.SpeedMps > Geo.MaxStartSpeedMps) Error(p, "moving", "Stop moving before starting a match");
        else if (opt.RestrictedZones.Any(z => Geo.DistanceM(z.Lat, z.Lon, f.Lat, f.Lon) <= z.RadiusM + f.AccuracyM))
            Error(p, "restricted", "AR Battle can't be played at this location");
        else return true;
        return false;
    }

    void Find(Player p, FindMatch x)
    {
        if (p.Busy) { Error(p, "busy", "You are already searching or playing"); return; }
        if (!Geo.IsRadiusAllowed(x.RadiusM)) { Error(p, "radius", "Choose 100, 200 or 300 metres"); return; }
        if (!LocationAllowed(p, x.Location, true)) return;
        StartSearch(p, new SearchTicket(Geo.Coarsen(x.Location.Lat), Geo.Coarsen(x.Location.Lon), x.RadiusM, Now + opt.SearchTimeoutMs));
    }

    void StartSearch(Player p, SearchTicket t)
    {
        p.Search = t;
        p.Send(new SearchStarted { RadiusM = t.RadiusM, TimeoutMs = (int)Math.Max(0, t.ExpiresAt - Now) });
        // Everyone already waiting has been compared with each other, so only the newcomer needs comparing.
        Player? best = null;
        foreach (var q in _players.Values)
        {
            if (q == p || q.Search is not { } s || q.Link == null || Avoiding(p, q) || Avoiding(q, p)) continue;
            // Both radii must cover the distance: neither side is matched further than they asked for.
            if (Geo.DistanceM(t.Lat, t.Lon, s.Lat, s.Lon) > Math.Min(t.RadiusM, s.RadiusM)) continue;
            if (best == null || Math.Abs(q.Profile.Rating - p.Profile.Rating) < Math.Abs(best.Profile.Rating - p.Profile.Rating)) best = q;
        }
        if (best == null) return;
        var inv = new PendingInvite { Players = [p, best], Tickets = [t, best.Search!], ExpiresAt = Now + opt.InviteTimeoutMs };
        foreach (var q in inv.Players) { q.Search = null; q.Invite = inv; }
        for (int i = 0; i < 2; i++)
            inv.Players[i].Send(new Invite { InviteId = inv.Id, Opponent = inv.Players[1 - i].Card, TimeoutMs = opt.InviteTimeoutMs });
    }

    static bool Avoiding(Player a, Player b) => a.Avoid.TryGetValue(b.Uid, out var until) && until > Now;

    void Respond(Player p, RespondInvite x)
    {
        if (p.Invite is not { } inv || inv.Id != x.InviteId) return;
        if (!x.Accept) { CloseInvite(inv, p, "declined"); return; }
        inv.Accepted[Array.IndexOf(inv.Players, p)] = true;
        if (inv.Accepted[0] && inv.Accepted[1])
        {
            foreach (var q in inv.Players) q.Invite = null;
            StartMatch(inv.Players, null);
        }
    }

    /// <summary>Whoever caused the failure drops out; the other player goes back to searching.</summary>
    void CloseInvite(PendingInvite inv, Player? cause, string reason)
    {
        foreach (var q in inv.Players)
        {
            q.Invite = null;
            q.Send(new InviteClosed { InviteId = inv.Id, Reason = reason });
        }
        if (reason == "declined")
            for (int i = 0; i < 2; i++) inv.Players[i].Avoid[inv.Players[1 - i].Uid] = Now + 5 * 60_000;
        for (int i = 0; i < 2; i++)
        {
            var q = inv.Players[i];
            bool dropsOut = cause != null ? q == cause : !inv.Accepted[i];
            if (dropsOut || q.Link == null) q.Send(new SearchEnded { Reason = reason });
            else StartSearch(q, inv.Tickets[i] with { ExpiresAt = Now + opt.SearchTimeoutMs });
        }
    }

    // ───── private rooms ─────

    void Create(Player p, LocationFix? loc)
    {
        if (p.Busy) { Error(p, "busy", "You are already searching or playing"); return; }
        if (!LocationAllowed(p, loc, false)) return;
        string code;
        do code = RandomNumberGenerator.GetString("ABCDEFGHJKMNPQRSTUVWXYZ23456789", 6); while (_rooms.ContainsKey(code));
        var room = new Room { Code = code, ExpiresAt = Now + opt.RoomTimeoutMs };
        room.Players.Add(p);
        p.Room = _rooms[code] = room;
        SendRoom(room);
    }

    void Join(Player p, JoinRoom x)
    {
        if (p.Busy) { Error(p, "busy", "You are already searching or playing"); return; }
        if (Now > p.BadCodesReset) { p.BadCodes = 0; p.BadCodesReset = Now + 60_000; }
        if (p.BadCodes >= 10) { Error(p, "slow_down", "Too many wrong codes. Wait a minute"); return; }
        if (!LocationAllowed(p, x.Location, false)) return;
        if (!_rooms.TryGetValue((x.Code ?? "").Trim().ToUpperInvariant(), out var room)) { p.BadCodes++; Error(p, "no_room", "No room with this code"); return; }
        if (room.Players.Count >= 2) { Error(p, "room_full", "This room is full"); return; }
        room.Players.Add(p);
        p.Room = room;
        SendRoom(room);
    }

    void Ready(Player p, bool ready)
    {
        if (p.Room is not { } room || p.Match != null) return;
        if (ready) room.Ready.Add(p); else room.Ready.Remove(p);
        SendRoom(room);
        if (room.Players.Count == 2 && room.Ready.Count == 2) { room.Ready.Clear(); StartMatch([.. room.Players], room); }
    }

    void SendRoom(Room room)
    {
        var list = room.Players.Select(q => new RoomPlayer { Card = q.Card, Ready = room.Ready.Contains(q) }).ToList();
        for (int i = 0; i < room.Players.Count; i++) room.Players[i].Send(new RoomState { Code = room.Code, You = i, Players = list });
    }

    void LeaveRoom(Player p)
    {
        if (p.Room is not { } room || p.Match != null) return;
        p.Room = null;
        room.Players.Remove(p);
        room.Ready.Clear();
        if (room.Players.Count == 0) _rooms.Remove(room.Code); else SendRoom(room);
    }

    // ───── matches ─────

    void StartMatch(Player[] pair, Room? room)
    {
        var m = new Match
        {
            Players = pair, Room = room, Rated = room == null,
            Sim = new MatchSimulation(opt.Rules, pair[0].Uid, pair[0].Profile.MarkerId, pair[1].Uid, pair[1].Profile.MarkerId, Now),
        };
        foreach (var p in pair) p.Match = m;
        _matches.Add(m);
        log.LogInformation("Match {Id} created, rated={Rated}", m.Id, m.Rated);
        Broadcast(m);
    }

    void InMatch(Player p, Match m, Message msg)
    {
        int slot = m.Sim.SlotOf(p.Uid);
        switch (msg)
        {
            case Calibration x: m.Sim.SetCalibrated(slot, x.Ready, Now); break;
            case Observe x: m.Sim.Observe(slot, x.Target, Now); return; // 5–10 per second; changes nothing visible
            case Fire x:
                var r = m.Sim.Fire(slot, x.Seq, x.Target, Now);
                if (r.Outcome == ShotOutcome.Duplicate) return;
                // Rejections concern the shooter only; real shots are shown to both.
                if (r.Fired) foreach (var q in m.Players) q.Send(new ShotFired { Shot = r });
                else p.Send(new ShotFired { Shot = r });
                break;
            case Reload: m.Sim.Reload(slot, Now); break;
            case SetLoadout x: m.Sim.SetLoadout(slot, x.Weapon ?? "", Now); break;
            case UseShield: m.Sim.UseShield(slot, Now); break;
            case UseOverdrive: m.Sim.UseOverdrive(slot, Now); break;
            case SafetyPause x: m.Sim.SetSafetyPause(slot, x.Paused, Now); break;
            case LeaveMatch: m.Sim.Leave(slot, Now); break;
            default: return;
        }
        Broadcast(m);
        if (m.Sim.Phase == MatchPhase.Finished) End(m);
    }

    static int Left(long until, long now) => until > now ? (int)(until - now) : 0;

    static FighterState[] Fighters(Match m)
    {
        long now = Now;
        // While paused the clocks are frozen, so show what was left at the moment of the pause.
        return m.Sim.Players.Select((c, i) => new FighterState
        {
            Card = m.Players[i].Card, Weapon = c.Weapon.Id, MarkerId = c.MarkerId, Health = c.Health, Ammo = c.Ammo,
            Magazine = c.Weapon.Magazine, Hits = c.Hits, Shots = c.Shots, Crits = c.Crits, Blocks = c.Blocks,
            DamageDealt = c.DamageDealt, RoundsWon = c.RoundsWon, Charge = c.Charge,
            ReloadLeftMs = c.ReloadEndsAt > 0 ? Math.Max(1, Left(c.ReloadEndsAt, now)) : 0,
            ShieldLeftMs = Left(c.ShieldUntil, now), ShieldReadyInMs = Left(c.ShieldReadyAt, now), OverdriveLeftMs = Left(c.OverdriveUntil, now),
            Calibrated = c.Calibrated, Connected = c.Connected, SafetyPaused = c.SafetyPaused,
        }).ToArray();
    }

    void Broadcast(Match m)
    {
        long now = Now;
        m.NextBroadcast = now + 500;
        var f = Fighters(m);
        for (int i = 0; i < 2; i++)
            m.Players[i].Send(new MatchState
            {
                MatchId = m.Id, You = i, Phase = m.Sim.Phase, Fighters = f, RemainingMs = (int)m.Sim.RemainingMs(now),
                Round = m.Sim.Round, MaxRounds = m.Sim.Rules.MaxRounds, RoundWinners = [.. m.Sim.RoundWinners],
                PhaseLeftMs = m.Sim.PhaseEndsAt > 0 ? (int)Math.Max(0, m.Sim.PhaseEndsAt - now) : 0,
            });
    }

    void End(Match m)
    {
        if (!_matches.Remove(m)) return;
        var sim = m.Sim;
        var fighters = Fighters(m);
        bool counts = sim.Reason != EndReason.Cancelled;
        int[] ratings = [m.Players[0].Profile.Rating, m.Players[1].Profile.Rating];
        var results = new PlayerResult[2];
        var ended = new MatchEnded[2];
        for (int i = 0; i < 2; i++)
        {
            var me = sim.Players[i];
            double score = sim.Winner == i ? 1 : sim.Winner < 0 ? 0.5 : 0;
            int delta = counts && m.Rated ? Progression.RatingDelta(ratings[i], ratings[1 - i], score) : 0;
            int xp = counts ? Progression.XpFor(sim.Winner == i, me.Hits) : 0;
            results[i] = new PlayerResult(me.Uid, new HistoryEntry
            {
                MatchId = m.Id, Opponent = m.Players[1 - i].Profile.Nickname, Result = score == 1 ? "win" : score == 0 ? "loss" : "draw",
                Reason = sim.Reason, Hits = me.Hits, Shots = me.Shots, HitsTaken = sim.Players[1 - i].Hits, RatingDelta = delta,
                RoundsWon = me.RoundsWon, RoundsLost = sim.Players[1 - i].RoundsWon,
                DurationMs = sim.PlayedMs, EndedAtUnixMs = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(),
            }, xp);
            ended[i] = new MatchEnded
            {
                MatchId = m.Id, You = i, Winner = sim.Winner, Reason = sim.Reason, Rated = m.Rated, DurationMs = sim.PlayedMs,
                RoundWinners = [.. sim.RoundWinners],
                RatingDelta = delta, XpGained = xp, Fighters = fighters,
            };
        }
        for (int i = 0; i < 2; i++)
        {
            var p = m.Players[i];
            p.Match = null;
            if (counts) NewProfile.Apply(p.Profile, results[i].Entry, results[i].Xp);
            if (p.Link == null) { LeaveRoom(p); _players.Remove(p.Uid); }
        }
        if (m.Room is { Players.Count: > 0 } room) { room.ExpiresAt = Now + opt.RoomTimeoutMs; SendRoom(room); }
        log.LogInformation("Match {Id} ended: {Reason}, winner slot {Winner}", m.Id, sim.Reason, sim.Winner);
        _ = Publish(m, ended, counts ? results : null);
    }

    async Task Publish(Match m, MatchEnded[] ended, PlayerResult[]? results)
    {
        var save = results == null ? Task.CompletedTask : SaveWithRetry(m.Id, results);
        bool saved = await Task.WhenAny(save, Task.Delay(3000)) == save && save.IsCompletedSuccessfully;
        lock (_lock)
            for (int i = 0; i < 2; i++)
            {
                ended[i].Saved = saved;
                // A player who reconnected meanwhile has a new Player object, so look the link up again.
                if (!_players.TryGetValue(m.Players[i].Uid, out var p)) continue;
                p.Send(ended[i]);
                p.Send(new ProfileChanged { Profile = p.Profile });
            }
    }

    async Task SaveWithRetry(string id, PlayerResult[] r)
    {
        for (int attempt = 0; ; attempt++)
        {
            try { await store.RecordMatch(id, r[0], r[1]); return; }
            catch (Exception e) when (attempt < 8)
            {
                log.LogWarning(e, "Saving match {Id} failed, attempt {Attempt}", id, attempt + 1);
                await Task.Delay(500 << attempt);
            }
            catch (Exception e) { log.LogError(e, "Statistics of match {Id} are lost", id); throw; }
        }
    }

    // ───── clock ─────

    protected override async Task ExecuteAsync(CancellationToken ct)
    {
        using var timer = new PeriodicTimer(TimeSpan.FromMilliseconds(50));
        try
        {
            while (await timer.WaitForNextTickAsync(ct))
                try { lock (_lock) TickAll(); }
                catch (Exception e) { log.LogError(e, "Tick failed"); }
        }
        catch (OperationCanceledException) { }
    }

    void TickAll()
    {
        long now = Now;
        foreach (var m in _matches.ToArray())
        {
            if (m.Sim.Tick(now) || now >= m.NextBroadcast) Broadcast(m);
            if (m.Sim.Phase == MatchPhase.Finished) End(m);
        }
        foreach (var p in _players.Values.ToArray())
        {
            if (p.Link != null && now - p.Link.LastReceived > opt.SilenceTimeoutMs) p.Link.Abort();
            if (p.Search is { } s && now >= s.ExpiresAt) { p.Search = null; p.Send(new SearchEnded { Reason = "timeout" }); }
            if (p.Invite is { } inv && now >= inv.ExpiresAt) CloseInvite(inv, null, "timeout");
            if (p.Room is { } room && p.Match == null && now >= room.ExpiresAt)
            {
                p.Room = null;
                _rooms.Remove(room.Code);
                p.Send(new RoomClosed { Reason = "timeout" });
            }
        }
    }
}
