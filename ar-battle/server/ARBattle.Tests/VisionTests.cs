#nullable disable
using ARBattle.Core.Tracking;
using ARBattle.Core.Vision;
using Xunit;

public class VisionTests
{
    [Fact]
    public void Dictionary_is_distinct_under_rotation()
    {
        var c = MarkerDictionary.Codes;
        Assert.Equal(16, c.Length);
        for (int i = 0; i < c.Length; i++)
        {
            Assert.Equal(i, MarkerDictionary.Find(c[i], out int t0));
            Assert.Equal(0, t0);
            ushort r = c[i];
            for (int k = 1; k < 4; k++)
            {
                r = MarkerDictionary.Rotate(r);
                Assert.Equal(i, MarkerDictionary.Find(r, out _));
            }
            for (int j = i + 1; j < c.Length; j++) Assert.True(MarkerDictionary.Dist(c[i], c[j]) >= MarkerDictionary.MinDistance);
        }
        // Rotation must be reported: rotating the printed marker 90° clockwise reads as one turn.
        Assert.Equal(5, MarkerDictionary.Find(MarkerDictionary.Rotate(c[5]), out int turns));
        Assert.Equal(1, turns);
    }

    /// <summary>Renders marker <paramref name="id"/> with a white margin onto a quad, plus a cluttered background.</summary>
    internal static byte[] Render(int w, int h, int id, Vec2[] quad, int seed, float noise = 6)
    {
        var img = new byte[w * h];
        var rng = new Random(seed);
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
                img[y * w + x] = (byte)(90 + 60 * Math.Sin(x * 0.05 + seed) * Math.Cos(y * 0.031) + rng.Next(20));
        // Dark rectangles in the background: they must not be mistaken for markers.
        for (int k = 0; k < 12; k++)
        {
            int x0 = rng.Next(w - 60), y0 = rng.Next(h - 60), bw = 15 + rng.Next(45), bh = 15 + rng.Next(45);
            for (int y = y0; y < y0 + bh; y++) for (int x = x0; x < x0 + bw; x++) img[y * w + x] = (byte)(20 + rng.Next(15));
        }
        var H = Homography(quad);
        var inv = Invert(H);
        const float margin = 1f / 6; // one cell of white around the black border
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                double z = inv[6] * x + inv[7] * y + inv[8];
                double u = (inv[0] * x + inv[1] * y + inv[2]) / z, v = (inv[3] * x + inv[4] * y + inv[5]) / z;
                if (u < -margin || v < -margin || u > 1 + margin || v > 1 + margin) continue;
                bool white;
                if (u < 0 || v < 0 || u >= 1 || v >= 1) white = true;
                else
                {
                    int c = (int)(u * 6), r = (int)(v * 6);
                    white = r > 0 && c > 0 && r < 5 && c < 5 && MarkerDictionary.Get(MarkerDictionary.Codes[id], r - 1, c - 1);
                }
                img[y * w + x] = (byte)Math.Clamp((white ? 215 : 35) + (rng.NextDouble() * 2 - 1) * noise, 0, 255);
            }
        return img;
    }

    static double[] Homography(Vec2[] q)
    {
        double dx1 = q[1].X - q[2].X, dx2 = q[3].X - q[2].X, sx = q[0].X - q[1].X + q[2].X - q[3].X;
        double dy1 = q[1].Y - q[2].Y, dy2 = q[3].Y - q[2].Y, sy = q[0].Y - q[1].Y + q[2].Y - q[3].Y;
        double den = dx1 * dy2 - dx2 * dy1, g = (sx * dy2 - dx2 * sy) / den, k = (dx1 * sy - sx * dy1) / den;
        return [q[1].X - q[0].X + g * q[1].X, q[3].X - q[0].X + k * q[3].X, q[0].X,
                q[1].Y - q[0].Y + g * q[1].Y, q[3].Y - q[0].Y + k * q[3].Y, q[0].Y, g, k, 1];
    }

    static double[] Invert(double[] m)
    {
        double a = m[0], b = m[1], c = m[2], d = m[3], e = m[4], f = m[5], g = m[6], h = m[7], i = m[8];
        double A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g, det = a * A + b * B + c * C;
        return [A / det, -(b * i - c * h) / det, (b * f - c * e) / det, B / det, (a * i - c * g) / det, -(a * f - c * d) / det,
                C / det, -(a * h - b * g) / det, (a * e - b * d) / det];
    }

    static Vec2[] Square(float cx, float cy, float side, double angle, float skew = 0)
    {
        var q = new Vec2[4];
        for (int i = 0; i < 4; i++)
        {
            double a = angle + Math.PI / 4 + i * Math.PI / 2 - Math.PI;
            float r = side / MathF.Sqrt(2) * (1 + (i == 1 || i == 2 ? skew : -skew));
            q[i] = new Vec2(cx + r * (float)Math.Cos(a), cy + r * (float)Math.Sin(a));
        }
        return q;
    }

    [Theory]
    [InlineData(3, 320, 240, 120, 0.0, 0.0f)]
    [InlineData(7, 300, 200, 60, 0.6, 0.08f)]   // turned and seen at an angle
    [InlineData(12, 500, 300, 26, -0.3, 0.0f)]  // far away: a 26 px marker in a 640x480 frame
    [InlineData(0, 320, 240, 300, 1.2, 0.05f)]  // close up, fills most of the frame
    [InlineData(15, 150, 380, 40, 2.4, 0.15f)]
    public void Detects_marker_with_correct_id_and_corners(int id, float cx, float cy, float side, double angle, float skew)
    {
        var quad = Square(cx, cy, side, angle, skew);
        var img = Render(640, 480, id, quad, id + 1);
        var found = new List<MarkerDetection>();
        new MarkerDetector().Detect(img, 640, 480, 640, found);
        var d = Assert.Single(found);
        Assert.Equal(id, d.Id);
        Assert.True((d.Center - new Vec2(cx, cy)).Length < Math.Max(1.5f, side * 0.04f), $"centre off by {(d.Center - new Vec2(cx, cy)).Length}");
        var corners = new[] { d.C0, d.C1, d.C2, d.C3 };
        for (int i = 0; i < 4; i++) Assert.True((corners[i] - quad[i]).Length < Math.Max(2f, side * 0.06f), $"corner {i}");
    }

    [Fact]
    public void Two_markers_in_one_frame()
    {
        var a = Render(640, 480, 4, Square(160, 240, 90, 0.2), 9);
        var b = Render(640, 480, 9, Square(470, 220, 70, -0.5), 9);
        for (int i = 0; i < a.Length; i++) if (i % 640 > 330) a[i] = b[i];
        var found = new List<MarkerDetection>();
        new MarkerDetector().Detect(a, 640, 480, 640, found);
        Assert.Equal(new[] { 4, 9 }, found.Select(f => f.Id).OrderBy(x => x));
    }

    [Fact]
    public void Clutter_alone_produces_no_detections()
    {
        var det = new MarkerDetector();
        var found = new List<MarkerDetection>();
        for (int seed = 0; seed < 30; seed++)
        {
            var img = Render(640, 480, 0, Square(-500, -500, 10, 0), seed);
            det.Detect(img, 640, 480, 640, found);
            Assert.Empty(found);
        }
    }

    [Fact]
    public void Corrupted_marker_is_rejected_rather_than_guessed()
    {
        var quad = Square(320, 240, 150, 0.1);
        var img = Render(640, 480, 6, quad, 3, noise: 0);
        // Paint one inner cell the wrong colour (cell row 2, column 2 of the 6x6 grid).
        bool wasWhite = MarkerDictionary.Get(MarkerDictionary.Codes[6], 1, 1);
        float cell = 150 / 6f;
        for (int y = 0; y < 640 * 480; y++)
        {
            int px = y % 640, py = y / 640;
            float u = (px - (320 - 75)) / cell, v = (py - (240 - 75)) / cell;
            if (u > 2.15f && u < 2.85f && v > 2.15f && v < 2.85f) img[y] = (byte)(wasWhite ? 35 : 215);
        }
        var found = new List<MarkerDetection>();
        new MarkerDetector().Detect(img, 640, 480, 640, found);
        Assert.DoesNotContain(found, f => f.Id == 6 && (f.Center - new Vec2(320, 240)).Length < 30);
    }

    [Fact]
    public void Person_decoder_reads_person_class_only()
    {
        var dec = new PersonBoxDecoder();
        var scores = new float[PersonBoxDecoder.AnchorCount * PersonBoxDecoder.ClassCount];
        var boxes = new float[PersonBoxDecoder.AnchorCount * 4];
        scores[100 * 90 + 0] = 0.9f;   // person
        scores[99 * 90 + 0] = 0.85f;   // same person, overlapping anchor of the same cell → suppressed
        scores[5000 * 90 + 2] = 0.99f; // a car: ignored
        var list = new List<PersonBox>();
        dec.Decode(scores, boxes, 0.5f, list);
        var p = Assert.Single(list);
        Assert.Equal(0.9f, p.Score);
        Assert.True(p.X1 > p.X0 && p.Y1 > p.Y0);
    }

    [Fact]
    public void Tracker_smooths_locks_and_loses()
    {
        var t = new TargetTracker();
        var rng = new Random(1);
        double time = 0;
        for (int i = 0; i < 10; i++, time += 0.05)
            t.Observe(new Vec3(1 + (float)(rng.NextDouble() - 0.5) * 0.1f, 0, 3), time);
        Assert.Equal(TargetState.Locked, t.State);
        Assert.True((t.PositionAt(time) - new Vec3(1, 0, 3)).Length < 0.08f);
        t.Observe(new Vec3(9, 0, 3), time += 0.05); // one wild estimate is ignored
        Assert.True((t.PositionAt(time) - new Vec3(1, 0, 3)).Length < 0.2f);
        t.Update(time += 0.5);
        Assert.Equal(TargetState.Lost, t.State);
        t.Update(time += 1);
        Assert.Equal(TargetState.None, t.State);
    }
}
