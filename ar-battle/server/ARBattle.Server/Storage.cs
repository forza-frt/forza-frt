using System.Security.Cryptography;
using System.Text;
using ARBattle.Core;
using ARBattle.Core.Protocol;
using ARBattle.Core.Vision;
using Google.Cloud.Firestore;
using Newtonsoft.Json;

namespace ARBattle.Server;

public sealed record PlayerResult(string Uid, HistoryEntry Entry, int Xp);

public interface IProfileStore
{
    Task<Profile> GetOrCreate(string uid);
    Task SaveIdentity(Profile p);
    /// <summary>Applies both players' results atomically. Safe to repeat for the same match.</summary>
    Task RecordMatch(string matchId, PlayerResult a, PlayerResult b);
    Task<List<HistoryEntry>> GetHistory(string uid, int limit);
}

public static class NewProfile
{
    public static Profile For(string uid)
    {
        int h = BitConverter.ToInt32(SHA256.HashData(Encoding.UTF8.GetBytes(uid))) & int.MaxValue;
        return new Profile { Uid = uid, Nickname = "Pilot" + (1000 + h % 9000), Avatar = h % 8, MarkerId = h / 8 % MarkerDictionary.Count };
    }

    public static void Apply(Profile p, HistoryEntry e, int xp)
    {
        p.Xp += xp;
        p.Rating = Math.Max(0, p.Rating + e.RatingDelta);
        if (e.Result == "win") p.Wins++; else if (e.Result == "loss") p.Losses++; else p.Draws++;
    }
}

/// <summary>One JSON file. For local playtests without a Firebase project.</summary>
public sealed class FileProfileStore : IProfileStore
{
    sealed class Row { public Profile Profile = new(); public List<HistoryEntry> History = []; }
    readonly string _path;
    readonly Lock _lock = new();
    readonly Dictionary<string, Row> _rows;

    public FileProfileStore(string path)
    {
        _path = Path.GetFullPath(path);
        Directory.CreateDirectory(Path.GetDirectoryName(_path)!);
        _rows = File.Exists(_path) ? JsonConvert.DeserializeObject<Dictionary<string, Row>>(File.ReadAllText(_path)) ?? [] : [];
    }

    Row Get(string uid)
    {
        if (!_rows.TryGetValue(uid, out var r)) { r = new Row { Profile = NewProfile.For(uid) }; _rows[uid] = r; Flush(); }
        return r;
    }

    void Flush()
    {
        File.WriteAllText(_path + ".tmp", JsonConvert.SerializeObject(_rows));
        File.Move(_path + ".tmp", _path, true);
    }

    public Task<Profile> GetOrCreate(string uid) { lock (_lock) return Task.FromResult(Get(uid).Profile.Clone()); }

    public Task SaveIdentity(Profile p)
    {
        lock (_lock)
        {
            var t = Get(p.Uid).Profile;
            (t.Nickname, t.Avatar, t.MarkerId) = (p.Nickname, p.Avatar, p.MarkerId);
            Flush();
        }
        return Task.CompletedTask;
    }

    public Task RecordMatch(string matchId, PlayerResult a, PlayerResult b)
    {
        lock (_lock)
        {
            if (Get(a.Uid).History.Any(h => h.MatchId == matchId)) return Task.CompletedTask;
            foreach (var r in new[] { a, b })
            {
                var row = Get(r.Uid);
                NewProfile.Apply(row.Profile, r.Entry, r.Xp);
                row.History.Insert(0, r.Entry);
            }
            Flush();
        }
        return Task.CompletedTask;
    }

    public Task<List<HistoryEntry>> GetHistory(string uid, int limit)
    { lock (_lock) return Task.FromResult(Get(uid).History.Take(limit).ToList()); }
}

/// <summary>players/{uid} and players/{uid}/history/{matchId}. Clients have no write access (see firestore.rules).</summary>
public sealed class FirestoreProfileStore(FirestoreDb db) : IProfileStore
{
    DocumentReference Doc(string uid) => db.Collection("players").Document(uid);

