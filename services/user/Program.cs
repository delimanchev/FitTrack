using Dapper;
using FitTrack;
using FitTrack.UserService;
using Microsoft.AspNetCore.Identity;

DefaultTypeMap.MatchNamesWithUnderscores = true;

var builder = WebApplication.CreateBuilder(args);

var jwt = JwtSettings.FromEnvironment();
var tokens = new TokenIssuer(jwt, int.TryParse(Environment.GetEnvironmentVariable("JWT_LIFETIME_MINUTES"), out var minutes) ? minutes : 60);
var serviceTokens = new ServiceTokens(
    NutritionToUser: Env.Required("NUTRITION_TO_USER_TOKEN"),
    ProgressToUser: Env.Required("PROGRESS_TO_USER_TOKEN"),
    UserToNutrition: Env.Required("USER_TO_NUTRITION_TOKEN"));

builder.Services.AddSingleton(Database.Create(Env.Required("DATABASE_URL")));
builder.Services.AddSingleton(tokens);
builder.Services.AddSingleton(serviceTokens);
builder.Services.AddSingleton<IPasswordHasher<UserRow>, PasswordHasher<UserRow>>();
builder.Services.AddScoped<UserStore>();
builder.Services.AddHttpClient("nutrition", client =>
{
    client.BaseAddress = Env.RequiredUrl("NUTRITION_SERVICE_URL");
    client.Timeout = TimeSpan.FromSeconds(2);
});
builder.Services.AddJwt(jwt);
builder.Services.AddRequestLogging("user");
builder.Services.AddProblemDetails();
builder.Services.AddOpenApi(options => options.AddDocumentTransformer((document, _, _) =>
{
    document.Info.Title = "FitTrack User Service";
    return Task.CompletedTask;
}));

var app = builder.Build();

await Database.MigrateAsync(app.Services.GetRequiredService<Npgsql.NpgsqlDataSource>(), lockId: 41001);
await AdminSeed.RunAsync(app.Services);

app.UseRequestLogging();
app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();

app.MapOpenApi("/openapi.json");
app.UseSwaggerUI(options =>
{
    options.SwaggerEndpoint("/openapi.json", "User Service");
    options.RoutePrefix = "docs";
});
app.MapGet("/health", () => Results.Ok(new { status = "ok" })).ExcludeFromDescription();

app.MapAuthEndpoints();
app.MapUserEndpoints();
app.MapInternalEndpoints();

app.Run();

public record ServiceTokens(string NutritionToUser, string ProgressToUser, string UserToNutrition);
