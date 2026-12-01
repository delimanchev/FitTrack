namespace FitTrack.ExerciseService;

public record MuscleGroup(int Id, string Name);
public record MuscleGroupInput(string? Name);

public record Exercise(int Id, string Name, string Description, int MuscleGroupId, string MuscleGroupName, decimal Met);
public record ExerciseInput(string? Name, string? Description, int? MuscleGroupId, decimal? Met);

public record EnergyEstimate(int ExerciseId, int Minutes, decimal Met, decimal WeightKg, string MeasuredAt, decimal Kcal);

// Shape of the internal answer for Workout.
public record InternalExercise(int Id, string Name, decimal Met, int MuscleGroupId);

public record ServiceTokens(string ExerciseToProgress, string WorkoutToExercise);
