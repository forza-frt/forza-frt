using System.Net.WebSockets;
using ARBattle.Core.Protocol;
using ARBattle.Server;
using Google.Api.Gax;
using Google.Cloud.Firestore;

var builder = WebApplication.CreateBuilder(args);
var cfg = builder.Configuration;
bool dev = builder.Environment.IsDevelopment();
string projectId = cfg["Firebase:ProjectId"] ?? "";

string Require(string value, string name) => value.Length > 0 ? value : throw new InvalidOperationException($"{name} is not configured. See SETUP_GUIDE.md");

ITokenVerifier verifier = cfg["Auth:Mode"] switch
{
    "Firebase" => new FirebaseTokenVerifier(Require(projectId, "Firebase:ProjectId")),
    "Emulator" when dev => new EmulatorTokenVerifier(Require(projectId, "Firebase:ProjectId")),
    "Dev" when dev => new DevTokenVerifier(),
    var m => throw new InvalidOperationException($"Auth:Mode '{m}' is not allowed in {builder.Environment.EnvironmentName}"),
};
IProfileStore store = cfg["Storage:Mode"] switch
{
    // Honours FIRESTORE_EMULATOR_HOST in development, application default credentials otherwise.
    "Firestore" => new FirestoreProfileStore(new FirestoreDbBuilder
    {
        ProjectId = Require(projectId, "Firebase:ProjectId"),
        EmulatorDetection = dev ? EmulatorDetection.EmulatorOrProduction : EmulatorDetection.ProductionOnly,
    }.Build()),
    "File" when dev => new FileProfileStore(cfg["Storage:FilePath"] ?? "data/profiles.json"),
    var m => throw new InvalidOperationException($"Storage:Mode '{m}' is not allowed in {builder.Environment.EnvironmentName}"),
};

var options = new HubOptions { RestrictedZones = cfg.GetSection("RestrictedZones").Get<List<RestrictedZone>>() ?? [] };
options.SearchTimeoutMs = cfg.GetValue("Matchmaking:SearchTimeoutMs", options.SearchTimeoutMs);
options.InviteTimeoutMs = cfg.GetValue("Matchmaking:InviteTimeoutMs", options.InviteTimeoutMs);
if (dev)
{
    options.Rules.RoundMs = cfg.GetValue("Rules:RoundMs", options.Rules.RoundMs);
    options.Rules.CountdownMs = cfg.GetValue("Rules:CountdownMs", options.Rules.CountdownMs);
    options.Rules.DisconnectGraceMs = cfg.GetValue("Rules:DisconnectGraceMs", options.Rules.DisconnectGraceMs);
}

builder.Services.AddSingleton(options);
builder.Services.AddSingleton(verifier);
builder.Services.AddSingleton(store);
builder.Services.AddSingleton<GameHub>();
builder.Services.AddHostedService(s => s.GetRequiredService<GameHub>());

var app = builder.Build();
app.UseWebSockets(new WebSocketOptions { KeepAliveInterval = TimeSpan.FromSeconds(15) });
app.MapGet("/healthz", (GameHub hub) => { var (players, matches) = hub.Load; return new { status = "ok", players, matches }; });

app.Map("/ws", async (HttpContext http, GameHub hub, ILogger<Program> log, IHostApplicationLifetime life) =>
{
    if (!http.WebSockets.IsWebSocketRequest) { http.Response.StatusCode = 400; return; }
    using var socket = await http.WebSockets.AcceptWebSocketAsync();
    using var cts = CancellationTokenSource.CreateLinkedTokenSource(http.RequestAborted, life.ApplicationStopping);
    var link = new Connection(socket);
    var writer = link.WriteLoop(cts.Token);
    string? uid = null;
    try
    {
        using (var limit = CancellationTokenSource.CreateLinkedTokenSource(cts.Token))
        {
            limit.CancelAfter(10_000);
            var hello = await link.Receive(limit.Token) is { } text ? Codec.DecodeFromClient(text) as Hello : null;
            if (hello == null) link.Reject("expected Hello");
            else if (hello.Version != Wire.Version) link.Reject("please update the app");
            else if ((uid = await verifier.Verify(hello.Token ?? "", limit.Token)) == null) link.Reject("sign in again");
        }
        if (uid != null)
        {
            await hub.Connect(uid, link);
            while (await link.Receive(cts.Token) is { } text)
                if (Codec.DecodeFromClient(text) is { } msg) await hub.Handle(uid, link, msg);
        }
    }
    catch (Exception e) when (e is OperationCanceledException or WebSocketException) { }
    catch (Exception e) { log.LogError(e, "Connection failed"); }
    finally
    {
        if (uid != null) hub.Disconnect(uid, link);
        link.Reject("closing");
        try { await writer.WaitAsync(TimeSpan.FromSeconds(2)); } catch (Exception) { /* socket is already gone */ }
        cts.Cancel();
    }
});
app.Run();

public partial class Program;
