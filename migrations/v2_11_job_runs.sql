-- v2.11 — Günlük işlerin son koştuğu gün (bülten günde tam bir kez gitsin)
CREATE TABLE IF NOT EXISTS job_runs (
    name        VARCHAR(64) PRIMARY KEY,
    last_run_on DATE NOT NULL
);
