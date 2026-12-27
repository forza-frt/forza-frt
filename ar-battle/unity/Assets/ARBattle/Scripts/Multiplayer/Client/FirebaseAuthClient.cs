using System;
using System.Net.Http;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace ARBattle.Client
{
    public sealed class AuthException : Exception
    {
        public readonly string Code;
        public AuthException(string code) : base(Describe(code)) { Code = code; }

        static string Describe(string code)
        {
            if (code.StartsWith("WEAK_PASSWORD")) return "Password must have at least 6 characters";
            switch (code)
            {
                case "EMAIL_EXISTS": return "This email already has an account";
                case "INVALID_EMAIL": return "Check the email address";
                case "MISSING_PASSWORD": return "Enter a password";
                case "EMAIL_NOT_FOUND":
                case "INVALID_PASSWORD":
                case "INVALID_LOGIN_CREDENTIALS": return "Wrong email or password";
                case "USER_DISABLED": return "This account is disabled";
                case "TOO_MANY_ATTEMPTS_TRY_LATER": return "Too many attempts. Try again later";
                case "NETWORK": return "No connection to the sign-in service";
                default: return "Sign-in failed (" + code + ")";
            }
        }
    }

    public interface ISessionStore { string Load(); void Save(string refreshToken); void Clear(); }

    /// <summary>Firebase Authentication over its public REST API. The web API key identifies the project; it is not a secret.</summary>
    public sealed class FirebaseAuthClient
    {
        readonly HttpClient _http = new HttpClient { Timeout = TimeSpan.FromSeconds(10) };
        readonly SemaphoreSlim _gate = new SemaphoreSlim(1);
        readonly string _key, _identity, _secure;
        readonly ISessionStore _store;
        string _idToken, _refresh;
        DateTime _expires;

        /// <param name="emulatorHost">host:port of the Auth emulator, or null for production</param>
        public FirebaseAuthClient(string apiKey, ISessionStore store, string emulatorHost = null)
        {
            _key = Uri.EscapeDataString(apiKey);
            _store = store;
            string p = string.IsNullOrEmpty(emulatorHost) ? "https://" : "http://" + emulatorHost + "/";
            _identity = p + "identitytoolkit.googleapis.com/v1/accounts:";
            _secure = p + "securetoken.googleapis.com/v1/token?key=" + _key;
            _refresh = store.Load();
        }

        public bool HasSession => !string.IsNullOrEmpty(_refresh);

        public Task Register(string email, string password) => SignIn("signUp", email, password);
        public Task Login(string email, string password) => SignIn("signInWithPassword", email, password);
        public Task LoginAsGuest() => SignIn("signUp", null, null);

        async Task SignIn(string method, string email, string password)
        {
            var body = new JObject { ["returnSecureToken"] = true };
            if (email != null) { body["email"] = email.Trim(); body["password"] = password; }
            var o = await Post(_identity + method + "?key=" + _key,
                new StringContent(body.ToString(Formatting.None), Encoding.UTF8, "application/json"), default).ConfigureAwait(false);
            Accept((string)o["idToken"], (string)o["refreshToken"], (string)o["expiresIn"]);
        }

        public async Task<string> GetToken(CancellationToken ct)
        {
            await _gate.WaitAsync(ct).ConfigureAwait(false);
            try
            {
                if (_idToken != null && DateTime.UtcNow < _expires) return _idToken;
                if (!HasSession) throw new AuthException("NO_SESSION");
                var form = new StringContent("grant_type=refresh_token&refresh_token=" + Uri.EscapeDataString(_refresh),
                    Encoding.UTF8, "application/x-www-form-urlencoded");
                var o = await Post(_secure, form, ct).ConfigureAwait(false);
                Accept((string)o["id_token"], (string)o["refresh_token"], (string)o["expires_in"]);
                return _idToken;
            }
            finally { _gate.Release(); }
        }

        public void SignOut() { _idToken = _refresh = null; _store.Clear(); }

        void Accept(string id, string refresh, string expiresIn)
        {
            _idToken = id; _refresh = refresh;
            _expires = DateTime.UtcNow.AddSeconds(int.Parse(expiresIn) - 120);
            _store.Save(refresh);
        }

        async Task<JObject> Post(string url, HttpContent content, CancellationToken ct)
        {
            string text; bool ok;
            try
            {
                using (var r = await _http.PostAsync(url, content, ct).ConfigureAwait(false))
                {
                    ok = r.IsSuccessStatusCode;
                    text = await r.Content.ReadAsStringAsync().ConfigureAwait(false);
                }
            }
            catch (Exception e) when (e is HttpRequestException || e is TaskCanceledException) { throw new AuthException("NETWORK"); }
            JObject o;
            try { o = JObject.Parse(text); } catch (JsonException) { throw new AuthException("BAD_RESPONSE"); }
            if (!ok) throw new AuthException((string)o.SelectToken("error.message") ?? "UNKNOWN");
            return o;
        }
    }
}
