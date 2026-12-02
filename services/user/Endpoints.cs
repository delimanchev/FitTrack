using System.Net.Mail;
using System.Text.Json;
using Microsoft.AspNetCore.Identity;

namespace FitTrack.UserService;

public static class Endpoints
{
    public static void MapAuthEndpoints(this WebApplication app)
    {
        var auth = app.MapGroup("/api/auth").WithTags("Auth");

        // Public registration always creates a USER. Admins come from ADMIN_EMAIL / ADMIN_PASSWORD.
        auth.MapPost("/register", async (RegisterRequest input, UserStore store, IPasswordHasher<UserRow> hasher, TokenIssuer tokens) =>
        {
            if (!IsValidEmail(input.Email)) return Problems.BadRequest("A valid email is required");
            if (input.Password is null || input.Password.Length < 8 || input.Password.Length > 128)
                return Problems.BadRequest("Password must be 8 to 128 characters long");
            var name = input.DisplayName?.Trim();
            if (string.IsNullOrEmpty(name) || name.Length > 100)
                return Problems.BadRequest("Display name must be 1 to 100 characters long");

            var user = await store.CreateAsync(input.Email!, hasher.HashPassword(new UserRow(), input.Password), name, "USER");
            return user is null
                ? Problems.Conflict("This email is already registered")
                : Results.Created("/api/users/me", tokens.Issue(user));
        })
        .Produces<TokenResponse>(201).ProducesProblem(400).ProducesProblem(409);

        auth.MapPost("/login", async (LoginRequest input, UserStore store, IPasswordHasher<UserRow> hasher, TokenIssuer tokens) =>
        {
            if (string.IsNullOrWhiteSpace(input.Email) || string.IsNullOrEmpty(input.Password))
                return Problems.BadRequest("Email and password are required");

            var user = await store.FindByEmailAsync(input.Email);
            if (user is null || hasher.VerifyHashedPassword(user, user.PasswordHash, input.Password) == PasswordVerificationResult.Failed)
                return Results.Problem("Wrong email or password", statusCode: 401);
            return Results.Ok(tokens.Issue(user));
        })
        .Produces<TokenResponse>().ProducesProblem(400).ProducesProblem(401);
    }

