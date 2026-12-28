// AR Battle practice bot: an opponent for testing with a single phone.
//
// It connects to a Development server with a dev token, opens a private room and prints its code.
// You join that room on the phone and aim at the bot's marker (printed, or shown on screen).
// The bot "sees" you all the time and shoots back with a set accuracy, so both sides take damage.
//
//   dotnet run --project server/ARBattle.Bot -- [--server ws://localhost:5000/ws] [--marker 7]
//                                               [--accuracy 0.35] [--join CODE] [--no-fire] [--no-open]

using System.Diagnostics;
using System.Globalization;
using System.Text;
using ARBattle.Client;
using ARBattle.Core;
using ARBattle.Core.Protocol;
using ARBattle.Core.Vision;

var opt = BotOptions.Parse(args);
if (opt == null) return 2;
Console.OutputEncoding = Encoding.UTF8;

var markerFile = MarkerPage.Write(opt.Marker);
Say($"Маркер бота №{opt.Marker}: {markerFile}");
if (opt.OpenMarker) MarkerPage.Open(markerFile);

using var link = new WebSocketTransport(new Uri(opt.Server), _ => Task.FromResult("dev:practice-bot-" + opt.Marker));
link.Start();
using var stop = new CancellationTokenSource();
Console.CancelKeyPress += (_, e) => { e.Cancel = true; stop.Cancel(); };

var rng = new Random();
var bot = new BotBrain(opt, link, rng);
var lastState = LinkState.Offline;
Say($"Подключаюсь к {opt.Server} ... (Ctrl+C — выход)");

while (!stop.IsCancellationRequested)
{
    if (link.State != lastState)
    {
        lastState = link.State;
        switch (lastState)
        {
            case LinkState.Online: Say("Подключён к серверу."); bot.OnOnline(); break;
            case LinkState.Offline: Say("Нет связи с сервером, переподключаюсь... Сервер запущен в режиме Development?"); break;
            case LinkState.Rejected: Say("Сервер отклонил вход: " + link.LastError + ". Боту нужен сервер в режиме Development."); return 1;
        }
    }
    while (link.TryReceive(out var m)) bot.Handle(m);
    if (link.State == LinkState.Online) bot.Tick(Environment.TickCount64);
    try { await Task.Delay(50, stop.Token); } catch (TaskCanceledException) { }
}

if (link.State == LinkState.Online) { bot.Leave(); await Task.Delay(200); }
Say("Бот остановлен.");
return 0;

static void Say(string s) => Console.WriteLine($"[{DateTime.Now:HH:mm:ss}] {s}");

sealed class BotBrain(BotOptions opt, WebSocketTransport link, Random rng)
{
    const int ObserveEveryMs = 100;

    string? _room;
    bool _readySent, _calibrationSent, _profileSent;
    MatchState? _match;
    int _seq;
    long _nextObserve, _nextShot;
    float _rangeM;

    public void OnOnline()
    {
        _readySent = _calibrationSent = false;
        // The profile is sent once Welcome says we are not in a match.
    }

    public void Handle(Message m)
    {
        switch (m)
        {
            case Welcome w:
                if (w.InMatch) { Say("Продолжаю начатый матч."); break; }
                if (!_profileSent || w.Profile.MarkerId != opt.Marker)
                {
                    link.Send(new UpdateProfile { Nickname = opt.Nickname, Avatar = 3, MarkerId = opt.Marker });
                    _profileSent = true;
                }
                if (_room == null) EnterRoom();
                break;

            case ProfileChanged: break;

            case RoomState r:
                if (r.Code != _room)
                {
                    _room = r.Code;
                    if (opt.Join == null)
                    {
                        Say("");
                        Say($"    КОД КОМНАТЫ:  {r.Code}");
                        Say("    На телефоне: введите код в поле «Код комнаты» → «Войти» → «Готов».");
                        Say("");
                    }
                    else Say($"Вошёл в комнату {r.Code}.");
                }
                var foe = r.Players.Count == 2 ? r.Players[1 - r.You] : null;
                if (foe == null) { _readySent = false; Say("Жду соперника в комнате..."); break; }
                Say($"В комнате: {foe.Card.Nickname} (уровень {foe.Card.Level}, рейтинг {foe.Card.Rating}){(foe.Ready ? " — готов" : "")}.");
                if (!_readySent) { link.Send(new SetRoomReady { Ready = true }); _readySent = true; }
                break;

            case RoomClosed rc:
                Say($"Комната закрыта ({rc.Reason}). Открываю новую.");
                _room = null; _readySent = false;
                EnterRoom();
                break;

            case MatchState s:
                OnMatchState(s);
                break;

            case ShotFired f:
                OnShot(f.Shot);
                break;

            case MatchEnded e:
                _match = null; _calibrationSent = false; _readySent = false;
                var me = e.Fighters[e.You];
                var you = e.Fighters[1 - e.You];
                string result = e.Winner < 0 ? "ничья" : e.Winner == e.You ? "победил бот" : "вы победили";
                Say($"Матч окончен: {result} ({Reason(e.Reason)}). Вы: {you.Health} HP, попаданий {you.Hits}/{you.Shots}. Бот: {me.Health} HP, попаданий {me.Hits}/{me.Shots}.");
                Say("Нажмите «Готов» на телефоне, чтобы сыграть ещё раз в той же комнате.");
                break;

            case ErrorMessage err:
                Say($"Ошибка сервера [{err.Code}]: {err.Text}");
                if (err.Code is "no_room" or "room_full") { Say("Проверьте код и запустите бота снова."); Environment.Exit(1); }
                break;
        }
    }

