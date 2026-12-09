-- Pragati AI offline-sync Postgres schema (compatible with Supabase & Render Postgres)

CREATE TABLE IF NOT EXISTS laptops (
  laptop_id    TEXT PRIMARY KEY,
  school       TEXT NOT NULL DEFAULT '',
  app_version  TEXT NOT NULL DEFAULT '',
  last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sync_events (
  id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  laptop_id      TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  local_event_id BIGINT NOT NULL,
  kind           TEXT NOT NULL CHECK (kind IN ('attempt', 'turn', 'rating', 'student_profile', 'session')),
  student_id     TEXT NOT NULL DEFAULT '',
  payload        JSONB NOT NULL,
  event_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  received_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (laptop_id, local_event_id)
);

CREATE INDEX IF NOT EXISTS ix_sync_events_laptop_time ON sync_events (laptop_id, event_at DESC);
CREATE INDEX IF NOT EXISTS ix_sync_events_kind_time   ON sync_events (kind, event_at DESC);
CREATE INDEX IF NOT EXISTS ix_sync_events_student     ON sync_events (student_id) WHERE student_id <> '';

-- Deny direct public/anon access when hosted on Supabase
ALTER TABLE laptops ENABLE ROW LEVEL SECURITY;
ALTER TABLE sync_events ENABLE ROW LEVEL SECURITY;

-- Quick summary view for the team dashboard
CREATE OR REPLACE VIEW pilot_summary AS
SELECT
  COUNT(DISTINCT laptop_id) AS active_laptops,
  COUNT(DISTINCT NULLIF(student_id, '')) AS active_students,
  COUNT(*) FILTER (WHERE kind = 'student_profile' AND payload->>'lang' = 'hi') AS hindi_students,
  COUNT(*) FILTER (WHERE kind = 'student_profile' AND payload->>'lang' = 'en') AS english_students,
  ROUND(COALESCE(SUM((payload->>'duration_s')::numeric) FILTER (WHERE kind = 'session' AND payload->>'action' = 'end'), 0) / 60.0, 1) AS total_minutes,
  COUNT(*) FILTER (WHERE kind = 'attempt') AS total_attempts,
  COUNT(*) FILTER (WHERE kind = 'attempt' AND (payload->>'passed')::boolean = true) AS passed_attempts,
  COUNT(*) FILTER (WHERE kind = 'turn') AS total_voice_turns,
  COUNT(*) FILTER (WHERE kind = 'turn' AND (payload->>'confused')::boolean = true) AS confused_turns,
  COUNT(*) FILTER (WHERE kind = 'rating') AS total_ratings
FROM sync_events;
