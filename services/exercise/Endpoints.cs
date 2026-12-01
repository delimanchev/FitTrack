using System.Text.Json;
using Npgsql;

namespace FitTrack.ExerciseService;

public static class Endpoints
{
    public static void MapExerciseEndpoints(this WebApplication app)
    {
        var exercises = app.MapGroup("/api/exercises").WithTags("Exercises").RequireAuthorization().ProducesProblem(401);

        exercises.MapGet("", async (CatalogStore store, string? search, int? muscleGroupId, int limit = 50, int offset = 0) =>
        {
            if (limit is < 1 or > 100 || offset < 0) return Problems.BadRequest("limit must be 1-100 and offset at least 0");
            return Results.Ok(await store.ListExercisesAsync(string.IsNullOrWhiteSpace(search) ? null : search.Trim(), muscleGroupId, limit, offset));
        })
        .Produces<IEnumerable<Exercise>>().ProducesProblem(400);

        exercises.MapGet("/{id:int}", async (int id, CatalogStore store) =>
            await store.FindExerciseAsync(id) is { } exercise ? Results.Ok(exercise) : Problems.NotFound("Exercise not found"))
            .Produces<Exercise>().ProducesProblem(404);

        exercises.MapPost("", async (ExerciseInput input, CatalogStore store) =>
        {
            if (Validate(input) is { } error) return error;
            try
            {
                var id = await store.CreateExerciseAsync(input.Name!.Trim(), input.Description?.Trim() ?? "", input.MuscleGroupId!.Value, input.Met!.Value);
                return Results.Created($"/api/exercises/{id}", await store.FindExerciseAsync(id));
            }
            catch (PostgresException e) when (e.IsUniqueViolation()) { return Problems.Conflict("An exercise with this name already exists"); }
            catch (PostgresException e) when (e.IsForeignKeyViolation()) { return Problems.BadRequest("Muscle group does not exist"); }
        })
        .RequireAuthorization("Admin").Produces<Exercise>(201).ProducesProblem(400).ProducesProblem(403).ProducesProblem(409);

        exercises.MapPut("/{id:int}", async (int id, ExerciseInput input, CatalogStore store) =>
        {
            if (Validate(input) is { } error) return error;
            try
            {
                return await store.UpdateExerciseAsync(id, input.Name!.Trim(), input.Description?.Trim() ?? "", input.MuscleGroupId!.Value, input.Met!.Value)
                    ? Results.Ok(await store.FindExerciseAsync(id))
                    : Problems.NotFound("Exercise not found");
            }
            catch (PostgresException e) when (e.IsUniqueViolation()) { return Problems.Conflict("An exercise with this name already exists"); }
            catch (PostgresException e) when (e.IsForeignKeyViolation()) { return Problems.BadRequest("Muscle group does not exist"); }
        })
        .RequireAuthorization("Admin").Produces<Exercise>().ProducesProblem(400).ProducesProblem(403).ProducesProblem(404).ProducesProblem(409);

        exercises.MapDelete("/{id:int}", async (int id, CatalogStore store) =>
            await store.DeleteExerciseAsync(id) ? Results.NoContent() : Problems.NotFound("Exercise not found"))
            .RequireAuthorization("Admin").Produces(204).ProducesProblem(403).ProducesProblem(404);

        // kcal = MET × body weight (kg) × hours. The latest weight comes from Progress.
        exercises.MapGet("/{id:int}/energy-estimate", async (int id, int? minutes, HttpContext http, CatalogStore store,
            IHttpClientFactory clients, ServiceTokens tokens) =>
        {
            if (minutes is not (>= 1 and <= 600)) return Problems.BadRequest("minutes must be between 1 and 600");
            if (await store.FindExerciseAsync(id) is not { } exercise) return Problems.NotFound("Exercise not found");

            using var request = new HttpRequestMessage(HttpMethod.Get, "/progress/latest");
            request.Headers.Add("X-Service-Token", tokens.ExerciseToProgress);
            request.Headers.Add("X-User-Id", http.UserId());
            try
            {
                using var response = await clients.CreateClient("progress").SendAsync(request);
                if (response.StatusCode == System.Net.HttpStatusCode.NotFound)
                    return Problems.NotFound("No weight measurement yet. Add your weight in Progress first.");
                if (!response.IsSuccessStatusCode) return Problems.Unavailable("Progress Service is unavailable");

                using var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
                var weight = body.RootElement.GetProperty("weightKg").GetDecimal();
                var measuredAt = body.RootElement.GetProperty("measuredAt").GetString() ?? "";
                if (weight is <= 0 or > 1000) return Problems.Unavailable("Invalid weight from Progress Service");

                var kcal = Math.Round(exercise.Met * weight * minutes.Value / 60m, 1);
                return Results.Ok(new EnergyEstimate(exercise.Id, minutes.Value, exercise.Met, weight, measuredAt, kcal));
            }
            catch (Exception e) when (e is HttpRequestException or TaskCanceledException or JsonException or KeyNotFoundException or InvalidOperationException or FormatException)
            {
                return Problems.Unavailable("Progress Service is unavailable");
            }
        })
        .Produces<EnergyEstimate>().ProducesProblem(400).ProducesProblem(404).ProducesProblem(503);
    }