    void EnterRoom()
    {
        if (opt.Join != null) link.Send(new JoinRoom { Code = opt.Join });
        else link.Send(new CreateRoom());
    }

    void OnMatchState(MatchState s)
    {
        var prev = _match;
        _match = s;
        if (prev == null || prev.Phase != s.Phase)
        {
            var foe = s.Fighters[1 - s.You];
            switch (s.Phase)
            {
                case MatchPhase.Calibrating:
                    Say($"Матч начался. Соперник: {foe.Card.Nickname}. Наведите телефон на маркер бота №{opt.Marker} и нажмите «Готов».");
                    break;
                case MatchPhase.Countdown: Say("Отсчёт..."); break;
                case MatchPhase.Live:
                    Say(opt.Fire ? $"Бой! Бот стреляет с точностью {opt.Accuracy:P0}." : "Бой! Бот не стреляет (--no-fire).");
                    _nextShot = Environment.TickCount64 + 1500;
                    break;
                case MatchPhase.Paused: Say("Пауза (соперник отключился или нажал паузу безопасности)."); break;
            }
        }
        if (s.Phase == MatchPhase.Calibrating && !_calibrationSent)
        {
            link.Send(new Calibration { Ready = true });
            _calibrationSent = true;
        }
    }

    void OnShot(ShotResult shot)
    {
        if (_match == null) return;
        bool mine = shot.Shooter == _match.You;
        string who = mine ? "Бот" : "Вы";
        string what = shot.Outcome switch
        {
            ShotOutcome.Hit => $"попадание, −{shot.Damage} HP",
            ShotOutcome.Miss => "мимо",
            ShotOutcome.Reloading => "перезарядка",
            ShotOutcome.NoAmmo => "нет патронов",
            ShotOutcome.Cooldown => "слишком часто",
            _ => null!,
        };
        if (what != null) Say($"{who}: {what}");
    }

    public void Tick(long now)
    {
        if (_match is not { Phase: MatchPhase.Live } s || !opt.Fire) return;
        var foe = s.Fighters[1 - s.You];
        var me = s.Fighters[s.You];

        // The bot pretends its camera sees the phone's marker a few metres away, the way a phone would report it.
        if (now >= _nextObserve)
        {
            _nextObserve = now + ObserveEveryMs;
            _rangeM = 3f + (float)rng.NextDouble();
            link.Send(new Observe { Target = Evidence(foe.MarkerId, 0, 0) });
        }

        if (now < _nextShot) return;
        if (me.Ammo <= 0) { if (me.ReloadLeftMs == 0) link.Send(new Reload()); _nextShot = now + 400; return; }

        bool hit = rng.NextDouble() < opt.Accuracy;
        // A miss aims well beside the body, so the server itself judges it a miss.
        float aimX = hit ? (float)(rng.NextDouble() - 0.5) * 0.3f : (rng.Next(2) == 0 ? -1 : 1) * (0.6f + (float)rng.NextDouble());
        link.Send(new Fire { Seq = ++_seq, Target = Evidence(foe.MarkerId, aimX, 0.1f) });
        _nextShot = now + 1200 + rng.Next(1200);
    }

    TargetEvidence Evidence(int marker, float aimX, float aimY) =>
        new() { MarkerId = marker, AimX = aimX, AimY = aimY, RangeM = _rangeM, AgeMs = 40 };

    public void Leave()
    {
        if (_match != null) link.Send(new LeaveMatch());
        else if (_room != null) link.Send(new LeaveRoom());
    }

