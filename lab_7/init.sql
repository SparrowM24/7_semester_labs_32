CREATE TABLE IF NOT EXISTS counters (
    name  TEXT PRIMARY KEY,
    value INTEGER NOT NULL DEFAULT 0
);
INSERT INTO counters (name, value) VALUES ('visits', 0) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS job_runs (
    slot        BIGINT UNIQUE NOT NULL,
    instance_id TEXT NOT NULL,
    started_at  TIMESTAMP NOT NULL DEFAULT now()
);
