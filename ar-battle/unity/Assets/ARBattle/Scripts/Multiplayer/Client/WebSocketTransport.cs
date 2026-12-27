using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using ARBattle.Core.Protocol;

namespace ARBattle.Client
{
    /// <summary>WebSocket link that authenticates and reconnects by itself. The server restores match state on Welcome.</summary>
    public sealed class WebSocketTransport : IGameTransport
    {
        readonly Uri _uri;
        readonly Func<CancellationToken, Task<string>> _token;
        readonly ConcurrentQueue<Message> _inbox = new ConcurrentQueue<Message>();
        readonly ConcurrentQueue<Message> _outbox = new ConcurrentQueue<Message>();
        readonly SemaphoreSlim _outSignal = new SemaphoreSlim(0);
        readonly CancellationTokenSource _stop = new CancellationTokenSource();
        static readonly Stopwatch Clock = Stopwatch.StartNew();
        volatile int _state, _rtt = -1;
        long _lastReceived;
        int _started;

        public LinkState State => (LinkState)_state;
        public int RttMs => _rtt;
        /// <summary>Last connection problem, for the diagnostics screen.</summary>
        public string LastError { get; private set; }

        public WebSocketTransport(Uri uri, Func<CancellationToken, Task<string>> token) { _uri = uri; _token = token; }

        public void Start()
        {
            if (Interlocked.Exchange(ref _started, 1) == 0) Task.Run(Run);
        }

        public bool TryReceive(out Message m) => _inbox.TryDequeue(out m);

        public void Send(Message m)
        {
            // Actions are only meaningful now: a shot queued offline must not fire after a reconnect.
            if (State != LinkState.Online) return;
            _outbox.Enqueue(m);
            _outSignal.Release();
        }

        async Task Run()
        {
            int failures = 0;
            while (!_stop.IsCancellationRequested)
            {
                _state = (int)LinkState.Connecting;
                using (var ws = new ClientWebSocket())
                using (var cts = CancellationTokenSource.CreateLinkedTokenSource(_stop.Token))
                {
                    try
                    {
                        await Session(ws, cts, () => failures = 0).ConfigureAwait(false);
                    }
                    catch (Exception e) { LastError = e.GetType().Name + ": " + e.Message; }
                    finally { cts.Cancel(); }
                    if (ws.CloseStatus == WebSocketCloseStatus.PolicyViolation)
                    {
                        // Bad token, old version, or the account is playing on another phone: retrying cannot help.
                        LastError = ws.CloseStatusDescription;
                        _state = (int)LinkState.Rejected;
                        return;
                    }
                }
                _state = (int)LinkState.Offline;
                _rtt = -1;
                failures++;
                try { await Task.Delay(Math.Min(5000, 250 << Math.Min(failures, 5)), _stop.Token).ConfigureAwait(false); }
                catch (OperationCanceledException) { }
            }
            _state = (int)LinkState.Offline;
        }

        async Task Session(ClientWebSocket ws, CancellationTokenSource cts, Action onOnline)
        {
            string token;
            using (var limit = CancellationTokenSource.CreateLinkedTokenSource(cts.Token))
            {
                limit.CancelAfter(10_000);
                token = await _token(limit.Token).ConfigureAwait(false);
                await ws.ConnectAsync(_uri, limit.Token).ConfigureAwait(false);
            }
            await Write(ws, new Hello { Version = Wire.Version, Token = token }, cts.Token).ConfigureAwait(false);
            Interlocked.Exchange(ref _lastReceived, Clock.ElapsedMilliseconds);

            var sender = SendLoop(ws, cts);
            var buffer = new byte[16 * 1024];
            using (var ms = new MemoryStream())
                while (true)
                {
                    var r = await ws.ReceiveAsync(new ArraySegment<byte>(buffer), cts.Token).ConfigureAwait(false);
                    if (r.MessageType == WebSocketMessageType.Close) break;
                    ms.Write(buffer, 0, r.Count);
                    if (!r.EndOfMessage) continue;
                    var m = Codec.DecodeFromServer(Encoding.UTF8.GetString(ms.GetBuffer(), 0, (int)ms.Length));
                    ms.SetLength(0);
                    Interlocked.Exchange(ref _lastReceived, Clock.ElapsedMilliseconds);
                    if (m == null) continue;
                    if (m is Pong p)
                    {
                        int rtt = (int)(Clock.ElapsedMilliseconds - p.ClientMs);
                        _rtt = _rtt < 0 ? rtt : (_rtt * 3 + rtt) / 4;
                        continue;
                    }
                    if (m is Welcome)
                    {
                        while (_outbox.TryDequeue(out _)) { }
                        _state = (int)LinkState.Online;
                        onOnline();
                    }
                    _inbox.Enqueue(m);
                }
            cts.Cancel();
            await sender.ConfigureAwait(false);
        }

        async Task SendLoop(ClientWebSocket ws, CancellationTokenSource cts)
        {
            try
            {
                long nextPing = 0;
                while (!cts.IsCancellationRequested)
                {
                    long now = Clock.ElapsedMilliseconds;
                    if (now >= nextPing)
                    {
                        nextPing = now + 2000;
                        await Write(ws, new Ping { ClientMs = now }, cts.Token).ConfigureAwait(false);
                    }
                    while (_outbox.TryDequeue(out var m)) await Write(ws, m, cts.Token).ConfigureAwait(false);
                    // A dead mobile link often never reports an error, so silence counts as one.
                    if (now - Interlocked.Read(ref _lastReceived) > 7000) { ws.Abort(); cts.Cancel(); return; }
                    await _outSignal.WaitAsync(500, cts.Token).ConfigureAwait(false);
                }
            }
            catch (Exception) { cts.Cancel(); }
        }

        static Task Write(ClientWebSocket ws, Message m, CancellationToken ct) =>
            ws.SendAsync(new ArraySegment<byte>(Encoding.UTF8.GetBytes(Codec.Encode(m))), WebSocketMessageType.Text, true, ct);

        public void Dispose() => _stop.Cancel();
    }
}