    static string Reason(EndReason r) => r switch
    {
        EndReason.Knockout => "нокаут",
        EndReason.TimeUp => "время вышло",
        EndReason.Forfeit => "сдача",
        EndReason.Disconnect => "отключение",
        EndReason.Cancelled => "отменён",
        EndReason.PauseTimeout => "слишком долгая пауза",
        _ => r.ToString(),
    };

    static void Say(string s) => Console.WriteLine($"[{DateTime.Now:HH:mm:ss}] {s}");
}

sealed class BotOptions
{
    public string Server = "ws://localhost:5000/ws";
    public int Marker = 7;
    public double Accuracy = 0.35;
    public string? Join;
    public bool Fire = true, OpenMarker = true;
    public string Nickname = "Practice-Bot";

    public static BotOptions? Parse(string[] args)
    {
        var o = new BotOptions();
        for (int i = 0; i < args.Length; i++)
        {
            string Value() => i + 1 < args.Length ? args[++i] : throw new ArgumentException($"{args[i]} needs a value");
            try
            {
                switch (args[i])
                {
                    case "--server": o.Server = Value(); break;
                    case "--marker": o.Marker = int.Parse(Value(), CultureInfo.InvariantCulture); break;
                    case "--accuracy": o.Accuracy = double.Parse(Value(), CultureInfo.InvariantCulture); break;
                    case "--join": o.Join = Value(); break;
                    case "--no-fire": o.Fire = false; break;
                    case "--no-open": o.OpenMarker = false; break;
                    case "-h": case "--help": Usage(); return null;
                    default: throw new ArgumentException("unknown option " + args[i]);
                }
            }
            catch (Exception e) when (e is ArgumentException or FormatException) { Console.Error.WriteLine(e.Message); Usage(); return null; }
        }
        if (o.Marker < 0 || o.Marker >= MarkerDictionary.Count) { Console.Error.WriteLine($"--marker must be 0..{MarkerDictionary.Count - 1}"); return null; }
        o.Accuracy = Math.Clamp(o.Accuracy, 0, 1);
        return o;
    }

    static void Usage() => Console.Error.WriteLine(
        "usage: ARBattle.Bot [--server ws://host:5000/ws] [--marker 0-15] [--accuracy 0..1] [--join CODE] [--no-fire] [--no-open]");
}

/// <summary>The bot's marker as a page to print or hold up on a screen. Same layout as the Unity export.</summary>
static class MarkerPage
{
    public static string Write(int id)
    {
        int cells = MarkerDictionary.Cells + 2;
        ushort code = MarkerDictionary.Codes[id];
        var svg = new StringBuilder();
        svg.Append($"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {cells} {cells}' shape-rendering='crispEdges'>");
        svg.Append($"<rect width='{cells}' height='{cells}' fill='#fff'/>");
        for (int row = 0; row < MarkerDictionary.Cells; row++)
            for (int col = 0; col < MarkerDictionary.Cells; col++)
            {
                bool border = row == 0 || col == 0 || row == MarkerDictionary.Cells - 1 || col == MarkerDictionary.Cells - 1;
                bool white = !border && MarkerDictionary.Get(code, row - 1, col - 1);
                if (!white) svg.Append($"<rect x='{col + 1}' y='{row + 1}' width='1' height='1' fill='#000'/>");
            }
        svg.Append("</svg>");

        // On paper the black square is 18 cm; the white margin around it is part of the marker.
        string html = $$"""
            <!DOCTYPE html>
            <html lang="ru"><head><meta charset="utf-8"><title>AR Battle — маркер бота №{{id}}</title>
            <style>
              html,body{margin:0;height:100%;background:#fff;font:16px system-ui,sans-serif}
              .wrap{display:flex;flex-direction:column;align-items:center;justify-content:center;height:100%;gap:12px}
              svg{width:min(90vh,90vw);height:min(90vh,90vw)}
              p{margin:0;color:#555}
              @media print{ svg{width:24cm;height:24cm} p{display:none} }
            </style></head>
            <body><div class="wrap">{{svg}}<p>Маркер бота №{{id}}. На бумаге чёрный квадрат — 18 см. На экране — откройте во весь экран (F11).</p></div></body></html>
            """;
        string path = Path.Combine(Path.GetTempPath(), $"arbattle-bot-marker-{id:00}.html");
        File.WriteAllText(path, html, Encoding.UTF8);
        return path;
    }

    public static void Open(string path)
    {
        try { Process.Start(new ProcessStartInfo(path) { UseShellExecute = true }); }
        catch (Exception e) { Console.WriteLine("Не удалось открыть маркер: " + e.Message); }
    }
}
