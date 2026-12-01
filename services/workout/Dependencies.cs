using System.Net;
using System.Text.Json;

namespace FitTrack.WorkoutService;

// Calls to Exercise and Progress. Each call has a 2 s timeout (set on the HttpClient).
public class Dependencies(IHttpClientFactory clients, ServiceTokens tokens)
{
    public enum Outcome { Found, Missing, Unavailable }

    // Workout → Exercise: GET /exercises/{exerciseId}
    public async Task<(Outcome, string? Name)> FindExerciseAsync(int exerciseId)
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, $"/exercises/{exerciseId}");
        request.Headers.Add("X-Service-Token", tokens.WorkoutToExercise);
        try
        {
            using var response = await clients.CreateClient("exercise").SendAsync(request);
            if (response.StatusCode == HttpStatusCode.NotFound) return (Outcome.Missing, null);
            if (!response.IsSuccessStatusCode) return (Outcome.Unavailable, null);
            using var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
            var name = body.RootElement.GetProperty("name").GetString();
            return string.IsNullOrEmpty(name) ? (Outcome.Unavailable, null) : (Outcome.Found, name);
        }
        catch (Exception e) when (IsCallFailure(e))
        {
            return (Outcome.Unavailable, null);
        }
    }

    // Workout → Progress: GET /progress/latest. Missing means the user has no weight yet.
    public async Task<(Outcome, decimal? WeightKg)> LatestWeightAsync(string userId)
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, "/progress/latest");
        request.Headers.Add("X-Service-Token", tokens.WorkoutToProgress);
        request.Headers.Add("X-User-Id", userId);
        try
        {
            using var response = await clients.CreateClient("progress").SendAsync(request);
            if (response.StatusCode == HttpStatusCode.NotFound) return (Outcome.Missing, null);
            if (!response.IsSuccessStatusCode) return (Outcome.Unavailable, null);
            using var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
            var weight = body.RootElement.GetProperty("weightKg").GetDecimal();
            return weight is > 0 and <= 1000 ? (Outcome.Found, weight) : (Outcome.Unavailable, null);
        }
        catch (Exception e) when (IsCallFailure(e))
        {
            return (Outcome.Unavailable, null);
        }
    }

    private static bool IsCallFailure(Exception e) =>
        e is HttpRequestException or TaskCanceledException or JsonException or KeyNotFoundException or InvalidOperationException or FormatException;
}
