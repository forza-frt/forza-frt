using ARBattle.Client;
using ARBattle.Core.Protocol;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Hosting.Server;
using Microsoft.AspNetCore.Hosting.Server.Features;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;

namespace ARBattle.Tests;

/// <summary>The real server on a real port, in Development mode with dev tokens and a throwaway profile file.</summary>
public sealed class ServerFixture : WebApplicationFactory<Program>
{
    readonly string _dir = Path.Combine(Path.GetTempPath(), "arbattle-tests-" + Guid.NewGuid().ToString("N"));
    public Uri WsUri { get; }

    public ServerFixture()
    {
        UseKestrel(0);
        StartServer();
        var address = Services.GetRequiredService<IServer>().Features.Get<IServerAddressesFeature>()!.Addresses.First();
        WsUri = new Uri(address.Replace("http://", "ws://").Replace("[::]", "127.0.0.1").Replace("localhost", "127.0.0.1") + "/ws");
    }

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseEnvironment("Development");
        builder.UseSetting("Auth:Mode", "Dev");
        builder.UseSetting("Storage:Mode", "File");
        builder.UseSetting("Storage:FilePath", Path.Combine(_dir, "profiles.json"));
        builder.UseSetting("Rules:RoundMs", "7000");
        builder.UseSetting("Rules:CountdownMs", "500");
    }

    public Bot Bot(string? token = null) => new(WsUri, token ?? "dev:" + Guid.NewGuid().ToString("N"));

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        try { Directory.Delete(_dir, true); } catch (IOException) { }
    }
}

/// <summary>A player driven by the same WebSocketTransport the phone uses.</summary>
public sealed class Bot : IDisposable
{
    readonly WebSocketTransport _link;
    readonly List<Message> _seen = [];
    readonly List<Message> _inbox = [];

    public Bot(Uri uri, string token)
    {
        _link = new WebSocketTransport(uri, _ => Task.FromResult(token));
        _link.Start();
    }

    public LinkState State => _link.State;
    public string? LastError => _link.LastError;
    public MatchState? LastMatch { get; private set; }

    public void Send(Message m)
    {
        Assert.Equal(LinkState.Online, _link.State);
        _link.Send(m);
    }

    /// <summary>Moves everything that has arrived into the inbox. Keeps <see cref="LastMatch"/> current.</summary>
    public void Poll()
    {
        while (_link.TryReceive(out var m))
        {
            _seen.Add(m);
            if (m is MatchState s) LastMatch = s;
            _inbox.Add(m);
        }
    }

    /// <summary>
    /// Waits for the next message of type T that passes the filter. Earlier messages of type T are dropped;
    /// messages of other types stay for later calls, so waiting for one thing never loses another.
    /// </summary>
    public async Task<T> Next<T>(Func<T, bool>? when = null, int timeoutMs = 10_000) where T : Message
    {
        var until = DateTime.UtcNow.AddMilliseconds(timeoutMs);
        while (true)
        {
            Poll();
            for (int i = 0; i < _inbox.Count; i++)
            {
                if (_inbox[i] is ErrorMessage err && typeof(T) != typeof(ErrorMessage))
                    throw new Xunit.Sdk.XunitException($"server error {err.Code}: {err.Text}");
                if (_inbox[i] is not T t) continue;
                _inbox.RemoveAt(i--);
                if (when == null || when(t)) return t;
            }
            if (DateTime.UtcNow >= until) break;
            await Task.Delay(10);
        }
        throw new TimeoutException($"no {typeof(T).Name} within {timeoutMs} ms; got: " + string.Join(", ", _seen.TakeLast(10).Select(x => x.GetType().Name)));
    }

    public async Task WaitFor(Func<bool> cond, int timeoutMs = 10_000)
    {
        var until = DateTime.UtcNow.AddMilliseconds(timeoutMs);
        for (Poll(); !cond(); Poll())
        {
            if (DateTime.UtcNow > until) throw new TimeoutException();
            await Task.Delay(20);
        }
    }

    public void Dispose() => _link.Dispose();
}
