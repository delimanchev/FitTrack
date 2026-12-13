using Dapper;
using FitTrack;
using FitTrack.WorkoutService;

DefaultTypeMap.MatchNamesWithUnderscores = true;

var builder = WebApplication.CreateBuilder(args);

var jwt = JwtSettings.FromEnvironment();
builder.Services.AddSingleton(Database.Create(Env.Required("DATABASE_URL")));
builder.Services.AddSingleton(new ServiceTokens(
    WorkoutToExercise: Env.Required("WORKOUT_TO_EXERCISE_TOKEN"),
    WorkoutToProgress: Env.Required("WORKOUT_TO_PROGRESS_TOKEN"),
    GoalsToWorkout: Env.Required("GOALS_TO_WORKOUT_TOKEN")));
builder.Services.AddScoped<WorkoutStore>();
builder.Services.AddScoped<Dependencies>();
builder.Services.AddHttpClient("exercise", client =>
{
    client.BaseAddress = Env.RequiredUrl("EXERCISE_SERVICE_URL");
    client.Timeout = TimeSpan.FromSeconds(2);
});
builder.Services.AddHttpClient("progress", client =>
{
    client.BaseAddress = Env.RequiredUrl("PROGRESS_SERVICE_URL");
    client.Timeout = TimeSpan.FromSeconds(2);
});
builder.Services.AddJwt(jwt);
builder.Services.AddRequestLogging("workout");
builder.Services.AddProblemDetails();
builder.Services.AddOpenApi(options => options.AddDocumentTransformer((document, _, _) =>
{
    document.Info.Title = "FitTrack Workout Service";
    return Task.CompletedTask;
}));

var app = builder.Build();

await Database.MigrateAsync(app.Services.GetRequiredService<Npgsql.NpgsqlDataSource>(), lockId: 41004);

app.UseRequestLogging();
app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();

app.MapOpenApi("/openapi.json");
app.UseSwaggerUI(options =>
{
    options.SwaggerEndpoint("/openapi.json", "Workout Service");
    options.RoutePrefix = "docs";
});
app.MapGet("/health", () => Results.Ok(new { status = "ok" })).ExcludeFromDescription();

app.MapWorkoutEndpoints();
app.MapInternalEndpoints();

app.Run();
