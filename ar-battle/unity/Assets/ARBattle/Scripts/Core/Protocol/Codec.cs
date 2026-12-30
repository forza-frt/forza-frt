using System;
using System.Collections.Generic;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace ARBattle.Core.Protocol
{
    /// <summary>JSON envelope {"t":"Fire","d":{...}}. Only whitelisted types can be created from the wire.</summary>
    public static class Codec
    {
        static readonly Dictionary<string, Type> Client = Map(
            typeof(Hello), typeof(Ping), typeof(FindMatch), typeof(CancelFind), typeof(RespondInvite),
            typeof(CreateRoom), typeof(JoinRoom), typeof(SetRoomReady), typeof(LeaveRoom), typeof(Calibration),
            typeof(Observe), typeof(Fire), typeof(Reload), typeof(SetLoadout), typeof(UseShield), typeof(UseOverdrive), typeof(SafetyPause), typeof(LeaveMatch),
            typeof(UpdateProfile), typeof(GetHistory));

        static readonly Dictionary<string, Type> Server = Map(
            typeof(Welcome), typeof(ProfileChanged), typeof(Pong), typeof(ErrorMessage), typeof(SearchStarted),
            typeof(SearchEnded), typeof(Invite), typeof(InviteClosed), typeof(RoomState), typeof(RoomClosed),
            typeof(MatchState), typeof(ShotFired), typeof(MatchEnded), typeof(History));

        static readonly JsonSerializerSettings Settings = new JsonSerializerSettings
        {
            TypeNameHandling = TypeNameHandling.None,
            MaxDepth = 16,
            NullValueHandling = NullValueHandling.Ignore,
        };

        static Dictionary<string, Type> Map(params Type[] types)
        {
            var d = new Dictionary<string, Type>();
            foreach (var t in types) d.Add(t.Name, t);
            return d;
        }

        public static string Encode(Message m) =>
            "{\"t\":\"" + m.GetType().Name + "\",\"d\":" + JsonConvert.SerializeObject(m, Settings) + "}";

        public static Message DecodeFromClient(string json) => Decode(json, Client);
        public static Message DecodeFromServer(string json) => Decode(json, Server);

        /// <returns>null for anything malformed or unknown</returns>
        static Message Decode(string json, Dictionary<string, Type> types)
        {
            try
            {
                var o = JsonConvert.DeserializeObject<JObject>(json, Settings);
                var name = (string)o?["t"];
                if (name == null || !types.TryGetValue(name, out var type)) return null;
                return (Message)((o["d"] as JObject) ?? new JObject()).ToObject(type, JsonSerializer.Create(Settings));
            }
            catch (Exception e) when (e is JsonException || e is ArgumentException || e is FormatException
                                      || e is InvalidCastException || e is OverflowException)
            {
                return null;
            }
        }
    }
}
