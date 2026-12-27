using System;
using System.Collections.Generic;

namespace ARBattle.Core.Vision
{
    public struct Vec2
    {
        public float X, Y;
        public Vec2(float x, float y) { X = x; Y = y; }
        public static Vec2 operator +(Vec2 a, Vec2 b) => new Vec2(a.X + b.X, a.Y + b.Y);
        public static Vec2 operator -(Vec2 a, Vec2 b) => new Vec2(a.X - b.X, a.Y - b.Y);
        public static Vec2 operator *(Vec2 a, float k) => new Vec2(a.X * k, a.Y * k);
        public float Length => (float)Math.Sqrt(X * X + Y * Y);
        public static float Cross(Vec2 a, Vec2 b) => a.X * b.Y - a.Y * b.X;
    }

    public struct MarkerDetection
    {
        public int Id;
        /// <summary>Image pixels, clockwise from the marker's own top-left corner.</summary>
        public Vec2 C0, C1, C2, C3;
        public Vec2 Center;

        /// <summary>
        /// Apparent side in pixels. Turning sideways shortens one pair of edges only, so the longer pair
        /// gives the range of a marker worn on a body better than an average does.
        /// </summary>
        public float SidePx => Math.Max(((C1 - C0).Length + (C2 - C3).Length) / 2,
                                        ((C2 - C1).Length + (C3 - C0).Length) / 2);
    }

    /// <summary>
    /// Finds fiducial markers in an 8-bit luminance image: adaptive threshold → connected dark regions →
    /// quad fit → perspective sampling → exact code match. Reuses its buffers; one instance per thread.
    /// </summary>
    public sealed class MarkerDetector
    {
        const int MinSidePx = 14;
        const int ThresholdBias = 7;
        const int Radius = 11;

        struct Run { public int Y, X0, X1, Parent; }
        struct Blob { public int MinX, MinY, MaxX, MaxY, Head; }

        byte[] _half = Array.Empty<byte>();
        int[] _columns = Array.Empty<int>();
        int[] _next = Array.Empty<int>();
        int[] _blobOf = Array.Empty<int>();
        Run[] _runs = new Run[4096];
        int _runCount;
        readonly List<Blob> _blobs = new List<Blob>();
        readonly List<Vec2> _pts = new List<Vec2>();
        readonly List<Vec2> _hull = new List<Vec2>();
        readonly Vec2[] _q = new Vec2[4];
        readonly float[] _h = new float[8];
        readonly float[] _cell = new float[MarkerDictionary.Cells * MarkerDictionary.Cells];

        public void Detect(byte[] lum, int width, int height, int stride, List<MarkerDetection> results)
        {
            results.Clear();
            // Fine scale finds distant markers; the 4x reduced image finds markers that fill the view.
            Scan(lum, width, height, stride, lum, width, height, stride, 1, results);
            int w = width / 4, h = height / 4;
            if (w < 40 || h < 40) return;
            Shrink4(lum, w, h, stride);
            Scan(_half, w, h, w, lum, width, height, stride, 4, results);
        }

        void Shrink4(byte[] src, int w, int h, int stride)
        {
            if (_half.Length < w * h) _half = new byte[w * h];
            for (int y = 0; y < h; y++)
                for (int x = 0; x < w; x++)
                {
                    int s = 0;
                    for (int j = 0; j < 4; j++)
                    {
                        int o = (y * 4 + j) * stride + x * 4;
                        s += src[o] + src[o + 1] + src[o + 2] + src[o + 3];
                    }
                    _half[y * w + x] = (byte)(s >> 4);
                }
        }

        void Scan(byte[] img, int w, int h, int stride, byte[] full, int fw, int fh, int fstride, int scale,
                  List<MarkerDetection> results)
        {
            FindRuns(img, w, h, stride);
            CollectBlobs(w, h);
            foreach (var b in _blobs)
            {
                if (!FitQuad(b)) continue;
                for (int i = 0; i < 4; i++)
                    _q[i] = new Vec2((_q[i].X + 0.5f) * scale - 0.5f, (_q[i].Y + 0.5f) * scale - 0.5f);
                if (!Decode(full, fw, fh, fstride, out var det)) continue;
                bool duplicate = false;
                foreach (var r in results)
                    if ((r.Center - det.Center).Length < Math.Max(r.SidePx, det.SidePx) * 0.5f) { duplicate = true; break; }
                if (!duplicate) results.Add(det);
            }
        }

