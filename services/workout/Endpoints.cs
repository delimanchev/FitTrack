using static FitTrack.WorkoutService.Dependencies;

namespace FitTrack.WorkoutService;

public static class Endpoints
{
    public static void MapWorkoutEndpoints(this WebApplication app)
    {
        var workouts = app.MapGroup("/api/workouts").WithTags("Workouts").RequireAuthorization().ProducesProblem(401);

        workouts.MapGet("", async (HttpContext http, WorkoutStore store, string? status, int limit = 50, int offset = 0) =>
        {
            if (status is not (null or "planned" or "completed")) return Problems.BadRequest("status must be planned or completed");
            if (limit is < 1 or > 100 || offset < 0) return Problems.BadRequest("limit must be 1-100 and offset at least 0");
            return Results.Ok(await store.ListAsync(http.UserId(), status, limit, offset));
        })
        .Produces<IEnumerable<WorkoutSummary>>().ProducesProblem(400);

        workouts.MapGet("/{id:int}", async (int id, HttpContext http, WorkoutStore store) =>
        {
            var (workout, error) = await Owned(id, http, store);
            return error ?? Results.Ok(await store.DetailAsync(workout!));
        })
        .Produces<WorkoutDetail>().ProducesProblem(403).ProducesProblem(404);

        workouts.MapPost("", async (WorkoutInput input, HttpContext http, WorkoutStore store) =>
        {
            if (Validate(input.Name, input.Notes, requireName: true) is { } error) return error;
            var id = await store.CreateAsync(http.UserId(), input.Name!.Trim(), input.PlannedFor, input.Notes?.Trim() ?? "");
            return Results.Created($"/api/workouts/{id}", await store.DetailAsync((await store.FindAsync(id))!));
        })
        .Produces<WorkoutDetail>(201).ProducesProblem(400);

        workouts.MapPut("/{id:int}", async (int id, WorkoutInput input, HttpContext http, WorkoutStore store) =>
        {
            var (workout, error) = await Owned(id, http, store);
            if (error is not null) return error;
            if (Validate(input.Name, input.Notes, requireName: true) is { } invalid) return invalid;
            await store.UpdateAsync(id, input.Name!.Trim(), input.PlannedFor, input.Notes?.Trim() ?? "");
            return Results.Ok(await store.DetailAsync((await store.FindAsync(id))!));
        })
        .Produces<WorkoutDetail>().ProducesProblem(400).ProducesProblem(403).ProducesProblem(404);

        // Partial update. "completed": true completes the workout and stores the latest weight from Progress.
        workouts.MapPatch("/{id:int}", async (int id, WorkoutPatch input, HttpContext http, WorkoutStore store, Dependencies deps) =>
        {
            var (workout, error) = await Owned(id, http, store);
            if (error is not null) return error;
            if (Validate(input.Name, input.Notes, requireName: false) is { } invalid) return invalid;
            if (input.Completed is false) return Problems.BadRequest("A completed workout cannot be reopened; send completed: true or leave it out");

            if (input.Completed is true)
            {
                if (workout!.CompletedAt is not null) return Problems.Conflict("This workout is already completed");
                var (outcome, weight) = await deps.LatestWeightAsync(workout.UserId);
                if (outcome == Outcome.Unavailable) return Problems.Unavailable("Progress Service is unavailable");
                if (!await store.CompleteAsync(id, weight, input.Name?.Trim(), input.PlannedFor, input.Notes?.Trim()))
                    return Problems.Conflict("This workout is already completed");
            }
            else if (input.Name is not null || input.PlannedFor is not null || input.Notes is not null)
            {
                await store.UpdateAsync(id, input.Name?.Trim() ?? workout!.Name, input.PlannedFor ?? workout!.PlannedFor, input.Notes?.Trim() ?? workout!.Notes);
            }

            return await store.FindAsync(id) is { } updated
                ? Results.Ok(await store.DetailAsync(updated))
                : Problems.NotFound("Workout not found");
        })
        .Produces<WorkoutDetail>().ProducesProblem(400).ProducesProblem(403).ProducesProblem(404).ProducesProblem(409).ProducesProblem(503);

        workouts.MapDelete("/{id:int}", async (int id, HttpContext http, WorkoutStore store) =>
        {
            var (_, error) = await Owned(id, http, store);
            if (error is not null) return error;
            await store.DeleteAsync(id);
            return Results.NoContent();
        })
        .Produces(204).ProducesProblem(403).ProducesProblem(404);

        workouts.MapPost("/{id:int}/exercises", async (int id, ItemInput input, HttpContext http, WorkoutStore store, Dependencies deps) =>
        {
            var (_, error) = await Owned(id, http, store);
            if (error is not null) return error;
            if (ValidateItem(input) is { } invalid) return invalid;
            var (outcome, name) = await deps.FindExerciseAsync(input.ExerciseId!.Value);
            if (ExerciseError(outcome) is { } failed) return failed;
            var item = await store.AddItemAsync(id, input.ExerciseId.Value, name!, input.Sets!.Value, input.Reps!.Value, input.LoadKg);
            return Results.Created($"/api/workouts/{id}/exercises/{item.Id}", item);
        })
        .Produces<WorkoutItem>(201).ProducesProblem(400).ProducesProblem(403).ProducesProblem(404).ProducesProblem(503);

        workouts.MapPut("/{id:int}/exercises/{itemId:int}", async (int id, int itemId, ItemInput input, HttpContext http, WorkoutStore store, Dependencies deps) =>
        {
            var (_, error) = await Owned(id, http, store);
            if (error is not null) return error;
            if (await store.FindItemAsync(id, itemId) is null) return Problems.NotFound("Workout item not found");
            if (ValidateItem(input) is { } invalid) return invalid;
            var (outcome, name) = await deps.FindExerciseAsync(input.ExerciseId!.Value);
            if (ExerciseError(outcome) is { } failed) return failed;
            var item = await store.UpdateItemAsync(id, itemId, input.ExerciseId.Value, name!, input.Sets!.Value, input.Reps!.Value, input.LoadKg);
            return item is null ? Problems.NotFound("Workout item not found") : Results.Ok(item);
        })
        .Produces<WorkoutItem>().ProducesProblem(400).ProducesProblem(403).ProducesProblem(404).ProducesProblem(503);

        workouts.MapDelete("/{id:int}/exercises/{itemId:int}", async (int id, int itemId, HttpContext http, WorkoutStore store) =>
        {
            var (_, error) = await Owned(id, http, store);
            if (error is not null) return error;
            return await store.DeleteItemAsync(id, itemId) ? Results.NoContent() : Problems.NotFound("Workout item not found");
        })
        .Produces(204).ProducesProblem(403).ProducesProblem(404);
    }

