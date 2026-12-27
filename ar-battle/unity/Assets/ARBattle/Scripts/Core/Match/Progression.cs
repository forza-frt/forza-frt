using System;

namespace ARBattle.Core
{
    public static class Progression
    {
        public const int StartRating = 1000;
        public const int XpPerLevel = 250;

        /// <param name="score">1 win, 0.5 draw, 0 loss</param>
        public static int RatingDelta(int mine, int theirs, double score)
        {
            double expected = 1.0 / (1.0 + Math.Pow(10, (theirs - mine) / 400.0));
            return (int)Math.Round(32 * (score - expected), MidpointRounding.AwayFromZero);
        }

        public static int XpFor(bool won, int hits) => 50 + hits * 10 + (won ? 50 : 0);
        public static int LevelFor(int xp) => 1 + xp / XpPerLevel;
    }
}
