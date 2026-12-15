// API Gateway: forwards the public /api/* routes to the microservices.
// Routes and service addresses are in appsettings.json. Internal routes
// (/users/{id}, /exercises/{id}, /meals/summary, /progress/latest,
// /workouts/completed) have no route here, so they stay inside the Compose network.
// The Authorization header is forwarded unchanged; every service checks the JWT itself.
// It also gives every request an X-Correlation-Id, which the services write to their logs.
using System.Text.RegularExpressions;

const string CorrelationHeader = "X-Correlation-Id";

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddReverseProxy()
    .LoadFromConfig(builder.Configuration.GetSection("ReverseProxy"));

var app = builder.Build();

// Keep a valid ID from the client, otherwise create a new one. YARP forwards the header.
app.Use((http, next) =>
{
    var id = http.Request.Headers[CorrelationHeader].ToString();
    if (!Regex.IsMatch(id, @"\A[A-Za-z0-9-]{1,64}\z")) id = Guid.NewGuid().ToString();
    http.Request.Headers[CorrelationHeader] = id;
    http.Response.OnStarting(() =>
    {
        http.Response.Headers[CorrelationHeader] = id;
        return Task.CompletedTask;
    });
    return next(http);
});

app.MapGet("/health", () => Results.Ok(new { status = "ok" }));
app.MapReverseProxy();

app.Run();
