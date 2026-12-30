using System.Collections.Generic;

namespace ARBattle.Core.Protocol
{
    public static class Wire
    {
        public const int Version = 1;
        public const int MaxClientMessageBytes = 8 * 1024;
    }

    public abstract class Message { }

    // ───── client → server ─────
    public sealed class Hello : Message { public int Version; public string Token; }
    public sealed class Ping : Message { public long ClientMs; }
    public sealed class LocationFix { public double Lat, Lon, AccuracyM, SpeedMps; }
    public sealed class FindMatch : Message { public int RadiusM; public LocationFix Location; }
    public sealed class CancelFind : Message { }
    public sealed class RespondInvite : Message { public string InviteId; public bool Accept; }
    public sealed class CreateRoom : Message { public LocationFix Location; }
    public sealed class JoinRoom : Message { public string Code; public LocationFix Location; }
    public sealed class SetRoomReady : Message { public bool Ready; }
    public sealed class LeaveRoom : Message { }
    public sealed class Calibration : Message { public bool Ready; }
    public sealed class Observe : Message { public TargetEvidence Target; }
    public sealed class Fire : Message { public int Seq; public TargetEvidence Target; }
    public sealed class Reload : Message { }
    public sealed class SetLoadout : Message { public string Weapon; }
    public sealed class UseShield : Message { }
    public sealed class UseOverdrive : Message { }
    public sealed class SafetyPause : Message { public bool Paused; public string Reason; }
    public sealed class LeaveMatch : Message { }
    public sealed class UpdateProfile : Message { public string Nickname; public int Avatar; public int MarkerId; }
    public sealed class GetHistory : Message { }

    // ───── server → client ─────
    public sealed class Profile
    {
        public string Uid;
        public string Nickname;
        public int Avatar;
        public int MarkerId;
        public int Xp;
        public int Rating = Progression.StartRating;
        public int Wins, Losses, Draws;

        public int Matches => Wins + Losses + Draws;
        public int Level => Progression.LevelFor(Xp);
        public int WinRatePercent => Matches == 0 ? 0 : (int)System.Math.Round(100.0 * Wins / Matches);
        public Profile Clone() => (Profile)MemberwiseClone();
    }

    public sealed class Welcome : Message { public Profile Profile; public long ServerMs; public bool InMatch; }
    public sealed class ProfileChanged : Message { public Profile Profile; }
    public sealed class Pong : Message { public long ClientMs; public long ServerMs; }
    public sealed class ErrorMessage : Message { public string Code; public string Text; }
    public sealed class SearchStarted : Message { public int RadiusM; public int TimeoutMs; }
    public sealed class SearchEnded : Message { public string Reason; }

    /// <summary>Public card of an opponent. Deliberately has no location, distance or uid.</summary>
    public sealed class PlayerCard { public string Nickname; public int Avatar, Level, Rating; }
    public sealed class Invite : Message { public string InviteId; public PlayerCard Opponent; public int TimeoutMs; }
    public sealed class InviteClosed : Message { public string InviteId; public string Reason; }
    public sealed class RoomPlayer { public PlayerCard Card; public bool Ready; }
    public sealed class RoomState : Message { public string Code; public int You; public List<RoomPlayer> Players; }
    public sealed class RoomClosed : Message { public string Reason; }

    public sealed class FighterState
    {
        public PlayerCard Card;
        public string Weapon;
        public int MarkerId, Health, Ammo, Magazine, Hits, Shots, Crits, Blocks, DamageDealt, RoundsWon, Charge;
        public int ReloadLeftMs, ShieldLeftMs, ShieldReadyInMs, OverdriveLeftMs;
        public bool Calibrated, Connected, SafetyPaused;
    }

    public sealed class MatchState : Message
    {
        public string MatchId;
        public int You;
        public MatchPhase Phase;
        public int Round, MaxRounds;
        /// <summary>Winner of each finished round: 0, 1, or -1 for a draw.</summary>
        public List<int> RoundWinners;
        public int PhaseLeftMs;
        public int RemainingMs;
        public FighterState[] Fighters;
    }

    public sealed class ShotFired : Message { public ShotResult Shot; }

    public sealed class MatchEnded : Message
    {
        public string MatchId;
        public int You;
        public int Winner;
        public EndReason Reason;
        public List<int> RoundWinners;
        public bool Rated;
        public int DurationMs;
        public int RatingDelta;
        public int XpGained;
        public FighterState[] Fighters;
        /// <summary>False when the statistics write failed; the server keeps retrying.</summary>
        public bool Saved;
    }

    public sealed class HistoryEntry
    {
        public string MatchId;
        public string Opponent;
        public string Result; // win | loss | draw
        public EndReason Reason;
        public int Hits, Shots, HitsTaken, RoundsWon, RoundsLost, RatingDelta, DurationMs;
        public long EndedAtUnixMs;
    }
    public sealed class History : Message { public List<HistoryEntry> Entries; }
}