        /// <summary>Thresholds against a sliding box mean and emits horizontal dark runs joined by union-find.</summary>
        void FindRuns(byte[] img, int w, int h, int stride)
        {
            if (_columns.Length < w) _columns = new int[w];
            Array.Clear(_columns, 0, w);
            _runCount = 0;
            for (int y = 0; y < Radius && y < h; y++) AddRow(img, y * stride, w, 1);

            int prevStart = 0, prevEnd = 0;
            for (int y = 0; y < h; y++)
            {
                if (y + Radius < h) AddRow(img, (y + Radius) * stride, w, 1);
                if (y - Radius - 1 >= 0) AddRow(img, (y - Radius - 1) * stride, w, -1);
                int rows = Math.Min(h - 1, y + Radius) - Math.Max(0, y - Radius) + 1;

                int sum = 0, cols = 0;
                for (int x = 0; x < Radius && x < w; x++) { sum += _columns[x]; cols++; }
                int rowStart = _runCount, open = -1, p = y * stride;
                for (int x = 0; x < w; x++)
                {
                    if (x + Radius < w) { sum += _columns[x + Radius]; cols++; }
                    if (x - Radius - 1 >= 0) { sum -= _columns[x - Radius - 1]; cols--; }
                    bool dark = (img[p + x] + ThresholdBias) * rows * cols < sum;
                    if (dark) { if (open < 0) open = x; }
                    else if (open >= 0) { AddRun(y, open, x - 1); open = -1; }
                }
                if (open >= 0) AddRun(y, open, w - 1);

                // 4-connectivity keeps the border from leaking into touching background corners.
                int a = prevStart, b = rowStart;
                while (a < prevEnd && b < _runCount)
                {
                    if (_runs[a].X1 < _runs[b].X0) a++;
                    else if (_runs[b].X1 < _runs[a].X0) b++;
                    else { Union(a, b); if (_runs[a].X1 < _runs[b].X1) a++; else b++; }
                }
                prevStart = rowStart; prevEnd = _runCount;
            }
        }

        void AddRow(byte[] img, int o, int w, int sign)
        {
            var c = _columns;
            if (sign > 0) for (int x = 0; x < w; x++) c[x] += img[o + x];
            else for (int x = 0; x < w; x++) c[x] -= img[o + x];
        }

        void AddRun(int y, int x0, int x1)
        {
            if (_runCount == _runs.Length) Array.Resize(ref _runs, _runs.Length * 2);
            _runs[_runCount] = new Run { Y = y, X0 = x0, X1 = x1, Parent = _runCount };
            _runCount++;
        }

        int Root(int i)
        {
            while (_runs[i].Parent != i) { _runs[i].Parent = _runs[_runs[i].Parent].Parent; i = _runs[i].Parent; }
            return i;
        }

        void Union(int a, int b)
        {
            a = Root(a); b = Root(b);
            if (a < b) _runs[b].Parent = a; else _runs[a].Parent = b;
        }

        void CollectBlobs(int w, int h)
        {
            _blobs.Clear();
            if (_next.Length < _runCount) { _next = new int[_runs.Length]; _blobOf = new int[_runs.Length]; }
            for (int i = _runCount - 1; i >= 0; i--) _blobOf[i] = -1;
            for (int i = 0; i < _runCount; i++)
            {
                int root = Root(i), bi = _blobOf[root];
                var r = _runs[i];
                if (bi < 0)
                {
                    _blobOf[root] = _blobs.Count;
                    _next[i] = -1;
                    _blobs.Add(new Blob { MinX = r.X0, MaxX = r.X1, MinY = r.Y, MaxY = r.Y, Head = i });
                    continue;
                }
                var b = _blobs[bi];
                b.MinX = Math.Min(b.MinX, r.X0); b.MaxX = Math.Max(b.MaxX, r.X1); b.MaxY = r.Y;
                _next[i] = b.Head; b.Head = i;
                _blobs[bi] = b;
            }
            _blobs.RemoveAll(b =>
            {
                int bw = b.MaxX - b.MinX + 1, bh = b.MaxY - b.MinY + 1;
                return bw < MinSidePx * 0.6f || bh < MinSidePx * 0.6f || Math.Max(bw, bh) < MinSidePx
                    || bw > bh * 4 || bh > bw * 4
                    || b.MinX == 0 || b.MinY == 0 || b.MaxX == w - 1 || b.MaxY == h - 1;
            });
        }

