using System;
using ARBattle.Core.Protocol;

namespace ARBattle.Client
{
    public enum LinkState { Offline, Connecting, Online, Rejected }

    /// <summary>
    /// Everything the game needs from the network. The UI and gameplay depend on this only, so another
    /// transport (for example Photon Fusion with a dedicated server) can replace the WebSocket one.
    /// </summary>
    public interface IGameTransport : IDisposable
    {
        LinkState State { get; }
        /// <summary>Smoothed round trip in milliseconds, or -1 before the first measurement.</summary>
        int RttMs { get; }
        void Start();
        void Send(Message message);
        /// <summary>Call from the main thread until it returns false.</summary>
        bool TryReceive(out Message message);
    }
}