    public static void MapMuscleGroupEndpoints(this WebApplication app)
    {
        var groups = app.MapGroup("/api/muscle-groups").WithTags("Muscle groups").RequireAuthorization().ProducesProblem(401);

        groups.MapGet("", async (CatalogStore store) => Results.Ok(await store.ListMuscleGroupsAsync()))
            .Produces<IEnumerable<MuscleGroup>>();

        groups.MapPost("", async (MuscleGroupInput input, CatalogStore store) =>
        {
            if (ValidName(input.Name) is not { } name) return Problems.BadRequest("Name must be 1 to 100 characters long");
            try
            {
                var group = await store.CreateMuscleGroupAsync(name);
                return Results.Created($"/api/muscle-groups/{group.Id}", group);
            }
            catch (PostgresException e) when (e.IsUniqueViolation()) { return Problems.Conflict("This muscle group already exists"); }
        })
        .RequireAuthorization("Admin").Produces<MuscleGroup>(201).ProducesProblem(400).ProducesProblem(403).ProducesProblem(409);

        groups.MapPut("/{groupId:int}", async (int groupId, MuscleGroupInput input, CatalogStore store) =>
        {
            if (ValidName(input.Name) is not { } name) return Problems.BadRequest("Name must be 1 to 100 characters long");
            try
            {
                return await store.UpdateMuscleGroupAsync(groupId, name) is { } group ? Results.Ok(group) : Problems.NotFound("Muscle group not found");
            }
            catch (PostgresException e) when (e.IsUniqueViolation()) { return Problems.Conflict("This muscle group already exists"); }
        })
        .RequireAuthorization("Admin").Produces<MuscleGroup>().ProducesProblem(400).ProducesProblem(403).ProducesProblem(404).ProducesProblem(409);

        groups.MapDelete("/{groupId:int}", async (int groupId, CatalogStore store) =>
        {
            try
            {
                return await store.DeleteMuscleGroupAsync(groupId) ? Results.NoContent() : Problems.NotFound("Muscle group not found");
            }
            catch (PostgresException e) when (e.IsForeignKeyViolation())
            {
                return Problems.Conflict("This muscle group is still used by exercises");
            }
        })
        .RequireAuthorization("Admin").Produces(204).ProducesProblem(403).ProducesProblem(404).ProducesProblem(409);
    }

    // Internal route for Workout inside the Compose network.
    public static void MapInternalEndpoints(this WebApplication app)
    {
        app.MapGet("/exercises/{exerciseId:int}", async (int exerciseId, HttpContext http, CatalogStore store, ServiceTokens tokens) =>
        {
            if (!ServiceToken.Matches(http, tokens.WorkoutToExercise)) return Problems.Forbidden("Invalid service token");
            return await store.FindExerciseAsync(exerciseId) is { } e
                ? Results.Ok(new InternalExercise(e.Id, e.Name, e.Met, e.MuscleGroupId))
                : Problems.NotFound("Exercise not found");
        })
        .WithTags("Internal").Produces<InternalExercise>().ProducesProblem(403).ProducesProblem(404);
    }

    private static string? ValidName(string? name)
    {
        var trimmed = name?.Trim();
        return string.IsNullOrEmpty(trimmed) || trimmed.Length > 100 ? null : trimmed;
    }

    private static IResult? Validate(ExerciseInput input)
    {
        if (ValidName(input.Name) is null) return Problems.BadRequest("Name must be 1 to 100 characters long");
        if (input.Description is { Length: > 1000 }) return Problems.BadRequest("Description can have at most 1000 characters");
        if (input.MuscleGroupId is null) return Problems.BadRequest("muscleGroupId is required");
        if (input.Met is not (> 0 and <= 25)) return Problems.BadRequest("met must be greater than 0 and at most 25");
        return null;
    }
}
