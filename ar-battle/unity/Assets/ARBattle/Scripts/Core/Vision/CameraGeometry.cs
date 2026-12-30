using System;

namespace ARBattle.Core.Vision
{
    /// <summary>
    /// The 2D affine part of an AR display matrix. The background shader samples the camera texture at
    /// tex = [u v 1]·M (row vector), where (u, v) are viewport coordinates with the origin bottom-left.
    /// </summary>
    public struct DisplayTransform
    {
        /// <summary>tex.x = A·u + B·v + C, tex.y = D·u + E·v + F</summary>
        public float A, B, C, D, E, F;

        public DisplayTransform(float a, float b, float c, float d, float e, float f) { A = a; B = b; C = c; D = d; E = e; F = f; }

        public static DisplayTransform Identity => new DisplayTransform(1, 0, 0, 0, 1, 0);

        public Vec2 ViewportToTexture(Vec2 vp) => new Vec2(A * vp.X + B * vp.Y + C, D * vp.X + E * vp.Y + F);

        /// <summary>Inverse of <see cref="ViewportToTexture"/>. A degenerate matrix maps nothing and returns the input.</summary>
        public Vec2 TextureToViewport(Vec2 tex)
        {
            float det = A * E - B * D;
            if (Math.Abs(det) < 1e-6f) return tex;
            float x = tex.X - C, y = tex.Y - F;
            return new Vec2((E * x - B * y) / det, (A * y - D * x) / det);
        }
    }

    public static class CameraGeometry
    {
        /// <summary>
        /// Camera-image pixel (origin top-left, rows downward) to camera-texture coordinates. A GL texture's t = 0
        /// is the first row in memory, which for a camera frame is the top row, so the two agree as they are.
        /// <paramref name="flipY"/> is the escape hatch for a device that stores its frames the other way up.
        /// </summary>
        public static Vec2 ImageToTexture(float x, float y, int width, int height, bool flipY)
        {
            float u = x / width, v = y / height;
            return new Vec2(u, flipY ? 1 - v : v);
        }

        /// <summary>Pinhole depth of a square of known size: the distance along the optical axis.</summary>
        public static float DepthM(float focalPx, float sizeM, float sidePx) => sidePx <= 1 ? float.NaN : focalPx * sizeM / sidePx;

        /// <summary>Distance along a ray that makes the given cosine with the optical axis, for a point at this depth.</summary>
        public static float RayDistanceM(float depthM, float cosine) => depthM / Math.Max(0.2f, cosine);
    }
}