    static Dictionary<string, object> ToMap(Profile p) => new()
    {
        ["nickname"] = p.Nickname, ["avatar"] = p.Avatar, ["markerId"] = p.MarkerId, ["xp"] = p.Xp, ["level"] = p.Level,
        ["rating"] = p.Rating, ["wins"] = p.Wins, ["losses"] = p.Losses, ["draws"] = p.Draws,
    };

    static Profile FromSnapshot(DocumentSnapshot s) => new()
    {
        Uid = s.Id, Nickname = s.GetValue<string>("nickname"), Avatar = s.GetValue<int>("avatar"), MarkerId = s.GetValue<int>("markerId"),
        Xp = s.GetValue<int>("xp"), Rating = s.GetValue<int>("rating"), Wins = s.GetValue<int>("wins"),
        Losses = s.GetValue<int>("losses"), Draws = s.GetValue<int>("draws"),
    };

    public Task<Profile> GetOrCreate(string uid) => db.RunTransactionAsync(async t =>
    {
        var s = await t.GetSnapshotAsync(Doc(uid));
        if (s.Exists) return FromSnapshot(s);
        var p = NewProfile.For(uid);
        t.Create(Doc(uid), ToMap(p));
        return p;
    });

    public Task SaveIdentity(Profile p) => Doc(p.Uid).UpdateAsync(new Dictionary<string, object>
    { ["nickname"] = p.Nickname, ["avatar"] = p.Avatar, ["markerId"] = p.MarkerId });

    public Task RecordMatch(string matchId, PlayerResult a, PlayerResult b) => db.RunTransactionAsync(async t =>
    {
        var done = await t.GetSnapshotAsync(Doc(a.Uid).Collection("history").Document(matchId));
        if (done.Exists) return;
        var sa = await t.GetSnapshotAsync(Doc(a.Uid));
        var sb = await t.GetSnapshotAsync(Doc(b.Uid));
        foreach (var (r, s) in new[] { (a, sa), (b, sb) })
        {
            var p = FromSnapshot(s);
            NewProfile.Apply(p, r.Entry, r.Xp);
            t.Set(s.Reference, ToMap(p));
            t.Create(s.Reference.Collection("history").Document(matchId), new Dictionary<string, object>
            {
                ["opponent"] = r.Entry.Opponent, ["result"] = r.Entry.Result, ["reason"] = r.Entry.Reason.ToString(),
                ["hits"] = r.Entry.Hits, ["shots"] = r.Entry.Shots, ["hitsTaken"] = r.Entry.HitsTaken,
                ["roundsWon"] = r.Entry.RoundsWon, ["roundsLost"] = r.Entry.RoundsLost,
                ["ratingDelta"] = r.Entry.RatingDelta, ["durationMs"] = r.Entry.DurationMs, ["endedAt"] = r.Entry.EndedAtUnixMs,
            });
        }
    });

    public async Task<List<HistoryEntry>> GetHistory(string uid, int limit)
    {
        var q = await Doc(uid).Collection("history").OrderByDescending("endedAt").Limit(limit).GetSnapshotAsync();
        return q.Documents.Select(d => new HistoryEntry
        {
            MatchId = d.Id, Opponent = d.GetValue<string>("opponent"), Result = d.GetValue<string>("result"),
            Reason = Enum.Parse<EndReason>(d.GetValue<string>("reason")), Hits = d.GetValue<int>("hits"), Shots = d.GetValue<int>("shots"),
            HitsTaken = d.GetValue<int>("hitsTaken"), RoundsWon = d.GetValue<int>("roundsWon"), RoundsLost = d.GetValue<int>("roundsLost"), RatingDelta = d.GetValue<int>("ratingDelta"),
            DurationMs = d.GetValue<int>("durationMs"), EndedAtUnixMs = d.GetValue<long>("endedAt"),
        }).ToList();
    }
}
