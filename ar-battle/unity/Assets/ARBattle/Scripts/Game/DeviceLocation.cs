using System;
using System.Collections;
using ARBattle.Core;
using ARBattle.Core.Protocol;
using UnityEngine;
#if UNITY_ANDROID
using UnityEngine.Android;
#endif

namespace ARBattle.Game
{
    /// <summary>GPS for matchmaking. Coordinates are coarsened to ~10 m before they leave the phone.</summary>
    public sealed class DeviceLocation
    {
        double _lastLat, _lastLon, _lastTime;
        float _speed;

        /// <summary>Calls back with a fix, or with null and a reason.</summary>
        public IEnumerator Get(Action<LocationFix, string> done)
        {
#if UNITY_ANDROID
            if (!Permission.HasUserAuthorizedPermission(Permission.FineLocation))
            {
                Permission.RequestUserPermission(Permission.FineLocation);
                float until = Time.realtimeSinceStartup + 20;
                while (!Permission.HasUserAuthorizedPermission(Permission.FineLocation) && Time.realtimeSinceStartup < until)
                    yield return null;
            }
#endif
#if UNITY_IOS
            // iOS asks for permission on the first Start(); until then isEnabledByUser can read false.
            if (Input.location.status == LocationServiceStatus.Stopped) Input.location.Start(5f, 1f);
#else
            if (!Input.location.isEnabledByUser) { done(null, "Включите геолокацию и разрешите её для AR Battle"); yield break; }
            if (Input.location.status != LocationServiceStatus.Running) Input.location.Start(5f, 1f);
#endif
            float deadline = Time.realtimeSinceStartup + 20;
            while (Input.location.status == LocationServiceStatus.Initializing && Time.realtimeSinceStartup < deadline)
                yield return new WaitForSecondsRealtime(0.25f);
            if (Input.location.status == LocationServiceStatus.Failed) { done(null, "Разрешите AR Battle доступ к геолокации в настройках телефона"); yield break; }
            if (Input.location.status != LocationServiceStatus.Running) { done(null, "Не удалось определить местоположение"); yield break; }

            var d = Input.location.lastData;
            double dt = d.timestamp - _lastTime;
            if (_lastTime > 0 && dt >= 3 && dt <= 120)
            {
                // GPS wanders by its accuracy while standing still; only movement beyond that counts.
                double moved = Geo.DistanceM(_lastLat, _lastLon, d.latitude, d.longitude) - d.horizontalAccuracy;
                _speed = moved > 0 ? (float)(moved / dt) : 0f;
            }
            _lastLat = d.latitude; _lastLon = d.longitude; _lastTime = d.timestamp;

            done(new LocationFix
            {
                Lat = Geo.Coarsen(d.latitude),
                Lon = Geo.Coarsen(d.longitude),
                AccuracyM = d.horizontalAccuracy,
                SpeedMps = _speed,
            }, null);
        }
    }
}
