using System.Net.WebSockets;
using System.Text;
using System.Threading.Channels;
using ARBattle.Core.Protocol;

namespace ARBattle.Server;

/// <summary>One authenticated socket. Writes go through a bounded queue so a slow phone never blocks a match.</summary>
public sealed class Connection(WebSocket socket)
{
    readonly Channel<string> _out = Channel.CreateBounded<string>(256);
    double _tokens = 60;
    long _refilled = Environment.TickCount64;
    string? _closeReason;

    public long LastReceived { get; private set; } = Environment.TickCount64;

    public void Send(Message m) { if (!_out.Writer.TryWrite(Codec.Encode(m))) socket.Abort(); }

    /// <summary>Close after flushing. The client treats a policy close as final and does not retry.</summary>
    /// <remarks>The first reason wins, so the final "closing" never hides why a connection was refused.</remarks>
    public void Reject(string reason) { _closeReason ??= reason; _out.Writer.TryComplete(); }
    public void Abort() { _out.Writer.TryComplete(); socket.Abort(); }

    public async Task WriteLoop(CancellationToken ct)
    {
        await foreach (var s in _out.Reader.ReadAllAsync(ct))
            await socket.SendAsync(Encoding.UTF8.GetBytes(s), WebSocketMessageType.Text, true, ct);
        if (socket.State is WebSocketState.Open or WebSocketState.CloseReceived)
            await socket.CloseOutputAsync(_closeReason == null ? WebSocketCloseStatus.NormalClosure : WebSocketCloseStatus.PolicyViolation,
                _closeReason, ct);
    }

    /// <returns>null when the peer closed, sent too much, or sent too fast</returns>
    public async Task<string?> Receive(CancellationToken ct)
    {
        var buf = new byte[Wire.MaxClientMessageBytes];
        int n = 0;
        while (true)
        {
            if (n == buf.Length) { Reject("message too large"); return null; }
            var r = await socket.ReceiveAsync(buf.AsMemory(n), ct);
            if (r.MessageType != WebSocketMessageType.Text) return null;
            n += r.Count;
            if (!r.EndOfMessage) continue;

            long now = Environment.TickCount64;
            LastReceived = now;
            _tokens = Math.Min(60, _tokens + (now - _refilled) * 0.03); // 30 messages per second
            _refilled = now;
            if (--_tokens < 0) { Reject("too many messages"); return null; }
            return Encoding.UTF8.GetString(buf, 0, n);
        }
    }
}
