using System.Security.Cryptography;
using System.Text;
using Dapper;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.IdentityModel.Tokens;
using Npgsql;

namespace FitTrack;

// Shared building blocks: settings from environment variables, PostgreSQL
// with SQL migrations, JWT validation and service-to-service tokens.

public static class Env
{
    public static string Required(string name)
    {
        var value = Environment.GetEnvironmentVariable(name);
        if (string.IsNullOrWhiteSpace(value))
            throw new InvalidOperationException($"{name} is required");
        return value;
    }

    public static Uri RequiredUrl(string name)
    {
        if (!Uri.TryCreate(Required(name), UriKind.Absolute, out var url) || url.Scheme is not ("http" or "https"))
            throw new InvalidOperationException($"{name} must be an HTTP or HTTPS URL");
        return url;
    }
}

public static class Database
{
    // DATABASE_URL uses the same form as the other services:
    // postgresql://user:password@host:5432/database
    public static NpgsqlDataSource Create(string databaseUrl)
    {
        var url = new Uri(databaseUrl);
        var credentials = url.UserInfo.Split(':', 2);
        var builder = new NpgsqlConnectionStringBuilder
        {
            Host = url.Host,
            Port = url.IsDefaultPort ? 5432 : url.Port,
            Database = url.AbsolutePath.TrimStart('/'),
            Username = Uri.UnescapeDataString(credentials[0]),
            Password = credentials.Length > 1 ? Uri.UnescapeDataString(credentials[1]) : null,
            MaxPoolSize = 10,
            Timeout = 5,
            // Postgres in Compose has no Kerberos, so skip the GSS negotiation.
            GssEncryptionMode = GssEncryptionMode.Disable,
        };
        return NpgsqlDataSource.Create(builder.ConnectionString);
    }

    // Runs every migrations/*.sql file once, in name order. The advisory lock
    // keeps two instances that start together from migrating at the same time.
    public static async Task MigrateAsync(NpgsqlDataSource db, long lockId)
    {
        for (var attempt = 1; ; attempt++)
        {
            try
            {
                await using var connection = await db.OpenConnectionAsync();
                await using var tx = await connection.BeginTransactionAsync();
                await connection.ExecuteAsync("SELECT pg_advisory_xact_lock(@lockId)", new { lockId }, tx);
                await connection.ExecuteAsync(
                    "CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())",
                    transaction: tx);

                var folder = Path.Combine(AppContext.BaseDirectory, "migrations");
                foreach (var file in Directory.GetFiles(folder, "*.sql").Order())
                {
                    var name = Path.GetFileName(file);
                    var applied = await connection.ExecuteScalarAsync<bool>(
                        "SELECT EXISTS (SELECT 1 FROM schema_migrations WHERE name = @name)", new { name }, tx);
                    if (applied) continue;
                    await connection.ExecuteAsync(await File.ReadAllTextAsync(file), transaction: tx);
                    await connection.ExecuteAsync("INSERT INTO schema_migrations (name) VALUES (@name)", new { name }, tx);
                }
                await tx.CommitAsync();
                return;
            }
            catch (NpgsqlException) when (attempt < 10)
            {
                // The database container may still be starting.
                await Task.Delay(TimeSpan.FromSeconds(2));
            }
        }
    }
}

public record JwtSettings(string Secret, string Issuer, string Audience)
{
    public static JwtSettings FromEnvironment()
    {
        var settings = new JwtSettings(Env.Required("JWT_SECRET"), Env.Required("JWT_ISSUER"), Env.Required("JWT_AUDIENCE"));
        if (Encoding.UTF8.GetByteCount(settings.Secret) < 32)
            throw new InvalidOperationException("JWT_SECRET must be at least 32 bytes");
        return settings;
    }

    public SymmetricSecurityKey Key => new(Encoding.UTF8.GetBytes(Secret));
}

public static class Auth
{
    // HS256 tokens with sub, role, iss, aud and exp, the same rules as the other services.
    public static void AddJwt(this IServiceCollection services, JwtSettings jwt)
    {
        services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme).AddJwtBearer(options =>
        {
            options.MapInboundClaims = false;
            options.TokenValidationParameters = new TokenValidationParameters
            {
                ValidIssuer = jwt.Issuer,
                ValidAudience = jwt.Audience,
                IssuerSigningKey = jwt.Key,
                ValidAlgorithms = [SecurityAlgorithms.HmacSha256],
                RequireExpirationTime = true,
                ClockSkew = TimeSpan.FromSeconds(30),
                NameClaimType = "sub",
                RoleClaimType = "role",
            };
        });
        services.AddAuthorizationBuilder()
            .AddPolicy("Admin", policy => policy.RequireRole("ADMIN"));
    }

    public static string UserId(this HttpContext http) =>
        http.User.FindFirst("sub")?.Value ?? throw new InvalidOperationException("Missing sub claim");
}

public static class ServiceToken
{
    public static bool Matches(HttpContext http, params string[] accepted)
    {
        var token = Encoding.UTF8.GetBytes(http.Request.Headers["X-Service-Token"].ToString());
        return accepted.Any(secret => CryptographicOperations.FixedTimeEquals(token, Encoding.UTF8.GetBytes(secret)));
    }

    // X-User-Id carries the ID of a user that the calling service has already authenticated.
    public static string? UserId(HttpContext http)
    {
        var value = http.Request.Headers["X-User-Id"].ToString();
        return string.IsNullOrWhiteSpace(value) || value.Length > 200 ? null : value;
    }
}

public static class Problems
{
    public static IResult BadRequest(string detail) => Results.Problem(detail, statusCode: 400);
    public static IResult NotFound(string detail) => Results.Problem(detail, statusCode: 404);
    public static IResult Forbidden(string detail) => Results.Problem(detail, statusCode: 403);
    public static IResult Conflict(string detail) => Results.Problem(detail, statusCode: 409);
    public static IResult Unavailable(string detail) => Results.Problem(detail, statusCode: 503);
}
