namespace FitTrack.WorkoutService;

// PUT replaces name, plannedFor and notes. PATCH changes only the fields that are given;
// "completed": true completes the workout.
public record WorkoutInput(string? Name, DateOnly? PlannedFor, string? Notes);
public record WorkoutPatch(string? Name, DateOnly? PlannedFor, string? Notes, bool? Completed);
public record ItemInput(int? ExerciseId, int? Sets, int? Reps, decimal? LoadKg);

public record WorkoutSummary(int Id, string Name, DateOnly? PlannedFor, string Notes, DateTime? CompletedAt, decimal? WeightKg, int ExerciseCount);
public record WorkoutItem(int Id, int ExerciseId, string ExerciseName, int Sets, int Reps, decimal? LoadKg);
public record WorkoutDetail(int Id, string Name, DateOnly? PlannedFor, string Notes, DateTime? CompletedAt, decimal? WeightKg, IEnumerable<WorkoutItem> Exercises);
public record CompletedWorkout(int Id, string Name, DateTime CompletedAt);

public record ServiceTokens(string WorkoutToExercise, string WorkoutToProgress, string GoalsToWorkout);

public class WorkoutRow
{
    public int Id { get; init; }
    public string UserId { get; init; } = "";
    public string Name { get; init; } = "";
    public DateOnly? PlannedFor { get; init; }
    public string Notes { get; init; } = "";
    public DateTime? CompletedAt { get; init; }
    public decimal? WeightKg { get; init; }
}
