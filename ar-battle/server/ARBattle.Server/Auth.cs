using System.Text.RegularExpressions;
using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Protocols;
using Microsoft.IdentityModel.Protocols.OpenIdConnect;
using Microsoft.IdentityModel.Tokens;

namespace ARBattle.Server;

public interface ITokenVerifier
{
    /// <returns>The verified user id, or null</returns>
    Task<string?> Verify(string token, CancellationToken ct);
}

public sealed class FirebaseTokenVerifier(string projectId) : ITokenVerifier
{
    readonly string _issuer = $"https://securetoken.google.com/{projectId}";
    readonly JsonWebTokenHandler _handler = new();
    readonly ConfigurationManager<OpenIdConnectConfiguration> _config = new(
        $"https://securetoken.google.com/{projectId}/.well-known/openid-configuration", new OpenIdConnectConfigurationRetriever());

    public async Task<string?> Verify(string token, CancellationToken ct)
    {
        var config = await _config.GetConfigurationAsync(ct);
        var r = await _handler.ValidateTokenAsync(token, new TokenValidationParameters
        {
            ValidIssuer = _issuer,
            ValidAudience = projectId,
            IssuerSigningKeys = config.SigningKeys,
            ValidAlgorithms = [SecurityAlgorithms.RsaSha256],
            ClockSkew = TimeSpan.FromMinutes(1),
        });
        if (!r.IsValid)
        {
            if (r.Exception is SecurityTokenSignatureKeyNotFoundException) _config.RequestRefresh();
            return null;
        }
        return ((JsonWebToken)r.SecurityToken).Subject is { Length: > 0 and <= 128 } sub ? sub : null;
    }
}

/// <summary>Reads the unsigned tokens of the Firebase Auth emulator. Program.cs refuses it in production.</summary>
public sealed class EmulatorTokenVerifier(string projectId) : ITokenVerifier
{
    public Task<string?> Verify(string token, CancellationToken ct)
    {
        try
        {
            var jwt = new JsonWebToken(token);
            bool ok = jwt.Audiences.Contains(projectId) && jwt.ValidTo > DateTime.UtcNow;
            return Task.FromResult(ok ? jwt.Subject : null);
        }
        catch (ArgumentException) { return Task.FromResult<string?>(null); }
    }
}

/// <summary>"dev:&lt;device id&gt;" for playing on a home network before Firebase exists. Development only.</summary>
public sealed partial class DevTokenVerifier : ITokenVerifier
{
    [GeneratedRegex("^dev:([A-Za-z0-9-]{4,64})$")] private static partial Regex Format();
    public Task<string?> Verify(string token, CancellationToken ct)
    {
        var m = Format().Match(token);
        return Task.FromResult(m.Success ? "dev-" + m.Groups[1].Value : null);
    }
}
