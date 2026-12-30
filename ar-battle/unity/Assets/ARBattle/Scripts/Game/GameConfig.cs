using System;
using ARBattle.Client;
using UnityEngine;

namespace ARBattle.Game
{
    /// <summary>Settings from Resources/ARBattleConfig.json. The server address can be changed in the app.</summary>
    [Serializable]
    public sealed class GameConfig
    {
        public string serverUrl = "ws://192.168.1.10:5000/ws";
        /// <summary>"Dev" for the server's Development mode (no accounts), "Firebase" for real sign-in.</summary>
        public string authMode = "Dev";
        public string firebaseApiKey = "";
        public string firebaseEmulatorHost = "";
        /// <summary>Flips the camera image vertically if marker boxes appear mirrored on a device.</summary>
        public bool flipImageY;

        const string ServerKey = "arbattle.server";

        public bool IsDev => string.Equals(authMode, "Dev", StringComparison.OrdinalIgnoreCase);

        public string ServerUrl
        {
            get => PlayerPrefs.GetString(ServerKey, serverUrl);
            set { PlayerPrefs.SetString(ServerKey, value.Trim()); PlayerPrefs.Save(); }
        }

        const string FlipKey = "arbattle.flipY";

        /// <summary>The image flip, adjustable in the app so a device can be fixed without a rebuild.</summary>
        public bool FlipImageY
        {
            get => PlayerPrefs.GetInt(FlipKey, flipImageY ? 1 : 0) != 0;
            set { PlayerPrefs.SetInt(FlipKey, value ? 1 : 0); PlayerPrefs.Save(); }
        }

        public static GameConfig Load()
        {
            var asset = Resources.Load<TextAsset>("ARBattleConfig");
            return asset == null ? new GameConfig() : JsonUtility.FromJson<GameConfig>(asset.text);
        }
    }

    public sealed class PrefsSessionStore : ISessionStore
    {
        const string Key = "arbattle.refresh";
        public string Load() => PlayerPrefs.GetString(Key, null);
        public void Save(string refreshToken) { PlayerPrefs.SetString(Key, refreshToken); PlayerPrefs.Save(); }
        public void Clear() { PlayerPrefs.DeleteKey(Key); PlayerPrefs.Save(); }
    }
}
