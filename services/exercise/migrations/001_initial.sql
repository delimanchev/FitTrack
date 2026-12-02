CREATE TABLE muscle_groups (
    id   serial PRIMARY KEY,
    name text NOT NULL UNIQUE
);

-- ON DELETE RESTRICT: a muscle group that an exercise still uses cannot be deleted (409).
CREATE TABLE exercises (
    id              serial PRIMARY KEY,
    name            text NOT NULL UNIQUE,
    description     text NOT NULL DEFAULT '',
    muscle_group_id integer NOT NULL REFERENCES muscle_groups (id) ON DELETE RESTRICT,
    met             numeric(4, 1) NOT NULL CHECK (met > 0 AND met <= 25),
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX exercises_muscle_group_idx ON exercises (muscle_group_id);
