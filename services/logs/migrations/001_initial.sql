CREATE TABLE logs (
    id             bigserial PRIMARY KEY,
    logged_at      timestamptz NOT NULL,
    type           text NOT NULL CHECK (type IN ('INFO', 'WARN', 'ERROR')),
    url            text NOT NULL,
    correlation_id text NOT NULL,
    application    text NOT NULL,
    message        text NOT NULL
);

CREATE INDEX logs_logged_at_idx ON logs (logged_at);