    // Internal route for Goals: completed workouts of X-User-Id in [from, to), UTC dates.
    public static void MapInternalEndpoints(this WebApplication app)
    {
        app.MapGet("/workouts/completed", async (HttpContext http, WorkoutStore store, ServiceTokens tokens, DateOnly? from, DateOnly? to) =>
        {
            if (!ServiceToken.Matches(http, tokens.GoalsToWorkout)) return Problems.Forbidden("Invalid service token");
            if (ServiceToken.UserId(http) is not { } userId) return Problems.BadRequest("X-User-Id is required");
            if (from is null || to is null || from >= to) return Problems.BadRequest("from and to are required dates and from must be before to");
            return Results.Ok(await store.CompletedBetweenAsync(userId, from.Value, to.Value));
        })
        .WithTags("Internal").Produces<IEnumerable<CompletedWorkout>>().ProducesProblem(400).ProducesProblem(403);
    }

    // 404 when the workout does not exist, 403 when it belongs to someone else.
    private static async Task<(WorkoutRow?, IResult?)> Owned(int id, HttpContext http, WorkoutStore store)
    {
        var workout = await store.FindAsync(id);
        if (workout is null) return (null, Problems.NotFound("Workout not found"));
        if (workout.UserId != http.UserId()) return (null, Problems.Forbidden("This workout belongs to another user"));
        return (workout, null);
    }

    private static IResult? ExerciseError(Outcome outcome) => outcome switch
    {
        Outcome.Missing => Problems.NotFound("Exercise does not exist"),
        Outcome.Unavailable => Problems.Unavailable("Exercise Service is unavailable"),
        _ => null,
    };

    private static IResult? Validate(string? name, string? notes, bool requireName)
    {
        var trimmed = name?.Trim();
        if ((requireName || name is not null) && (string.IsNullOrEmpty(trimmed) || trimmed.Length > 100))
            return Problems.BadRequest("Name must be 1 to 100 characters long");
        if (notes is { Length: > 1000 }) return Problems.BadRequest("Notes can have at most 1000 characters");
        return null;
    }

    private static IResult? ValidateItem(ItemInput input)
    {
        if (input.ExerciseId is null or < 1) return Problems.BadRequest("exerciseId is required");
        if (input.Sets is not (>= 1 and <= 100)) return Problems.BadRequest("sets must be between 1 and 100");
        if (input.Reps is not (>= 1 and <= 1000)) return Problems.BadRequest("reps must be between 1 and 1000");
        if (input.LoadKg is < 0 or > 10000) return Problems.BadRequest("loadKg must be between 0 and 10000");
        return null;
    }
}
