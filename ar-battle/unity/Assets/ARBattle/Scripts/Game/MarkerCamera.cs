using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using ARBattle.Core.Vision;
using UnityEngine;
using UnityEngine.XR.ARFoundation;
using UnityEngine.XR.ARSubsystems;

namespace ARBattle.Game
{
    /// <summary>One marker seen in one camera frame, placed in AR world space.</summary>
    public struct MarkerSighting
    {
        public int Id;
        public Vector3 World;
        public float RangeM;
        /// <summary>Time.realtimeSinceStartupAsDouble when the frame was taken.</summary>
        public double Time;
    }

    /// <summary>
    /// Reads the camera's luminance plane, finds markers on a worker thread and turns each one into a world
    /// position: the ray through the marker centre, at the range given by its apparent size.
    /// </summary>
    public sealed class MarkerCamera : MonoBehaviour
    {
        public ARCameraManager CameraManager;
        public Camera Camera;
        public float MarkerSizeM = 0.18f;
        public bool FlipImageY;

        /// <summary>Raised on the main thread.</summary>
        public event Action<MarkerSighting> Seen;
        public int FramesPerSecond { get; private set; }

        readonly MarkerDetector _detector = new MarkerDetector();
        readonly List<MarkerDetection> _found = new List<MarkerDetection>();
        byte[] _lum = Array.Empty<byte>();
        Task _job;
        Snapshot _shot;
        Matrix4x4? _display;
        int _frames;
        float _fpsSince;

        struct Snapshot
        {
            public Vector3 Pos;
            public Quaternion Rot;
            public Matrix4x4 InvProjection;
            public Matrix4x4 Display;
            public int W, H;
            public float Fx;
            public double Time;
        }

        void OnEnable() { if (CameraManager != null) CameraManager.frameReceived += OnFrame; }
        void OnDisable() { if (CameraManager != null) CameraManager.frameReceived -= OnFrame; }

        void OnFrame(ARCameraFrameEventArgs e) { if (e.displayMatrix.HasValue) _display = e.displayMatrix; }

        void Update()
        {
            if (Time.unscaledTime - _fpsSince >= 1f) { FramesPerSecond = _frames; _frames = 0; _fpsSince = Time.unscaledTime; }

            if (_job != null)
            {
                if (!_job.IsCompleted) return;
                if (_job.IsFaulted) Debug.LogException(_job.Exception);
                else Publish();
                _job = null;
            }
            if (_display == null || !CameraManager.TryAcquireLatestCpuImage(out var image)) return;
            using (image)
            {
                if (!CameraManager.TryGetIntrinsics(out var k) || image.planeCount < 1) return;
                var plane = image.GetPlane(0);
                if (_lum.Length != plane.data.Length) _lum = new byte[plane.data.Length];
                plane.data.CopyTo(_lum);
                _shot = new Snapshot
                {
                    Pos = Camera.transform.position,
                    Rot = Camera.transform.rotation,
                    InvProjection = Camera.projectionMatrix.inverse,
                    Display = _display.Value,
                    W = image.width,
                    H = image.height,
                    // Intrinsics may describe a different resolution than the CPU image.
                    Fx = k.focalLength.x * image.width / Mathf.Max(1, k.resolution.x),
                    Time = Time.realtimeSinceStartupAsDouble,
                };
                int w = image.width, h = image.height, stride = plane.rowStride;
                var lum = _lum;
                _job = Task.Run(() => _detector.Detect(lum, w, h, stride, _found));
                _frames++;
            }
        }

        void Publish()
        {
            foreach (var d in _found)
            {
                float depth = CameraGeometry.DepthM(_shot.Fx, MarkerSizeM, d.SidePx);
                if (float.IsNaN(depth)) continue;
                var dir = RayThrough(d.Center.X, d.Center.Y, out float cosine);
                Seen?.Invoke(new MarkerSighting
                {
                    Id = d.Id,
                    RangeM = depth,
                    // The pinhole range is a depth along the optical axis, not along the ray.
                    World = _shot.Pos + dir * CameraGeometry.RayDistanceM(depth, cosine),
                    Time = _shot.Time,
                });
            }
        }

        /// <summary>World direction through a CPU-image pixel (origin top-left).</summary>
        Vector3 RayThrough(float x, float y, out float cosine)
        {
            var tex = CameraGeometry.ImageToTexture(x, y, _shot.W, _shot.H, FlipImageY);
            var vp = Affine(_shot.Display).TextureToViewport(tex);
            var clip = new Vector4(vp.X * 2 - 1, vp.Y * 2 - 1, 1, 1);
            var view = _shot.InvProjection * clip;
            var local = new Vector3(view.x / view.w, view.y / view.w, -view.z / view.w).normalized;
            cosine = local.z;
            return _shot.Rot * local;
        }

        /// <summary>The background shader computes tex = [u v 1]·M with M's rows 0–2 and columns 0–1.</summary>
        static DisplayTransform Affine(Matrix4x4 m) =>
            new DisplayTransform(m[0, 0], m[1, 0], m[2, 0], m[0, 1], m[1, 1], m[2, 1]);

        /// <summary>For the debug overlay: where a world point is on screen, or null if behind the camera.</summary>
        public Vector2? ToScreen(Vector3 world)
        {
            var s = Camera.WorldToScreenPoint(world);
            return s.z > 0 ? new Vector2(s.x, s.y) : (Vector2?)null;
        }
    }
}
