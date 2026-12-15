using FitTrack;
using FitTrack.LogsService;

var builder = WebApplication.CreateBuilder(args);

var rabbitUrl = Env.Required("RABBITMQ_URL");
builder.Services.AddSingleton(Database.Create(Env.Required("DATABASE_URL")));
builder.Services.AddSingleton(provider => new LogQueue(rabbitUrl, provider.GetRequiredService<ILogger<LogQueue>>()));
builder.Services.AddScoped<LogStore>();
builder.Services.AddJwt(JwtSettings.FromEnvironment());
builder.Services.AddProblemDetails();
builder.Services.AddOpenApi(options => options.AddDocumentTransformer((document, _, _) =>
{
    document.Info.Title = "FitTrack Logs Service";
    return Task.CompletedTask;
}));

var app = builder.Build();

await Database.MigrateAsync(app.Services.GetRequiredService<Npgsql.NpgsqlDataSource>(), lockId: 41009);

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();

app.MapOpenApi("/openapi.json");
app.UseSwaggerUI(options =>
{
    options.SwaggerEndpoint("/openapi.json", "Logs Service");
    options.RoutePrefix = "docs";
});
app.MapGet("/health", () => Results.Ok(new { status = "ok" })).ExcludeFromDescription();

app.MapLogEndpoints();

app.Run();
