using System;

namespace ARBattle.Core
{
    public static class Geo
    {
        public const double MaxAccuracyM = 100;
        public const double MaxStartSpeedMps = 2.5;

        public static double DistanceM(double lat1, double lon1, double lat2, double lon2)
        {
            const double R = 6371000, D = Math.PI / 180;
            double a = Math.Sin((lat2 - lat1) * D / 2), b = Math.Sin((lon2 - lon1) * D / 2);
            double h = a * a + Math.Cos(lat1 * D) * Math.Cos(lat2 * D) * b * b;
            return 2 * R * Math.Asin(Math.Min(1, Math.Sqrt(h)));
        }

        public static bool IsValid(double lat, double lon) =>
            lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180 && !(lat == 0 && lon == 0);

        /// <summary>Drops precision to roughly 10 m before a coordinate leaves the phone.</summary>
        public static double Coarsen(double degrees) => Math.Round(degrees, 4);

        public static bool IsRadiusAllowed(int m) => m == 100 || m == 200 || m == 300;
    }
}
