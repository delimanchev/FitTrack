using System.Security.Claims;
using Microsoft.AspNetCore.Identity;
using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Tokens;

namespace FitTrack.UserService;

public class TokenIssuer(JwtSettings jwt, int lifetimeMinutes)
{
    // Short-lived access token. A token issued before the account was deleted
    // stops working at User endpoints right away and expires everywhere else.
    public TokenResponse Issue(UserRow user)
    {
        var handler = new JsonWebTokenHandler();
        var now = DateTime.UtcNow;
        // Payload: sub, name, iat and exp, plus role, email, iss and aud.
        var token = handler.CreateToken(new SecurityTokenDescriptor
        {
            Issuer = jwt.Issuer,
            Audience = jwt.Audience,
            IssuedAt = now,
            Expires = now.AddMinutes(lifetimeMinutes),
            Subject = new ClaimsIdentity([
                new Claim("sub", user.Id.ToString()),
                new Claim("name", user.DisplayName),
                new Claim("role", user.Role),
                new Claim("email", user.Email),
            ]),
            SigningCredentials = new SigningCredentials(jwt.Key, SecurityAlgorithms.HmacSha256),
        });
        return new TokenResponse(token, "Bearer", lifetimeMinutes * 60, user.ToProfile());
    }
}

// Optional local administrator for catalog changes, created from ADMIN_EMAIL and ADMIN_PASSWORD.
public static class AdminSeed
{
    public static async Task RunAsync(IServiceProvider services)
    {
        var email = Environment.GetEnvironmentVariable("ADMIN_EMAIL");
        var password = Environment.GetEnvironmentVariable("ADMIN_PASSWORD");
        if (string.IsNullOrWhiteSpace(email) || string.IsNullOrWhiteSpace(password)) return;

        using var scope = services.CreateScope();
        var store = scope.ServiceProvider.GetRequiredService<UserStore>();
        if (await store.FindByEmailAsync(email) is not null) return;

        var hasher = scope.ServiceProvider.GetRequiredService<IPasswordHasher<UserRow>>();
        await store.CreateAsync(email, hasher.HashPassword(new UserRow(), password), "Administrator", "ADMIN");
    }
}
