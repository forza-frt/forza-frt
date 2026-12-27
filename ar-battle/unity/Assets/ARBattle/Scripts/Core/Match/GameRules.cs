namespace ARBattle.Core
{
    /// <summary>Single source of truth for balance. The server's instance is the one that counts.</summary>
    public sealed class GameRules
    {
        public int MaxHealth = 100;
        public int Damage = 20;
        public int MagazineSize = 10;
        public int ReloadMs = 2000;
        public int FireCooldownMs = 800;
        /// <summary>Network jitter allowance. It is repaid on the next shot, so it cannot raise the average fire rate.</summary>
        public int FireJitterMs = 120;
        public int MatchMs = 90_000;
        public int CountdownMs = 3000;
        public int CalibrationTimeoutMs = 120_000;
        public int DisconnectGraceMs = 30_000;
        public int SafetyPauseMaxMs = 60_000;

        // Hit plausibility, all in metres relative to the centre of the opponent's marker.
        public float MarkerSizeM = 0.18f;
        public float HitHalfWidthM = 0.35f;
        public float HitAboveM = 0.55f;
        public float HitBelowM = 0.90f;
        public float MinRangeM = 0.7f;
        public float MaxRangeM = 15f;
        public int LockMinMs = 250;
        public int LockStaleMs = 500;
        public int MaxEvidenceAgeMs = 300;
    }
}
