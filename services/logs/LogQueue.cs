using RabbitMQ.Client;
using RabbitMQ.Client.Exceptions;

namespace FitTrack.LogsService;

public class QueueUnavailableException(Exception inner) : Exception("RabbitMQ is unavailable", inner);

// Moves logs from the RabbitMQ queue to the database. The queue is created by RabbitMQ (compose.yaml).
public class LogQueue(string rabbitUrl, ILogger<LogQueue> logger)
{
    private const string Queue = "fittrack.logging";
    private const int BatchSize = 500;

    private readonly ConnectionFactory factory = new()
    {
        Uri = new Uri(rabbitUrl),
        ClientProvidedName = "logs",
        AutomaticRecoveryEnabled = false, // every POST /logs opens its own connection
        RequestedConnectionTimeout = TimeSpan.FromSeconds(5),
    };

    public async Task<TransferResult> TransferAsync(LogStore store)
    {
        var (transferred, skipped) = (0, 0);
        try
        {
            await using var connection = await factory.CreateConnectionAsync();
            await using var channel = await connection.CreateChannelAsync();

            // Take only what is waiting now, so constant new logs cannot keep the request open.
            var remaining = await channel.MessageCountAsync(Queue);
            while (remaining > 0)
            {
                var batch = new List<LogMessage>();
                ulong lastTag = 0;
                while (remaining > 0 && batch.Count < BatchSize)
                {
                    if (await channel.BasicGetAsync(Queue, autoAck: false) is not { } message)
                    {
                        remaining = 0;
                        break;
                    }
                    remaining--;
                    if (LogMessage.Parse(message.Body.Span) is { } log)
                    {
                        batch.Add(log);
                        lastTag = message.DeliveryTag;
                    }
                    else
                    {
                        // It would be invalid next time too, so it must not go back to the queue.
                        await channel.BasicRejectAsync(message.DeliveryTag, requeue: false);
                        skipped++;
                    }
                }
                if (batch.Count == 0) continue;

                // Confirm only after the commit. If saving fails, RabbitMQ returns the messages to the queue.
                await store.SaveAsync(batch);
                await channel.BasicAckAsync(lastTag, multiple: true);
                transferred += batch.Count;
            }
        }
        catch (Exception e) when (e is BrokerUnreachableException or RabbitMQClientException)
        {
            logger.LogWarning("RabbitMQ is not available ({Error}), {Transferred} logs were transferred", e.GetType().Name, transferred);
            throw new QueueUnavailableException(e);
        }
        if (skipped > 0) logger.LogWarning("{Skipped} messages were not valid logs", skipped);
        logger.LogInformation("{Transferred} logs transferred from RabbitMQ", transferred);
        return new TransferResult(transferred, skipped);
    }
}
