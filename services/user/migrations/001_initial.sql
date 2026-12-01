CREATE TABLE users (
    id            uuid PRIMARY KEY,
    email         text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    display_name  text NOT NULL,
    height_cm     integer CHECK (height_cm BETWEEN 50 AND 260),
    birth_date    date,
    role          text NOT NULL DEFAULT 'USER' CHECK (role IN ('USER', 'ADMIN')),
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- One row per user. A missing row means the default preferences.
CREATE TABLE user_preferences (
    user_id         uuid PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    units           text NOT NULL CHECK (units IN ('metric', 'imperial')),
    language        text NOT NULL CHECK (language IN ('sl', 'en')),
    reminder_emails boolean NOT NULL
);
