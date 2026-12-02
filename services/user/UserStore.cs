using Dapper;
using Npgsql;

namespace FitTrack.UserService;

public class UserStore(NpgsqlDataSource db)
{
    private const string Columns = "id, email, password_hash, display_name, height_cm, birth_date, role, created_at";

    public static string NormalizeEmail(string email) => email.Trim().ToLowerInvariant();

    public async Task<UserRow?> FindByIdAsync(Guid id)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleOrDefaultAsync<UserRow>($"SELECT {Columns} FROM users WHERE id = @id", new { id });
    }

    public async Task<UserRow?> FindByEmailAsync(string email)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleOrDefaultAsync<UserRow>(
            $"SELECT {Columns} FROM users WHERE email = @email", new { email = NormalizeEmail(email) });
    }

    // Returns null when the e-mail address is already registered.
    public async Task<UserRow?> CreateAsync(string email, string passwordHash, string displayName, string role)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleOrDefaultAsync<UserRow>($"""
            INSERT INTO users (id, email, password_hash, display_name, role)
            VALUES (@id, @email, @passwordHash, @displayName, @role)
            ON CONFLICT (email) DO NOTHING
            RETURNING {Columns}
            """,
            new { id = Guid.NewGuid(), email = NormalizeEmail(email), passwordHash, displayName, role });
    }

    public async Task<UserRow?> UpdateProfileAsync(Guid id, string displayName, int? heightCm, DateOnly? birthDate)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleOrDefaultAsync<UserRow>($"""
            UPDATE users SET display_name = @displayName, height_cm = @heightCm, birth_date = @birthDate
            WHERE id = @id
            RETURNING {Columns}
            """, new { id, displayName, heightCm, birthDate });
    }

    // Deleting the row also removes preferences (ON DELETE CASCADE) and blocks new logins.
    public async Task<bool> DeleteAsync(Guid id)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.ExecuteAsync("DELETE FROM users WHERE id = @id", new { id }) == 1;
    }

    public async Task<Preferences> GetPreferencesAsync(Guid userId)
    {
        await using var connection = await db.OpenConnectionAsync();
        return await connection.QuerySingleOrDefaultAsync<Preferences>(
            "SELECT units, language, reminder_emails AS ReminderEmails FROM user_preferences WHERE user_id = @userId", new { userId })
            ?? Preferences.Default;
    }

    public async Task<Preferences> SavePreferencesAsync(Guid userId, Preferences preferences)
    {
        await using var connection = await db.OpenConnectionAsync();
        await connection.ExecuteAsync("""
            INSERT INTO user_preferences (user_id, units, language, reminder_emails)
            VALUES (@userId, @Units, @Language, @ReminderEmails)
            ON CONFLICT (user_id) DO UPDATE
            SET units = excluded.units, language = excluded.language, reminder_emails = excluded.reminder_emails
            """, new { userId, preferences.Units, preferences.Language, preferences.ReminderEmails });
        return preferences;
    }

    public async Task ResetPreferencesAsync(Guid userId)
    {
        await using var connection = await db.OpenConnectionAsync();
        await connection.ExecuteAsync("DELETE FROM user_preferences WHERE user_id = @userId", new { userId });
    }
}
