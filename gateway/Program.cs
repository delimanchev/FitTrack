// API Gateway: forwards the public /api/* routes to the microservices.
// Routes and service addresses are in appsettings.json. Internal routes
// (/users/{id}, /exercises/{id}, /meals/summary, /progress/latest,
// /workouts/completed) have no route here, so they stay inside the Compose network.
// The Authorization header is forwarded unchanged; every service checks the JWT itself.
var builder = WebApplication.CreateBuilder(args);

builder.Services.AddReverseProxy()
    .LoadFromConfig(builder.Configuration.GetSection("ReverseProxy"));

var app = builder.Build();

app.MapGet("/health", () => Results.Ok(new { status = "ok" }));
app.MapReverseProxy();

app.Run();
