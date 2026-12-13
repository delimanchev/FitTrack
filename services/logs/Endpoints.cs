using System.Globalization;

namespace FitTrack.LogsService;

public static class Endpoints
{
    // The logs show what every user does, so all three calls are only for administrators.
    public static void MapLogEndpoints(this WebApplication app)
    {
        var logs = app.MapGroup("/logs").WithTags("Logs").RequireAuthorization("Admin")
            .ProducesProblem(401).ProducesProblem(403);

        logs.MapPost("", async (LogQueue queue, LogStore store) =>
        {
            try { return Results.Ok(await queue.TransferAsync(store)); }
            catch (QueueUnavailableException e) { return Problems.Unavailable(e.Message); }
        })
        .Produces<TransferResult>().ProducesProblem(503);

        logs.MapGet("/{datumOd}/{datumDo}", async (string datumOd, string datumDo, LogStore store) =>
        {
            if (ParseDay(datumOd) is not { } from || ParseDay(datumDo) is not { } to)
                return Problems.BadRequest("Dates must have the form YYYY-MM-DD");
            if (from > to) return Problems.BadRequest("datumOd must not be after datumDo");
            return Results.Ok(await store.ListAsync(from, to));
        })
        .Produces<IEnumerable<StoredLog>>().ProducesProblem(400);

        logs.MapDelete("", async (LogStore store) =>
        {
            await store.DeleteAllAsync();
            return Results.NoContent();
        })
        .Produces(204);
    }

    private static DateOnly? ParseDay(string value) =>
        DateOnly.TryParseExact(value, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var day) ? day : null;
}
