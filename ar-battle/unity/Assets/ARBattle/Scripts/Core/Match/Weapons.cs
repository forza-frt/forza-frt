namespace ARBattle.Core
{
    public sealed class WeaponDef
    {
        public string Id, Name, Role;
        public int Damage, Magazine, CooldownMs, ReloadMs, LockMinMs;
        /// <summary>Size of the hit area relative to the default body box.</summary>
        public float HitScale;
        public float MaxRangeM;
    }

    /// <summary>Three energy weapons with clearly different jobs. None models a real firearm.</summary>
    public static class Weapons
    {
        public static readonly WeaponDef Pulse = new WeaponDef
        {
            Id = "pulse", Name = "PULSE", Role = "All-rounder",
            Damage = 20, Magazine = 10, CooldownMs = 800, ReloadMs = 2000, LockMinMs = 250, HitScale = 1f, MaxRangeM = 15f,
        };

        public static readonly WeaponDef Rail = new WeaponDef
        {
            Id = "rail", Name = "RAIL", Role = "Precise, heavy hits",
            Damage = 40, Magazine = 3, CooldownMs = 1600, ReloadMs = 2600, LockMinMs = 450, HitScale = 0.6f, MaxRangeM = 20f,
        };

        public static readonly WeaponDef Scatter = new WeaponDef
        {
            Id = "scatter", Name = "SCATTER", Role = "Close range, forgiving",
            Damage = 12, Magazine = 6, CooldownMs = 550, ReloadMs = 1800, LockMinMs = 150, HitScale = 1.6f, MaxRangeM = 6f,
        };

        public static readonly WeaponDef[] All = { Pulse, Rail, Scatter };

        public static WeaponDef Find(string id)
        {
            foreach (var w in All) if (w.Id == id) return w;
            return null;
        }
    }
}
