using System.Text.Json;

namespace FitTrack.LogsService;

// One log in the format from docs/naloga-4.md.
public record LogMessage(DateTimeOffset? Timestamp, string? Type, string? Url, string? CorrelationId, string? Application, string? Message)
{
    // Returns null if the message is not a log in the agreed format.
    public static LogMessage? Parse(ReadOnlySpan<byte> json)
    {
        try
        {
            var log = JsonSerializer.Deserialize<LogMessage>(json, JsonSerializerOptions.Web);
            if (log?.Timestamp is null || log.Type is not ("INFO" or "WARN" or "ERROR")) return null;
            string?[] texts = [log.Url, log.CorrelationId, log.Application, log.Message];
            // PostgreSQL text cannot contain the character 0.
            return texts.All(text => !string.IsNullOrWhiteSpace(text) && !text.Contains('\0')) ? log : null;
        }
        catch (JsonException)
        {
            return null;
        }
    }
}

public record StoredLog(long Id, DateTime Timestamp, string Type, string Url, string CorrelationId, string Application, string Message);

// Skipped counts messages that were not valid logs. They are removed from the queue too.
public record TransferResult(int Transferred, int Skipped);
