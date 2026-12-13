using System.Diagnostics;
using System.Globalization;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Threading.Channels;
using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Http.Extensions;
using Microsoft.AspNetCore.WebUtilities;
using RabbitMQ.Client;

namespace FitTrack;

// Request logs with a correlation ID. The same file is used in User, Exercise and
// Workout. The log format and the RabbitMQ names are described in docs/naloga-4.md.

public record LogEntry(DateTime Time, string Type, string Url, string CorrelationId, string Application, string Message)
{
    // <timestamp> <LogType> <URL> Correlation: <id> [<application>] - <message>
    public string ToLine() =>
        $"{Time.ToString("yyyy-MM-dd HH:mm:ss,fff", CultureInfo.InvariantCulture)} {Type} {Url} Correlation: {CorrelationId} [{Application}] - {Message}";

    public byte[] ToJson() => JsonSerializer.SerializeToUtf8Bytes(new
    {
        timestamp = Time.ToString("yyyy-MM-dd'T'HH:mm:ss.fff'Z'", CultureInfo.InvariantCulture),
        type = Type,
        url = Url,
        correlationId = CorrelationId,
        application = Application,
        message = Message,
    });
}

public static partial class CorrelationId
{
    public const string Header = "X-Correlation-Id";

    // Uses the ID from the caller, or creates a new one if it is missing or not valid.
    public static string GetOrCreate(HttpContext http)
    {
        if (http.Items[Header] is string known) return known;
        var value = http.Request.Headers[Header].ToString();
        if (!Valid().IsMatch(value)) value = Guid.NewGuid().ToString();
        http.Items[Header] = value;
        return value;
    }

    [GeneratedRegex(@"\A[A-Za-z0-9-]{1,64}\z")]
    private static partial Regex Valid();
}

public static class RequestLogging
{
    public static void AddRequestLogging(this IServiceCollection services, string application)
    {
        services.AddSingleton(provider => new LogPublisher(
            application, Environment.GetEnvironmentVariable("RABBITMQ_URL"), provider.GetRequiredService<ILogger<LogPublisher>>()));
        services.AddHostedService(provider => provider.GetRequiredService<LogPublisher>());

        // Every HttpClient call to another service carries the correlation ID.
        services.AddHttpContextAccessor();
        services.AddTransient<CorrelationHandler>();
        services.ConfigureHttpClientDefaults(client => client.AddHttpMessageHandler<CorrelationHandler>());
    }

    // Must be the first middleware, so it also sees the responses for exceptions and rejected tokens.
    public static void UseRequestLogging(this WebApplication app)
    {
        var logs = app.Services.GetRequiredService<LogPublisher>();
        app.Use(async (http, next) =>
        {
            var correlationId = CorrelationId.GetOrCreate(http);
            http.Response.OnStarting(() =>
            {
                http.Response.Headers[CorrelationId.Header] = correlationId;
                return Task.CompletedTask;
            });

            var (method, url, started) = (http.Request.Method, http.Request.GetEncodedUrl(), Stopwatch.GetTimestamp());
            await next(http);

            var status = http.Response.StatusCode;
            var message = $"{method} {status} ({Stopwatch.GetElapsedTime(started).TotalMilliseconds:0} ms)";
            if (status >= 400) message += $" {ReasonPhrases.GetReasonPhrase(status)}";
            // Only the exception type: its message could contain user data.
            if (http.Features.Get<IExceptionHandlerFeature>()?.Error is { } error) message += $": {error.GetType().Name}";
            logs.Write(status switch { >= 500 => "ERROR", >= 400 => "WARN", _ => "INFO" }, url, correlationId, message);
        });
    }
}

public class CorrelationHandler(IHttpContextAccessor accessor, LogPublisher logs) : DelegatingHandler
{
    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellation)
    {
        if (accessor.HttpContext is not { } http) return await base.SendAsync(request, cancellation);

        var correlationId = CorrelationId.GetOrCreate(http);
        request.Headers.Remove(CorrelationId.Header);
        request.Headers.Add(CorrelationId.Header, correlationId);
        try
        {
            return await base.SendAsync(request, cancellation);
        }
        catch (Exception e) when (e is HttpRequestException or OperationCanceledException)
        {
            logs.Write("ERROR", request.RequestUri!.AbsoluteUri, correlationId, $"{request.Method} failed: {e.GetType().Name}");
            throw;
        }
    }
}

// Writes logs to the console and sends them to RabbitMQ in the background, so a
// request never waits for the broker. While RabbitMQ is down, the last 1000 logs
// are kept in memory and sent after it is back.
public class LogPublisher(string application, string? rabbitUrl, ILogger<LogPublisher> logger) : BackgroundService
{
    private const string Exchange = "fittrack.logs";
    private const string RoutingKey = "log";

    private readonly Channel<LogEntry> queue = Channel.CreateBounded<LogEntry>(
        new BoundedChannelOptions(1000) { FullMode = BoundedChannelFullMode.DropOldest, SingleReader = true });

    private LogEntry? pending;

    public void Write(string type, string url, string correlationId, string message)
    {
        var entry = new LogEntry(DateTime.UtcNow, type, url, correlationId, application, message);
        Console.WriteLine(entry.ToLine());
        if (!string.IsNullOrWhiteSpace(rabbitUrl)) queue.Writer.TryWrite(entry);
    }

    protected override async Task ExecuteAsync(CancellationToken stopping)
    {
        if (string.IsNullOrWhiteSpace(rabbitUrl))
        {
            logger.LogWarning("RABBITMQ_URL is not set, logs are written only to the console");
            return;
        }

        var factory = new ConnectionFactory
        {
            Uri = new Uri(rabbitUrl),
            ClientProvidedName = application,
            AutomaticRecoveryEnabled = false, // the loop below reconnects
            RequestedConnectionTimeout = TimeSpan.FromSeconds(5),
        };
        while (!stopping.IsCancellationRequested)
        {
            try
            {
                await PublishAsync(factory, stopping);
                return; // the service is stopping and every log was sent
            }
            catch (Exception e) when (!stopping.IsCancellationRequested)
            {
                logger.LogWarning("RabbitMQ is not available ({Error}), next attempt in 5 s", e.GetType().Name);
                if (queue.Reader.Completion.IsCompleted) return;
                await Task.Delay(TimeSpan.FromSeconds(5), stopping);
            }
        }
    }

    private async Task PublishAsync(ConnectionFactory factory, CancellationToken stopping)
    {
        await using var connection = await factory.CreateConnectionAsync(stopping);
        // With confirms, BasicPublishAsync returns after RabbitMQ has accepted the message.
        await using var channel = await connection.CreateChannelAsync(
            new CreateChannelOptions(publisherConfirmationsEnabled: true, publisherConfirmationTrackingEnabled: true), stopping);
        var properties = new BasicProperties { ContentType = "application/json", DeliveryMode = DeliveryModes.Persistent };

        while (pending is not null || await queue.Reader.WaitToReadAsync(stopping))
        {
            // A log that could not be sent stays in `pending` for the next connection.
            if (pending is null && !queue.Reader.TryRead(out pending)) continue;
            await channel.BasicPublishAsync(Exchange, RoutingKey, mandatory: false, properties, pending.ToJson(), stopping);
            pending = null;
        }
    }

    // Give the last logs a moment to be sent before the service stops.
    public override async Task StopAsync(CancellationToken cancellation)
    {
        queue.Writer.TryComplete();
        if (ExecuteTask is { } running) await Task.WhenAny(running, Task.Delay(TimeSpan.FromSeconds(2), cancellation));
        await base.StopAsync(cancellation);
    }
}
