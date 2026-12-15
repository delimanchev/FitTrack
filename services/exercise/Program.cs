using FitTrack;
using FitTrack.ExerciseService;

var builder = WebApplication.CreateBuilder(args);

var jwt = JwtSettings.FromEnvironment();
builder.Services.AddSingleton(Database.Create(Env.Required("DATABASE_URL")));
builder.Services.AddSingleton(new ServiceTokens(
    ExerciseToProgress: Env.Required("EXERCISE_TO_PROGRESS_TOKEN"),
    WorkoutToExercise: Env.Required("WORKOUT_TO_EXERCISE_TOKEN")));
builder.Services.AddScoped<CatalogStore>();
builder.Services.AddHttpClient("progress", client =>
{
    client.BaseAddress = Env.RequiredUrl("PROGRESS_SERVICE_URL");
    client.Timeout = TimeSpan.FromSeconds(2);
});
builder.Services.AddJwt(jwt);
builder.Services.AddRequestLogging("exercise");
builder.Services.AddProblemDetails();
builder.Services.AddOpenApi(options => options.AddDocumentTransformer((document, _, _) =>
{
    document.Info.Title = "FitTrack Exercise Service";
    return Task.CompletedTask;
}));

var app = builder.Build();

await Database.MigrateAsync(app.Services.GetRequiredService<Npgsql.NpgsqlDataSource>(), lockId: 41005);

app.UseRequestLogging();
app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();

app.MapOpenApi("/openapi.json");
app.UseSwaggerUI(options =>
{
    options.SwaggerEndpoint("/openapi.json", "Exercise Service");
    options.RoutePrefix = "docs";
});
app.MapGet("/health", () => Results.Ok(new { status = "ok" })).ExcludeFromDescription();

app.MapExerciseEndpoints();
app.MapMuscleGroupEndpoints();
app.MapInternalEndpoints();

app.Run();
