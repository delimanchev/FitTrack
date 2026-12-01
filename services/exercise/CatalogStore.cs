using Dapper;
using Npgsql;

namespace FitTrack.ExerciseService;

public class CatalogStore(NpgsqlDataSource db)
{
    private const string ExerciseSelect = """
        SELECT e.id AS Id, e.name AS Name, e.description AS Description,
               e.muscle_group_id AS MuscleGroupId, g.name AS MuscleGroupName, e.met AS Met
        FROM exercises e JOIN muscle_groups g ON g.id = e.muscle_group_id
        """;

    // Filtering and paging happen in the database.
    public async Task<IEnumerable<Exercise>> ListExercisesAsync(string? search, int? muscleGroupId, int limit, int offset)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QueryAsync<Exercise>($"""
            {ExerciseSelect}
            WHERE (@search::text IS NULL OR e.name ILIKE '%' || @search || '%')
              AND (@muscleGroupId::int IS NULL OR e.muscle_group_id = @muscleGroupId)
            ORDER BY e.name
            LIMIT @limit OFFSET @offset
            """, new { search, muscleGroupId, limit, offset });
    }

    public async Task<Exercise?> FindExerciseAsync(int id)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleOrDefaultAsync<Exercise>($"{ExerciseSelect} WHERE e.id = @id", new { id });
    }

    public async Task<int> CreateExerciseAsync(string name, string description, int muscleGroupId, decimal met)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.ExecuteScalarAsync<int>("""
            INSERT INTO exercises (name, description, muscle_group_id, met)
            VALUES (@name, @description, @muscleGroupId, @met) RETURNING id
            """, new { name, description, muscleGroupId, met });
    }

    public async Task<bool> UpdateExerciseAsync(int id, string name, string description, int muscleGroupId, decimal met)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.ExecuteAsync("""
            UPDATE exercises SET name = @name, description = @description, muscle_group_id = @muscleGroupId, met = @met
            WHERE id = @id
            """, new { id, name, description, muscleGroupId, met }) == 1;
    }

    public async Task<bool> DeleteExerciseAsync(int id)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.ExecuteAsync("DELETE FROM exercises WHERE id = @id", new { id }) == 1;
    }

    public async Task<IEnumerable<MuscleGroup>> ListMuscleGroupsAsync()
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QueryAsync<MuscleGroup>("SELECT id AS Id, name AS Name FROM muscle_groups ORDER BY name");
    }

    public async Task<MuscleGroup> CreateMuscleGroupAsync(string name)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleAsync<MuscleGroup>(
            "INSERT INTO muscle_groups (name) VALUES (@name) RETURNING id AS Id, name AS Name", new { name });
    }

    public async Task<MuscleGroup?> UpdateMuscleGroupAsync(int id, string name)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleOrDefaultAsync<MuscleGroup>(
            "UPDATE muscle_groups SET name = @name WHERE id = @id RETURNING id AS Id, name AS Name", new { id, name });
    }

    public async Task<bool> DeleteMuscleGroupAsync(int id)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.ExecuteAsync("DELETE FROM muscle_groups WHERE id = @id", new { id }) == 1;
    }
}

public static class PostgresErrors
{
    public static bool IsUniqueViolation(this PostgresException e) => e.SqlState == PostgresErrorCodes.UniqueViolation;
    public static bool IsForeignKeyViolation(this PostgresException e) => e.SqlState == PostgresErrorCodes.ForeignKeyViolation;
}
