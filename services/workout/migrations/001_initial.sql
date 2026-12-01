CREATE TABLE workouts (
    id           serial PRIMARY KEY,
    user_id      text NOT NULL,
    name         text NOT NULL,
    planned_for  date,
    notes        text NOT NULL DEFAULT '',
    completed_at timestamptz,
    -- Latest weight from Progress at completion. NULL when there was no measurement.
    weight_kg    numeric(5, 1),
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX workouts_user_idx ON workouts (user_id, created_at DESC);
CREATE INDEX workouts_completed_idx ON workouts (user_id, completed_at) WHERE completed_at IS NOT NULL;

-- exercise_id points into the Exercise Service. The name is copied when the item is saved.
CREATE TABLE workout_exercises (
    id            serial PRIMARY KEY,
    workout_id    integer NOT NULL REFERENCES workouts (id) ON DELETE CASCADE,
    exercise_id   integer NOT NULL,
    exercise_name text NOT NULL,
    sets          integer NOT NULL CHECK (sets BETWEEN 1 AND 100),
    reps          integer NOT NULL CHECK (reps BETWEEN 1 AND 1000),
    load_kg       numeric(6, 1) CHECK (load_kg >= 0)
);

CREATE INDEX workout_exercises_workout_idx ON workout_exercises (workout_id);
