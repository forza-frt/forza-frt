using System;
using System.Threading;
using System.Threading.Tasks;
using ARBattle.Client;
using ARBattle.Core.Protocol;
using UnityEngine;

namespace ARBattle.Game
{
    /// <summary>Owns sign-in and the transport. Messages are delivered on the main thread by <see cref="Pump"/>.</summary>
    public sealed class GameNet : IDisposable
    {
        readonly GameConfig _config;
        public readonly FirebaseAuthClient Auth;
        IGameTransport _transport;

        public event Action<Message> Received;

        public GameNet(GameConfig config)
        {
            _config = config;
            if (!config.IsDev)
                Auth = new FirebaseAuthClient(config.firebaseApiKey, new PrefsSessionStore(),
                    string.IsNullOrEmpty(config.firebaseEmulatorHost) ? null : config.firebaseEmulatorHost);
        }

        public bool CanConnect => _config.IsDev || Auth.HasSession;
        public LinkState State => _transport?.State ?? LinkState.Offline;
        public int RttMs => _transport?.RttMs ?? -1;
        public string LastError => (_transport as WebSocketTransport)?.LastError;

        public void Connect()
        {
            Disconnect();
            if (!Uri.TryCreate(_config.ServerUrl, UriKind.Absolute, out var uri) || (uri.Scheme != "ws" && uri.Scheme != "wss"))
                throw new ArgumentException("Адрес сервера должен начинаться с ws:// или wss://");
            Func<CancellationToken, Task<string>> token = _config.IsDev
                ? (Func<CancellationToken, Task<string>>)(_ => Task.FromResult("dev:" + DeviceId()))
                : Auth.GetToken;
            _transport = new WebSocketTransport(uri, token);
            _transport.Start();
        }

        public void Disconnect()
        {
            _transport?.Dispose();
            _transport = null;
        }

        public void Send(Message m) => _transport?.Send(m);

        public void Pump()
        {
            if (_transport == null) return;
            // Bounded so a burst of messages cannot freeze a frame.
            for (int i = 0; i < 64 && _transport.TryReceive(out var m); i++) Received?.Invoke(m);
        }

        /// <summary>Random per install, so two copies of the app on one PC are different players.</summary>
        static string DeviceId()
        {
            const string key = "arbattle.device";
            var id = PlayerPrefs.GetString(key, "");
            if (id.Length == 0) { id = Guid.NewGuid().ToString("N"); PlayerPrefs.SetString(key, id); PlayerPrefs.Save(); }
            return id;
        }

        public void Dispose() => Disconnect();
    }
}
