using Dapper;
using Npgsql;

namespace FitTrack.LogsService;

public class LogStore(NpgsqlDataSource db)
{
    // All logs of one batch are saved together or not at all.
    public async Task SaveAsync(IReadOnlyCollection<LogMessage> logs)
    {
        await using var connection = await db.OpenConnectionAsync();
        await using var tx = await connection.BeginTransactionAsync();
        await connection.ExecuteAsync("""
            INSERT INTO logs (logged_at, type, url, correlation_id, application, message)
            VALUES (@Timestamp, @Type, @Url, @CorrelationId, @Application, @Message)
            """,
            logs.Select(log => new
            {
                Timestamp = log.Timestamp!.Value.UtcDateTime, log.Type, log.Url, log.CorrelationId, log.Application, log.Message,
            }), tx);
        await tx.CommitAsync();
    }

    // Both days are included. Days are in UTC, like the timestamps.
    public async Task<IEnumerable<StoredLog>> ListAsync(DateOnly from, DateOnly to)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QueryAsync<StoredLog>("""
            SELECT id AS Id, logged_at AS Timestamp, type AS Type, url AS Url,
                   correlation_id AS CorrelationId, application AS Application, message AS Message
            FROM logs
            WHERE logged_at >= @from AND logged_at < @to + interval '1 day'
            ORDER BY logged_at, id
            """, new { from = from.ToDateTime(TimeOnly.MinValue, DateTimeKind.Utc), to = to.ToDateTime(TimeOnly.MinValue, DateTimeKind.Utc) });
    }

    public async Task<int> DeleteAllAsync()
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.ExecuteAsync("DELETE FROM logs");
    }
}