        bool FitQuad(Blob b)
        {
            _pts.Clear();
            for (int i = b.Head; i >= 0; i = _next[i])
            {
                _pts.Add(new Vec2(_runs[i].X0 - 0.5f, _runs[i].Y));
                _pts.Add(new Vec2(_runs[i].X1 + 0.5f, _runs[i].Y));
            }
            Hull();
            int n = _hull.Count;
            if (n < 4) return false;

            var c = new Vec2();
            foreach (var p in _hull) c += p;
            c *= 1f / n;
            int i0 = Farthest(p => (p - c).Length);
            var q0 = _hull[i0];
            var q2 = _hull[Farthest(p => (p - q0).Length)];
            var d = q2 - q0;
            var q1 = _hull[Farthest(p => Vec2.Cross(p - q0, d))];
            var q3 = _hull[Farthest(p => -Vec2.Cross(p - q0, d))];
            _q[0] = q0; _q[1] = q1; _q[2] = q2; _q[3] = q3;

            float area = Area(_q), hullArea = HullArea();
            if (Math.Abs(area) < 80 || Math.Abs(area) < hullArea * 0.82f) return false;
            RefineEdges();
            area = Area(_q);
            if (area < 0) { var t = _q[1]; _q[1] = _q[3]; _q[3] = t; area = -area; } // clockwise in image space
            // Convexity, and edges long enough to hold six cells.
            for (int i = 0; i < 4; i++)
            {
                var e1 = _q[(i + 1) % 4] - _q[i]; var e2 = _q[(i + 2) % 4] - _q[(i + 1) % 4];
                if (Vec2.Cross(e1, e2) <= 0 || e1.Length < MinSidePx * 0.5f) return false;
            }
            return true;
        }

        int Farthest(Func<Vec2, float> f)
        {
            int best = 0; float v = float.MinValue;
            for (int i = 0; i < _hull.Count; i++) { float x = f(_hull[i]); if (x > v) { v = x; best = i; } }
            return best;
        }

        void Hull()
        {
            _pts.Sort((a, b) => a.X != b.X ? a.X.CompareTo(b.X) : a.Y.CompareTo(b.Y));
            _hull.Clear();
            for (int pass = 0; pass < 2; pass++)
            {
                int start = _hull.Count;
                for (int k = 0; k < _pts.Count; k++)
                {
                    var p = _pts[pass == 0 ? k : _pts.Count - 1 - k];
                    while (_hull.Count >= start + 2
                           && Vec2.Cross(_hull[_hull.Count - 1] - _hull[_hull.Count - 2], p - _hull[_hull.Count - 1]) <= 0)
                        _hull.RemoveAt(_hull.Count - 1);
                    _hull.Add(p);
                }
                _hull.RemoveAt(_hull.Count - 1);
            }
        }

        static float Area(Vec2[] q)
        {
            float a = 0;
            for (int i = 0; i < 4; i++) a += Vec2.Cross(q[i], q[(i + 1) & 3]);
            return a / 2;
        }

        float HullArea()
        {
            float a = 0;
            for (int i = 0; i < _hull.Count; i++) a += Vec2.Cross(_hull[i], _hull[(i + 1) % _hull.Count]);
            return Math.Abs(a / 2);
        }

        /// <summary>Refit each edge to the region's outline (total least squares) and re-intersect the corners.</summary>
        void RefineEdges()
        {
            var p = new Vec2[4]; var dir = new Vec2[4];
            for (int e = 0; e < 4; e++)
            {
                Vec2 a = _q[e], b = _q[(e + 1) & 3], ab = b - a;
                float len = ab.Length;
                if (len < 1) return;
                ab *= 1 / len;
                float n = 0, sx = 0, sy = 0, sxx = 0, syy = 0, sxy = 0, tol = Math.Max(1.2f, len * 0.05f);
                foreach (var v in _pts)
                {
                    var r = v - a;
                    float along = r.X * ab.X + r.Y * ab.Y;
                    if (along < len * 0.1f || along > len * 0.9f || Math.Abs(Vec2.Cross(ab, r)) > tol) continue;
                    n++; sx += r.X; sy += r.Y; sxx += r.X * r.X; syy += r.Y * r.Y; sxy += r.X * r.Y;
                }
                if (n < 4) { p[e] = a; dir[e] = ab; continue; }
                float mx = sx / n, my = sy / n;
                double ang = 0.5 * Math.Atan2(2 * (sxy / n - mx * my), (sxx / n - mx * mx) - (syy / n - my * my));
                p[e] = a + new Vec2(mx, my);
                dir[e] = new Vec2((float)Math.Cos(ang), (float)Math.Sin(ang));
            }
            var q = new Vec2[4];
            for (int e = 0; e < 4; e++)
            {
                int f = (e + 3) & 3;
                float den = Vec2.Cross(dir[f], dir[e]);
                if (Math.Abs(den) < 0.2f) return;
                q[e] = p[f] + dir[f] * (Vec2.Cross(p[e] - p[f], dir[e]) / den);
                if ((q[e] - _q[e]).Length > Math.Max(3f, (_q[(e + 1) & 3] - _q[e]).Length * 0.25f)) return;
            }
            Array.Copy(q, _q, 4);
        }

