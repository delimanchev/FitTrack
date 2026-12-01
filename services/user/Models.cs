namespace FitTrack.UserService;

public record RegisterRequest(string? Email, string? Password, string? DisplayName);
public record LoginRequest(string? Email, string? Password);
public record TokenResponse(string AccessToken, string TokenType, int ExpiresIn, UserProfile User);

public record UserProfile(Guid Id, string Email, string DisplayName, int? HeightCm, DateOnly? BirthDate, string Role, DateTime CreatedAt);

// PUT replaces every editable field. PATCH changes only the fields that are not null.
public record ProfileUpdate(string? DisplayName, int? HeightCm, DateOnly? BirthDate);

public record Preferences(string Units, string Language, bool ReminderEmails)
{
    public static readonly Preferences Default = new("metric", "sl", true);
}

public record Overview(Guid UserId, string DisplayName, DateOnly Date, int MealsToday);
public record InternalUser(Guid Id);

// Database row with the password hash, never returned to clients.
public class UserRow
{
    public Guid Id { get; init; }
    public string Email { get; init; } = "";
    public string PasswordHash { get; init; } = "";
    public string DisplayName { get; init; } = "";
    public int? HeightCm { get; init; }
    public DateOnly? BirthDate { get; init; }
    public string Role { get; init; } = "";
    public DateTime CreatedAt { get; init; }

    public UserProfile ToProfile() => new(Id, Email, DisplayName, HeightCm, BirthDate, Role, CreatedAt);
}
