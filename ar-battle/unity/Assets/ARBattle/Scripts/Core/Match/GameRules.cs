namespace ARBattle.Core
{
    /// <summary>Balance shared by every weapon. The server's instance is the one that counts.</summary>
    public sealed class GameRules
    {
        public int MaxHealth = 100;

        // Best of three short rounds: comebacks are possible and every round has a climax.
        public int RoundMs = 45_000;
        public int RoundsToWin = 2;
        public int MaxRounds = 3;
        public int CountdownMs = 3000;

        // Shield: blocks every hit while up, but you cannot shoot through it.
        public int ShieldMs = 2000;
        public int ShieldCooldownMs = 9000;

        // Overdrive: charged by landing and taking hits. Faster, stronger, no ammo use.
        public int ChargeMax = 100;
        public int ChargePerHitDealt = 15;
        public int ChargePerHitTaken = 10;
        public int OverdriveMs = 6000;
        public float OverdriveDamage = 1.25f;
        public float OverdriveCooldown = 0.7f;

        // Core hit: the crosshair right on the marker.
        public float CritRadiusM = 0.12f;
        public float CritDamage = 1.5f;

        /// <summary>Network jitter allowance. It is repaid on the next shot, so it cannot raise the average fire rate.</summary>
        public int FireJitterMs = 120;
        public int CalibrationTimeoutMs = 120_000;
        public int DisconnectGraceMs = 30_000;
        public int SafetyPauseMaxMs = 60_000;

        // Hit plausibility, metres relative to the centre of the opponent's marker; scaled by the weapon.
        public float MarkerSizeM = 0.18f;
        public float HitHalfWidthM = 0.35f;
        public float HitAboveM = 0.55f;
        public float HitBelowM = 0.90f;
        public float MinRangeM = 0.7f;
        public float MaxRangeM = 20f;
        public int LockStaleMs = 500;
        public int MaxEvidenceAgeMs = 300;
    }
}