        bool Decode(byte[] img, int w, int h, int stride, out MarkerDetection det)
        {
            det = default;
            if (!SquareToQuad()) return false;
            const int N = MarkerDictionary.Cells;
            float min = 255, max = 0;
            for (int r = 0; r < N; r++)
                for (int c = 0; c < N; c++)
                {
                    float s = 0;
                    for (int j = -1; j <= 1; j++)
                        for (int i = -1; i <= 1; i++)
                        {
                            float v = Sample(img, w, h, stride, (c + 0.5f + i * 0.22f) / N, (r + 0.5f + j * 0.22f) / N);
                            if (v < 0) return false;
                            s += v;
                        }
                    s /= 9;
                    _cell[r * N + c] = s;
                    if (s < min) min = s;
                    if (s > max) max = s;
                }
            if (max - min < 25) return false;
            float mid = (min + max) / 2;

            int code = 0;
            for (int r = 0; r < N; r++)
                for (int c = 0; c < N; c++)
                {
                    bool white = _cell[r * N + c] > mid;
                    if (r == 0 || c == 0 || r == N - 1 || c == N - 1) { if (white) return false; }
                    else if (white) code |= 1 << (15 - ((r - 1) * 4 + c - 1));
                }

            // Printed markers have a white margin. Requiring it rejects most accidental dark quads.
            int dim = 0;
            for (int i = 0; i < N; i++)
            {
                float t = (i + 0.5f) / N, o = 0.55f / N;
                if (Sample(img, w, h, stride, t, -o) < mid) dim++;
                if (Sample(img, w, h, stride, t, 1 + o) < mid) dim++;
                if (Sample(img, w, h, stride, -o, t) < mid) dim++;
                if (Sample(img, w, h, stride, 1 + o, t) < mid) dim++;
            }
            if (dim > 3) return false;

            int id = MarkerDictionary.Find((ushort)code, out int turns);
            if (id < 0) return false;
            det.Id = id;
            det.C0 = _q[turns & 3]; det.C1 = _q[(turns + 1) & 3];
            det.C2 = _q[(turns + 2) & 3]; det.C3 = _q[(turns + 3) & 3];
            det.Center = Project(0.5f, 0.5f);
            return true;
        }

        /// <summary>Homography mapping the unit square to _q (Heckbert).</summary>
        bool SquareToQuad()
        {
            Vec2 a = _q[0], b = _q[1], c = _q[2], d = _q[3];
            Vec2 d1 = b - c, d2 = d - c, s = a - b + c - d;
            float den = Vec2.Cross(d1, d2);
            if (Math.Abs(den) < 1e-6f) return false;
            float g = Vec2.Cross(s, d2) / den, k = Vec2.Cross(d1, s) / den;
            _h[0] = b.X - a.X + g * b.X; _h[1] = d.X - a.X + k * d.X; _h[2] = a.X;
            _h[3] = b.Y - a.Y + g * b.Y; _h[4] = d.Y - a.Y + k * d.Y; _h[5] = a.Y;
            _h[6] = g; _h[7] = k;
            return true;
        }

        Vec2 Project(float u, float v)
        {
            float z = _h[6] * u + _h[7] * v + 1;
            return new Vec2((_h[0] * u + _h[1] * v + _h[2]) / z, (_h[3] * u + _h[4] * v + _h[5]) / z);
        }

        /// <returns>Bilinear luminance, or -1 outside the image</returns>
        float Sample(byte[] img, int w, int h, int stride, float u, float v)
        {
            var p = Project(u, v);
            int x = (int)Math.Floor(p.X), y = (int)Math.Floor(p.Y);
            if (x < 0 || y < 0 || x >= w - 1 || y >= h - 1) return -1;
            float fx = p.X - x, fy = p.Y - y;
            int o = y * stride + x;
            return (img[o] * (1 - fx) + img[o + 1] * fx) * (1 - fy) + (img[o + stride] * (1 - fx) + img[o + stride + 1] * fx) * fy;
        }
    }
}
