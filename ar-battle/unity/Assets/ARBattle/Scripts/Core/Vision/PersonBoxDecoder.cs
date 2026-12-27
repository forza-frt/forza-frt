using System;
using System.Collections.Generic;

namespace ARBattle.Core.Vision
{
    public struct PersonBox
    {
        /// <summary>Normalised to the square model input, origin top-left.</summary>
        public float X0, Y0, X1, Y1, Score;
    }

    /// <summary>
    /// Decodes raw EfficientDet-Lite0 (320 px) output. Only the "person" class is ever read,
    /// and nothing about who the person is: no face, embedding or identity is computed.
    /// </summary>
    public sealed class PersonBoxDecoder
    {
        public const int InputSize = 320;
        public const int AnchorCount = 19206;
        public const int ClassCount = 90;
        public const int PersonClass = 0;

        readonly float[] _anchors = new float[AnchorCount * 4]; // cy, cx, h, w in pixels
        readonly List<PersonBox> _all = new List<PersonBox>();

        public PersonBoxDecoder()
        {
            int n = 0;
            double[] aspects = { 1.0, 2.0, 0.5 };
            foreach (int feat in new[] { 40, 20, 10, 5, 3 })
            {
                double stride = (double)InputSize / feat;
                for (int y = 0; y < feat; y++)
                    for (int x = 0; x < feat; x++)
                        for (int o = 0; o < 3; o++)
                            foreach (double a in aspects)
                            {
                                double size = 3.0 * stride * Math.Pow(2, o / 3.0), r = Math.Sqrt(a);
                                _anchors[n++] = (float)((y + 0.5) * stride);
                                _anchors[n++] = (float)((x + 0.5) * stride);
                                _anchors[n++] = (float)(size / r);
                                _anchors[n++] = (float)(size * r);
                            }
            }
        }

        public void Decode(ReadOnlySpan<float> scores, ReadOnlySpan<float> boxes, float minScore, List<PersonBox> result)
        {
            _all.Clear();
            for (int i = 0; i < AnchorCount; i++)
            {
                float s = scores[i * ClassCount + PersonClass];
                if (s < minScore) continue;
                int k = i * 4;
                float ah = _anchors[k + 2], aw = _anchors[k + 3];
                float cy = boxes[k] * ah + _anchors[k], cx = boxes[k + 1] * aw + _anchors[k + 1];
                float h = (float)Math.Exp(boxes[k + 2]) * ah, w = (float)Math.Exp(boxes[k + 3]) * aw;
                _all.Add(new PersonBox
                {
                    X0 = (cx - w / 2) / InputSize, X1 = (cx + w / 2) / InputSize,
                    Y0 = (cy - h / 2) / InputSize, Y1 = (cy + h / 2) / InputSize, Score = s
                });
            }
            _all.Sort((a, b) => b.Score.CompareTo(a.Score));
            result.Clear();
            foreach (var c in _all)
            {
                bool keep = true;
                foreach (var r in result) if (IoU(c, r) > 0.5f) { keep = false; break; }
                if (keep) result.Add(c);
            }
        }

        static float IoU(PersonBox a, PersonBox b)
        {
            float w = Math.Min(a.X1, b.X1) - Math.Max(a.X0, b.X0), h = Math.Min(a.Y1, b.Y1) - Math.Max(a.Y0, b.Y0);
            if (w <= 0 || h <= 0) return 0;
            float i = w * h;
            return i / ((a.X1 - a.X0) * (a.Y1 - a.Y0) + (b.X1 - b.X0) * (b.Y1 - b.Y0) - i);
        }
    }
}
