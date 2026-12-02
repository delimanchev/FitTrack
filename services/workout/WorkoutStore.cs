using Dapper;
using Npgsql;

namespace FitTrack.WorkoutService;

public class WorkoutStore(NpgsqlDataSource db)
{
    private const string ItemColumns =
        "id AS Id, exercise_id AS ExerciseId, exercise_name AS ExerciseName, sets AS Sets, reps AS Reps, load_kg AS LoadKg";

    // status: null (all), "planned" or "completed". Filtering and paging happen in the database.
    public async Task<IEnumerable<WorkoutSummary>> ListAsync(string userId, string? status, int limit, int offset)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QueryAsync<WorkoutSummary>("""
            SELECT w.id AS Id, w.name AS Name, w.planned_for AS PlannedFor, w.notes AS Notes,
                   w.completed_at AS CompletedAt, w.weight_kg AS WeightKg,
                   (SELECT count(*)::int FROM workout_exercises i WHERE i.workout_id = w.id) AS ExerciseCount
            FROM workouts w
            WHERE w.user_id = @userId
              AND (@status::text IS NULL
                   OR (@status = 'completed' AND w.completed_at IS NOT NULL)
                   OR (@status = 'planned' AND w.completed_at IS NULL))
            ORDER BY w.created_at DESC, w.id DESC
            LIMIT @limit OFFSET @offset
            """, new { userId, status, limit, offset });
    }

    public async Task<WorkoutRow?> FindAsync(int id)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleOrDefaultAsync<WorkoutRow>(
            "SELECT id, user_id, name, planned_for, notes, completed_at, weight_kg FROM workouts WHERE id = @id", new { id });
    }

    public async Task<WorkoutDetail> DetailAsync(WorkoutRow w)
    {
        await using var connection = await db.OpenConnectionAsync();
        var items = await connection.QueryAsync<WorkoutItem>(
            $"SELECT {ItemColumns} FROM workout_exercises WHERE workout_id = @id ORDER BY id", new { id = w.Id });
        return new WorkoutDetail(w.Id, w.Name, w.PlannedFor, w.Notes, w.CompletedAt, w.WeightKg, items);
    }

    public async Task<int> CreateAsync(string userId, string name, DateOnly? plannedFor, string notes)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.ExecuteScalarAsync<int>("""
            INSERT INTO workouts (user_id, name, planned_for, notes) VALUES (@userId, @name, @plannedFor, @notes) RETURNING id
            """, new { userId, name, plannedFor, notes });
    }

    public async Task UpdateAsync(int id, string name, DateOnly? plannedFor, string notes)
    {
        await using var connection = await db.OpenConnectionAsync();
        await connection.ExecuteAsync(
            "UPDATE workouts SET name = @name, planned_for = @plannedFor, notes = @notes WHERE id = @id",
            new { id, name, plannedFor, notes });
    }

    // A competing completion must leave the entire workout unchanged.
    public async Task<bool> CompleteAsync(int id, decimal? weightKg, string? name, DateOnly? plannedFor, string? notes)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.ExecuteAsync("""
            UPDATE workouts
            SET completed_at = now(), weight_kg = @weightKg,
                name = coalesce(@name, name), planned_for = coalesce(@plannedFor, planned_for),
                notes = coalesce(@notes, notes)
            WHERE id = @id AND completed_at IS NULL
            """, new { id, weightKg, name, plannedFor, notes }) == 1;
    }

    // Items are removed in the same statement through ON DELETE CASCADE.
    public async Task DeleteAsync(int id)
    {
        await using var connection = await db.OpenConnectionAsync();
        await connection.ExecuteAsync("DELETE FROM workouts WHERE id = @id", new { id });
    }

    public async Task<WorkoutItem?> FindItemAsync(int workoutId, int itemId)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleOrDefaultAsync<WorkoutItem>(
            $"SELECT {ItemColumns} FROM workout_exercises WHERE id = @itemId AND workout_id = @workoutId", new { workoutId, itemId });
    }

    public async Task<WorkoutItem> AddItemAsync(int workoutId, int exerciseId, string exerciseName, int sets, int reps, decimal? loadKg)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleAsync<WorkoutItem>($"""
            INSERT INTO workout_exercises (workout_id, exercise_id, exercise_name, sets, reps, load_kg)
            VALUES (@workoutId, @exerciseId, @exerciseName, @sets, @reps, @loadKg)
            RETURNING {ItemColumns}
            """, new { workoutId, exerciseId, exerciseName, sets, reps, loadKg });
    }

    public async Task<WorkoutItem?> UpdateItemAsync(int workoutId, int itemId, int exerciseId, string exerciseName, int sets, int reps, decimal? loadKg)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleOrDefaultAsync<WorkoutItem>($"""
            UPDATE workout_exercises
            SET exercise_id = @exerciseId, exercise_name = @exerciseName, sets = @sets, reps = @reps, load_kg = @loadKg
            WHERE id = @itemId AND workout_id = @workoutId
            RETURNING {ItemColumns}
            """, new { workoutId, itemId, exerciseId, exerciseName, sets, reps, loadKg });
    }

    public async Task<bool> DeleteItemAsync(int workoutId, int itemId)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.ExecuteAsync(
            "DELETE FROM workout_exercises WHERE id = @itemId AND workout_id = @workoutId", new { workoutId, itemId }) == 1;
    }

    // For Goals: from is included, to is excluded. Both are UTC dates.
    public async Task<IEnumerable<CompletedWorkout>> CompletedBetweenAsync(string userId, DateOnly from, DateOnly to)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QueryAsync<CompletedWorkout>("""
            SELECT id AS Id, name AS Name, completed_at AS CompletedAt
            FROM workouts
            WHERE user_id = @userId AND completed_at >= @fromUtc AND completed_at < @toUtc
            ORDER BY completed_at
            """, new
        {
            userId,
            fromUtc = DateTime.SpecifyKind(from.ToDateTime(TimeOnly.MinValue), DateTimeKind.Utc),
            toUtc = DateTime.SpecifyKind(to.ToDateTime(TimeOnly.MinValue), DateTimeKind.Utc),
        });
    }
}
