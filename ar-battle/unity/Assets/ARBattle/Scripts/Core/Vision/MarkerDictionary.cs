using System.Collections.Generic;

namespace ARBattle.Core.Vision
{
    /// <summary>
    /// 16 square 4x4-bit markers inside a one-cell black border. Generated deterministically so any two
    /// markers, and any marker against its own rotations, differ in at least <see cref="MinDistance"/> bits.
    /// </summary>
    public static class MarkerDictionary
    {
        public const int Bits = 4;
        public const int Cells = Bits + 2;
        public const int Count = 16;
        public const int MinDistance = 5;

        /// <summary>Row-major from the top-left; bit 15 is the first cell; 1 = white.</summary>
        public static readonly ushort[] Codes = Generate();

        static ushort[] Generate()
        {
            var found = new List<ushort>();
            uint x = 0x2545F491; // fixed seed: printed markers must stay valid forever
            while (found.Count < Count)
            {
                x ^= x << 13; x ^= x >> 17; x ^= x << 5;
                var c = (ushort)(x >> 8);
                int ones = Pop(c);
                if (ones < 6 || ones > 10) continue;
                ushort r1 = Rotate(c), r2 = Rotate(r1), r3 = Rotate(r2);
                if (Dist(c, r1) < MinDistance || Dist(c, r2) < MinDistance || Dist(c, r3) < MinDistance) continue;
                bool ok = true;
                foreach (var f in found)
                    if (Dist(f, c) < MinDistance || Dist(f, r1) < MinDistance
                        || Dist(f, r2) < MinDistance || Dist(f, r3) < MinDistance) { ok = false; break; }
                if (ok) found.Add(c);
            }
            return found.ToArray();
        }

        /// <summary>Rotate 90° clockwise.</summary>
        public static ushort Rotate(ushort c)
        {
            int o = 0;
            for (int r = 0; r < Bits; r++)
                for (int k = 0; k < Bits; k++)
                    if (Get(c, Bits - 1 - k, r)) o |= 1 << (15 - (r * Bits + k));
            return (ushort)o;
        }

        public static bool Get(ushort code, int row, int col) => (code >> (15 - (row * Bits + col)) & 1) != 0;

        /// <summary>Exact match only: error correction would trade safety (false targets) for range.</summary>
        /// <param name="turns">Clockwise quarter turns the marker appears rotated by.</param>
        public static int Find(ushort seen, out int turns)
        {
            for (int id = 0; id < Count; id++)
            {
                ushort c = Codes[id];
                for (turns = 0; turns < 4; turns++, c = Rotate(c))
                    if (c == seen) return id;
            }
            turns = 0;
            return -1;
        }

        public static int Dist(ushort a, ushort b) => Pop((ushort)(a ^ b));
        static int Pop(ushort v) { int n = 0; while (v != 0) { v &= (ushort)(v - 1); n++; } return n; }
    }
}