    public static void MapUserEndpoints(this WebApplication app)
    {
        var me = app.MapGroup("/api/users/me").WithTags("Profile").RequireAuthorization()
            .ProducesProblem(401);

        me.MapGet("", async (HttpContext http, UserStore store) =>
            await CurrentUser(http, store) is { } user ? Results.Ok(user.ToProfile()) : AccountGone())
            .Produces<UserProfile>();

        me.MapPut("", async (ProfileUpdate input, HttpContext http, UserStore store) =>
        {
            if (await CurrentUser(http, store) is not { } user) return AccountGone();
            if (ValidateProfile(input, requireName: true) is { } error) return error;
            var updated = await store.UpdateProfileAsync(user.Id, input.DisplayName!.Trim(), input.HeightCm, input.BirthDate);
            return updated is null ? AccountGone() : Results.Ok(updated.ToProfile());
        })
        .Produces<UserProfile>().ProducesProblem(400);

        me.MapPatch("", async (ProfileUpdate input, HttpContext http, UserStore store) =>
        {
            if (await CurrentUser(http, store) is not { } user) return AccountGone();
            if (ValidateProfile(input, requireName: false) is { } error) return error;
            var updated = await store.UpdateProfileAsync(user.Id,
                input.DisplayName?.Trim() ?? user.DisplayName,
                input.HeightCm ?? user.HeightCm,
                input.BirthDate ?? user.BirthDate);
            return updated is null ? AccountGone() : Results.Ok(updated.ToProfile());
        })
        .Produces<UserProfile>().ProducesProblem(400);

        me.MapDelete("", async (HttpContext http, UserStore store) =>
            await store.DeleteAsync(UserGuid(http)) ? Results.NoContent() : AccountGone())
            .Produces(204);

        me.MapGet("/preferences", async (HttpContext http, UserStore store) =>
            await CurrentUser(http, store) is { } user ? Results.Ok(await store.GetPreferencesAsync(user.Id)) : AccountGone())
            .Produces<Preferences>();

        me.MapPut("/preferences", async (Preferences input, HttpContext http, UserStore store) =>
        {
            if (await CurrentUser(http, store) is not { } user) return AccountGone();
            if (input.Units is not ("metric" or "imperial")) return Problems.BadRequest("units must be metric or imperial");
            if (input.Language is not ("sl" or "en")) return Problems.BadRequest("language must be sl or en");
            return Results.Ok(await store.SavePreferencesAsync(user.Id, input));
        })
        .Produces<Preferences>().ProducesProblem(400);

        // Resets the preferences to their defaults.
        me.MapDelete("/preferences", async (HttpContext http, UserStore store) =>
        {
            if (await CurrentUser(http, store) is not { } user) return AccountGone();
            await store.ResetPreferencesAsync(user.Id);
            return Results.NoContent();
        })
        .Produces(204);

        // Calls Nutrition for the number of meals on one day. The client sends its local
        // date (meals are stored by local calendar date); without it the UTC date is used.
        me.MapGet("/overview", async (HttpContext http, UserStore store, IHttpClientFactory clients, ServiceTokens serviceTokens, DateOnly? date) =>
        {
            if (await CurrentUser(http, store) is not { } user) return AccountGone();
            var today = date ?? DateOnly.FromDateTime(DateTime.UtcNow);

            using var request = new HttpRequestMessage(HttpMethod.Get, $"/meals/summary?date={today:yyyy-MM-dd}");
            request.Headers.Add("X-Service-Token", serviceTokens.UserToNutrition);
            request.Headers.Add("X-User-Id", user.Id.ToString());
            try
            {
                using var response = await clients.CreateClient("nutrition").SendAsync(request);
                if (!response.IsSuccessStatusCode) return Problems.Unavailable("Nutrition Service is unavailable");
                using var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
                var meals = body.RootElement.GetProperty("meal_count").GetInt32();
                return Results.Ok(new Overview(user.Id, user.DisplayName, today, meals));
            }
            catch (Exception e) when (e is HttpRequestException or TaskCanceledException or JsonException or KeyNotFoundException or InvalidOperationException)
            {
                return Problems.Unavailable("Nutrition Service is unavailable");
            }
        })
        .Produces<Overview>().ProducesProblem(503);
    }

    // Internal route for Nutrition and Progress inside the Compose network.
    public static void MapInternalEndpoints(this WebApplication app)
    {
        app.MapGet("/users/{userId}", async (string userId, HttpContext http, UserStore store, ServiceTokens tokens) =>
        {
            if (!ServiceToken.Matches(http, tokens.NutritionToUser, tokens.ProgressToUser))
                return Problems.Forbidden("Invalid service token");
            if (!Guid.TryParse(userId, out var id) || await store.FindByIdAsync(id) is null)
                return Problems.NotFound("User not found");
            return Results.Ok(new InternalUser(id));
        })
        .WithTags("Internal").Produces<InternalUser>().ProducesProblem(403).ProducesProblem(404);
    }

    private static Guid UserGuid(HttpContext http) => Guid.TryParse(http.UserId(), out var id) ? id : Guid.Empty;

    private static Task<UserRow?> CurrentUser(HttpContext http, UserStore store) => store.FindByIdAsync(UserGuid(http));

    // The token is valid, but its account was deleted.
    private static IResult AccountGone() => Results.Problem("This account no longer exists", statusCode: 401);

    private static bool IsValidEmail(string? email) =>
        !string.IsNullOrWhiteSpace(email) && email.Length <= 254 && MailAddress.TryCreate(email.Trim(), out var parsed) && parsed.Address == email.Trim();

    private static IResult? ValidateProfile(ProfileUpdate input, bool requireName)
    {
        var name = input.DisplayName?.Trim();
        if ((requireName || input.DisplayName is not null) && (string.IsNullOrEmpty(name) || name.Length > 100))
            return Problems.BadRequest("Display name must be 1 to 100 characters long");
        if (input.HeightCm is < 50 or > 260) return Problems.BadRequest("heightCm must be between 50 and 260");
        if (input.BirthDate is { } born && (born > DateOnly.FromDateTime(DateTime.UtcNow) || born.Year < 1900))
            return Problems.BadRequest("birthDate is not valid");
        return null;
    }
}
