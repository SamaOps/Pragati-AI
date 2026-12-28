-- Pragati AI backend schema (Supabase / Render Postgres). Safe to run again on an existing database.
--
-- Only what the pilot needs: which school, which laptop, which children, how often they learn
-- and how far they got.
--
--   partners -< schools -< laptop_assignments >- laptops
--                  |                                 |
--                  +----------< students >-----------+
--                                  |
--                    learning_sessions, lesson_attempts
--
-- Never stored: what children said, recordings, typed text. Names only if the laptop's
-- pragya.config.json has "sync_student_names": true (otherwise students.name stays empty).

CREATE TABLE IF NOT EXISTS partners (
  ngo_id     TEXT PRIMARY KEY,                       -- e.g. SAM-130 (from sama-api udise-map)
  name       TEXT NOT NULL DEFAULT '',
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS schools (
  udise                TEXT PRIMARY KEY CHECK (udise ~ '^[0-9]{11}$'),
  sama_school_id       TEXT NOT NULL DEFAULT '',      -- e.g. SCH-1303
  name                 TEXT NOT NULL,
  school_type_id       SMALLINT,
  school_type          TEXT NOT NULL DEFAULT '',
  city                 TEXT NOT NULL DEFAULT '',
  district             TEXT NOT NULL DEFAULT '',
  district_code        TEXT NOT NULL DEFAULT '',
  state                TEXT NOT NULL DEFAULT '',
  zipcode              TEXT NOT NULL DEFAULT '',
  country              TEXT NOT NULL DEFAULT 'IN',
  ngo_id               TEXT REFERENCES partners(ngo_id),
  distribution_host_id TEXT NOT NULL DEFAULT '',
  status               TEXT NOT NULL DEFAULT 'ACTIVE',
  udise_fixed          BOOLEAN NOT NULL DEFAULT false, -- leading 0 restored on the laptop
  updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS laptops (
  laptop_id    TEXT PRIMARY KEY,                       -- random id made by Pragati on first start
  app_version  TEXT NOT NULL DEFAULT '',
  last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE laptops ADD COLUMN IF NOT EXISTS serial_number TEXT NOT NULL DEFAULT '';
ALTER TABLE laptops ADD COLUMN IF NOT EXISTS mac_address   TEXT NOT NULL DEFAULT '';
ALTER TABLE laptops ADD COLUMN IF NOT EXISTS manufacturer  TEXT NOT NULL DEFAULT '';
ALTER TABLE laptops ADD COLUMN IF NOT EXISTS model         TEXT NOT NULL DEFAULT '';
ALTER TABLE laptops ADD COLUMN IF NOT EXISTS ram_gb        REAL;
ALTER TABLE laptops ADD COLUMN IF NOT EXISTS update_status JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE laptops ADD COLUMN IF NOT EXISTS key_hash TEXT NOT NULL DEFAULT '';        -- SHA-256 of the laptop's own key
ALTER TABLE laptops ADD COLUMN IF NOT EXISTS key_ok   BOOLEAN NOT NULL DEFAULT false;  -- its last upload showed that key

CREATE TABLE IF NOT EXISTS laptop_assignments (
  id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  laptop_id   TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  udise       TEXT NOT NULL REFERENCES schools(udise),
  assigned_at TIMESTAMPTZ NOT NULL,
  ended_at    TIMESTAMPTZ,                             -- NULL = the laptop's current school
  assigned_by TEXT NOT NULL DEFAULT '',                -- installer | teacher | sync
  CHECK (ended_at IS NULL OR ended_at >= assigned_at)
);

CREATE TABLE IF NOT EXISTS students (
  laptop_id   TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  student_id  TEXT NOT NULL,                           -- random id made on the laptop
  udise       TEXT REFERENCES schools(udise),          -- NULL only until the laptop's registration arrives
  name        TEXT NOT NULL DEFAULT '',                -- empty unless sync_student_names is on
  avatar      TEXT NOT NULL DEFAULT '',                -- the picture the child chose
  cls         SMALLINT,
  lang        TEXT NOT NULL DEFAULT '',
  experience  TEXT NOT NULL DEFAULT '',                -- never | some | yes (used a laptop before?)
  archived    BOOLEAN NOT NULL DEFAULT false,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (laptop_id, student_id)
);
ALTER TABLE students ADD COLUMN IF NOT EXISTS name       TEXT NOT NULL DEFAULT '';
ALTER TABLE students ADD COLUMN IF NOT EXISTS avatar     TEXT NOT NULL DEFAULT '';
ALTER TABLE students ADD COLUMN IF NOT EXISTS archived   BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE students ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

-- One row per time a child used Pragati: picked their profile until they left (or the app closed).
CREATE TABLE IF NOT EXISTS learning_sessions (
  laptop_id   TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  session_id  BIGINT NOT NULL,                         -- id on the laptop
  student_id  TEXT NOT NULL,
  udise       TEXT REFERENCES schools(udise),
  started_at  TIMESTAMPTZ NOT NULL,
  ended_at    TIMESTAMPTZ NOT NULL,
  duration_s  INTEGER NOT NULL DEFAULT 0 CHECK (duration_s >= 0),
  PRIMARY KEY (laptop_id, session_id)
);

-- One row per finished lesson try.
CREATE TABLE IF NOT EXISTS lesson_attempts (
  laptop_id    TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  attempt_id   BIGINT NOT NULL,                        -- id on the laptop
  student_id   TEXT NOT NULL,
  udise        TEXT REFERENCES schools(udise),
  lesson_id    TEXT NOT NULL,                          -- e.g. l1_click; level = l1
  passed       BOOLEAN NOT NULL,
  stars        SMALLINT NOT NULL DEFAULT 0 CHECK (stars BETWEEN 0 AND 3),
  mistakes     SMALLINT NOT NULL DEFAULT 0,
  placed       BOOLEAN NOT NULL DEFAULT false,         -- marked done by the "I already know this" check
  attempted_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (laptop_id, attempt_id)
);

ALTER TABLE lesson_attempts ADD COLUMN IF NOT EXISTS wpm REAL;       -- typing lessons: words per minute
ALTER TABLE lesson_attempts ADD COLUMN IF NOT EXISTS accuracy REAL;  -- typing lessons: % correct
ALTER TABLE lesson_attempts ADD COLUMN IF NOT EXISTS helped BOOLEAN;  -- false: finished without any hint (independently)

-- The teacher's weekly check-in with the group on a laptop (concept note: a human mentor reviews weekly).
CREATE TABLE IF NOT EXISTS mentor_reviews (
  laptop_id   TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  review_id   BIGINT NOT NULL,
  udise       TEXT,
  students    INTEGER NOT NULL DEFAULT 0,
  note        TEXT,
  reviewed_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (laptop_id, review_id)
);

-- Computer Didi: badges, skill scores, help when stuck, confidence surveys, days.
CREATE TABLE IF NOT EXISTS student_badges (
  laptop_id  TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  student_id TEXT NOT NULL,
  badge_id   TEXT NOT NULL,                              -- first_words, streak_3, typing_10, ...
  earned_at  TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (laptop_id, student_id, badge_id)
);
-- One typing practice (Typing gym, typing lesson, warm-up): what the child really typed.
CREATE TABLE IF NOT EXISTS typing_sessions (
  laptop_id      TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  session_id     BIGINT NOT NULL,                        -- id on the laptop
  student_id     TEXT NOT NULL,
  source         TEXT NOT NULL,                          -- gym, lesson, warmup
  level          TEXT,
  active_seconds INTEGER NOT NULL,                       -- only the time spent typing
  lines          INTEGER NOT NULL,
  chars          INTEGER NOT NULL,
  errors         INTEGER NOT NULL,
  wpm            REAL,                                   -- correct characters / 5 per minute
  accuracy       REAL,                                   -- % of typed characters that were right
  best_wpm       REAL,
  tricky_keys    JSONB,
  typed_at       TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (laptop_id, session_id)
);
CREATE INDEX IF NOT EXISTS ix_typing_sessions_student ON typing_sessions (laptop_id, student_id, typed_at);
CREATE TABLE IF NOT EXISTS skill_scores (
  laptop_id  TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  score_id   BIGINT NOT NULL,                            -- id on the laptop
  student_id TEXT NOT NULL,
  skill      TEXT NOT NULL,                              -- typing, game:balloons, ...
  metric     TEXT NOT NULL,                              -- wpm, accuracy, seconds
  value      REAL NOT NULL,
  lesson_id  TEXT,
  scored_at  TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (laptop_id, score_id)
);
CREATE TABLE IF NOT EXISTS help_events (
  laptop_id  TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  help_id    BIGINT NOT NULL,
  student_id TEXT NOT NULL,
  lesson_id  TEXT,
  step       INTEGER NOT NULL DEFAULT 0,
  kind       TEXT NOT NULL,                              -- hint, together, mentor (stuck a long time)
  level      SMALLINT NOT NULL DEFAULT 0,
  seconds    INTEGER NOT NULL DEFAULT 0,
  happened_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (laptop_id, help_id)
);
CREATE TABLE IF NOT EXISTS confidence_surveys (
  laptop_id  TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  student_id TEXT NOT NULL,
  wave       TEXT NOT NULL CHECK (wave IN ('start', 'week4', 'week8')),
  answers    JSONB NOT NULL,                             -- {"laptop": 1-3, "typing": 1-3, "try": 1-3}
  score      REAL,                                       -- average, 1 (not sure) .. 3 (confident)
  answered_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (laptop_id, student_id, wave)
);
CREATE TABLE IF NOT EXISTS day_plans (
  laptop_id  TEXT NOT NULL REFERENCES laptops(laptop_id) ON DELETE CASCADE,
  student_id TEXT NOT NULL,
  day        DATE NOT NULL,
  lessons    SMALLINT NOT NULL DEFAULT 0,
  warmup     TEXT,
  goal_next  TEXT,                                       -- the goal didi gave for the next day
  closed_at  TIMESTAMPTZ,
  PRIMARY KEY (laptop_id, student_id, day)
);
ALTER TABLE day_plans ADD COLUMN IF NOT EXISTS target    JSONB;        -- the target fixed for this day (lesson ids and titles)
ALTER TABLE day_plans ADD COLUMN IF NOT EXISTS locked_at TIMESTAMPTZ;

-- Records that could not be saved, as they came (text: they may be broken). The laptop has marked them as sent.
CREATE TABLE IF NOT EXISTS rejected_events (
  laptop_id      TEXT NOT NULL,
  local_event_id TEXT NOT NULL,
  kind           TEXT NOT NULL DEFAULT '',
  payload        TEXT NOT NULL DEFAULT '',
  created_at     TEXT NOT NULL DEFAULT '',
  reason         TEXT NOT NULL DEFAULT '',
  received_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (laptop_id, local_event_id)
);

-- Which uploads were already applied, so a laptop that sends the same batch twice changes nothing.
CREATE TABLE IF NOT EXISTS received_events (
  laptop_id      TEXT NOT NULL,
  local_event_id BIGINT NOT NULL,
  received_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (laptop_id, local_event_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_assignment_active ON laptop_assignments (laptop_id) WHERE ended_at IS NULL;
CREATE INDEX IF NOT EXISTS ix_assignment_udise        ON laptop_assignments (udise);
CREATE INDEX IF NOT EXISTS ix_schools_ngo             ON schools (ngo_id);
CREATE INDEX IF NOT EXISTS ix_laptops_serial          ON laptops (serial_number) WHERE serial_number <> '';
CREATE INDEX IF NOT EXISTS ix_students_udise          ON students (udise);
CREATE INDEX IF NOT EXISTS ix_sessions_student        ON learning_sessions (laptop_id, student_id);
CREATE INDEX IF NOT EXISTS ix_sessions_udise_time     ON learning_sessions (udise, started_at);
CREATE INDEX IF NOT EXISTS ix_attempts_student        ON lesson_attempts (laptop_id, student_id, lesson_id);
CREATE INDEX IF NOT EXISTS ix_attempts_udise          ON lesson_attempts (udise);

-- Deny direct public/anon access when hosted on Supabase
-- Didi learns: questions the answer bank could not answer (no name, no student id), grouped by key,
-- and the answers the team approved, which every laptop downloads.
CREATE TABLE IF NOT EXISTS didi_questions (
  key          TEXT PRIMARY KEY,
  question     TEXT NOT NULL,
  lang         TEXT NOT NULL DEFAULT 'hi',
  variants     JSONB NOT NULL DEFAULT '[]'::jsonb,
  asked        INTEGER NOT NULL DEFAULT 1,
  laptops      JSONB NOT NULL DEFAULT '[]'::jsonb,
  classes      JSONB NOT NULL DEFAULT '{}'::jsonb,
  last_source  TEXT NOT NULL DEFAULT '',
  ai_answer    TEXT NOT NULL DEFAULT '',
  status       TEXT NOT NULL DEFAULT 'new',  -- new | answered | ignored
  first_seen   TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_seen    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS didi_answers (
  id          BIGSERIAL PRIMARY KEY,
  key         TEXT NOT NULL UNIQUE,
  questions   JSONB NOT NULL DEFAULT '[]'::jsonb,
  answer_hi   TEXT NOT NULL DEFAULT '',
  answer_en   TEXT NOT NULL DEFAULT '',
  status      TEXT NOT NULL DEFAULT 'approved',  -- approved | removed
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE partners           ENABLE ROW LEVEL SECURITY;
ALTER TABLE didi_questions     ENABLE ROW LEVEL SECURITY;
ALTER TABLE didi_answers       ENABLE ROW LEVEL SECURITY;
ALTER TABLE schools            ENABLE ROW LEVEL SECURITY;
ALTER TABLE laptops            ENABLE ROW LEVEL SECURITY;
ALTER TABLE laptop_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE students           ENABLE ROW LEVEL SECURITY;
ALTER TABLE learning_sessions  ENABLE ROW LEVEL SECURITY;
ALTER TABLE lesson_attempts    ENABLE ROW LEVEL SECURITY;
ALTER TABLE received_events    ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------- one-time move of the old event log
-- Earlier versions kept every upload as JSON in sync_events. Copy what matters into the tables above;
-- the old table can then be dropped by hand once checked:  DROP TABLE sync_events CASCADE;
DO $$
BEGIN
  IF to_regclass('public.sync_events') IS NOT NULL THEN
    INSERT INTO received_events (laptop_id, local_event_id)
      SELECT laptop_id, local_event_id FROM sync_events ON CONFLICT DO NOTHING;
    INSERT INTO students (laptop_id, student_id, cls, lang, experience, created_at)
      SELECT DISTINCT ON (laptop_id, student_id) laptop_id, student_id,
             NULLIF(payload->>'cls', '')::smallint, COALESCE(payload->>'lang', ''),
             COALESCE(payload->>'experience', ''), event_at
      FROM sync_events WHERE kind = 'student_profile' AND student_id <> ''
      ORDER BY laptop_id, student_id, event_at
      ON CONFLICT DO NOTHING;
    INSERT INTO lesson_attempts (laptop_id, attempt_id, student_id, lesson_id, passed, stars, attempted_at)
      SELECT laptop_id, -local_event_id, student_id, payload->>'lesson_id',   -- negative: replaced by the laptop's history
             COALESCE((payload->>'passed')::boolean, false),
             LEAST(3, GREATEST(0, COALESCE((payload->>'stars')::int, 0))), event_at
      FROM sync_events WHERE kind = 'attempt' AND student_id <> '' AND COALESCE(payload->>'lesson_id', '') <> ''
      ON CONFLICT DO NOTHING;
    INSERT INTO learning_sessions (laptop_id, session_id, student_id, started_at, ended_at, duration_s)
      SELECT laptop_id, (payload->>'session_id')::bigint, student_id,
             event_at - make_interval(secs => COALESCE((payload->>'duration_s')::int, 0)), event_at,
             COALESCE((payload->>'duration_s')::int, 0)
      FROM sync_events
      WHERE kind = 'session' AND payload->>'action' = 'end' AND student_id <> '' AND payload ? 'session_id'
      ON CONFLICT DO NOTHING;

    -- Newer laptops sent full sessions (started_at, ended_at) and tagged everything with the school's UDISE,
    -- but the old server kept only the school's name. Rebuild what it can; the laptops then resend their
    -- whole history once (with the full school details) and fill in the rest.
    INSERT INTO learning_sessions (laptop_id, session_id, student_id, started_at, ended_at, duration_s)
      SELECT laptop_id, (payload->>'session_id')::bigint, student_id, (payload->>'started_at')::timestamptz,
             COALESCE(NULLIF(payload->>'ended_at', '')::timestamptz, event_at),
             GREATEST(0, COALESCE((payload->>'duration_s')::int, 0))
      FROM sync_events
      WHERE kind = 'session' AND student_id <> '' AND payload->>'session_id' ~ '^[0-9]+$'
        AND payload->>'started_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9:.]+([+-][0-9:]+|Z)?$'
        AND COALESCE(payload->>'ended_at', '') ~ '^$|^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9:.]+([+-][0-9:]+|Z)?$'
        AND COALESCE(payload->>'duration_s', '0') ~ '^[0-9]+$'
      ON CONFLICT DO NOTHING;

    -- Schools from the UDISE the laptops sent. The old server kept only the name of each laptop's school
    -- at its last upload, so that name goes only to the UDISE of the laptop's latest upload; other
    -- schools show "UDISE ..." until the laptop resends their details.
    INSERT INTO schools (udise, name)
      SELECT DISTINCT payload->>'udise', 'UDISE ' || (payload->>'udise')
      FROM sync_events WHERE payload->>'udise' ~ '^[0-9]{11}$'
    ON CONFLICT (udise) DO NOTHING;
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'laptops' AND column_name = 'school') THEN
      EXECUTE $q$
        UPDATE schools s SET name = l.school
        FROM (SELECT DISTINCT ON (laptop_id) laptop_id, payload->>'udise' AS udise
              FROM sync_events WHERE payload->>'udise' ~ '^[0-9]{11}$'
              ORDER BY laptop_id, (CASE WHEN COALESCE(payload->>'ended_at', payload->>'at', '') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9:.]+([+-][0-9:]+|Z)?$' THEN COALESCE(payload->>'ended_at', payload->>'at')::timestamptz ELSE event_at END) DESC, local_event_id DESC) last
        JOIN laptops l ON l.laptop_id = last.laptop_id
        WHERE s.udise = last.udise AND s.name LIKE 'UDISE %' AND COALESCE(l.school, '') <> '' $q$;
    END IF;

    -- A laptop with no school yet: the school of its most recent activity (when it happened, not when sent).
    INSERT INTO laptop_assignments (laptop_id, udise, assigned_at, assigned_by)
      SELECT DISTINCT ON (e.laptop_id) e.laptop_id, e.payload->>'udise',
             (SELECT MIN(x.event_at) FROM sync_events x WHERE x.laptop_id = e.laptop_id), 'sync'
      FROM sync_events e
      WHERE e.payload->>'udise' ~ '^[0-9]{11}$'
        AND NOT EXISTS (SELECT 1 FROM laptop_assignments a WHERE a.laptop_id = e.laptop_id)
      ORDER BY e.laptop_id, (CASE WHEN COALESCE(e.payload->>'ended_at', e.payload->>'at', '') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9:.]+([+-][0-9:]+|Z)?$' THEN COALESCE(e.payload->>'ended_at', e.payload->>'at')::timestamptz ELSE e.event_at END) DESC, e.local_event_id DESC;

    -- Each child's school and picture, from their latest profile.
    UPDATE students st SET udise = COALESCE(st.udise, p.udise),
                           avatar = CASE WHEN st.avatar = '' THEN p.avatar ELSE st.avatar END,
                           name = CASE WHEN st.name = '' THEN p.name ELSE st.name END
    FROM (SELECT DISTINCT ON (laptop_id, student_id) laptop_id, student_id,
                 (SELECT s.udise FROM schools s WHERE s.udise = payload->>'udise') AS udise,
                 LEFT(COALESCE(payload->>'avatar', ''), 16) AS avatar, LEFT(COALESCE(payload->>'name', ''), 30) AS name
          FROM sync_events WHERE kind = 'student_profile' AND student_id <> ''
          ORDER BY laptop_id, student_id, event_at DESC) p
    WHERE p.laptop_id = st.laptop_id AND p.student_id = st.student_id;
  END IF;
END $$;

-- Tag rows that arrived before their school was known with the laptop's first school.
UPDATE students st SET udise = a.udise FROM laptop_assignments a
  WHERE st.udise IS NULL AND a.laptop_id = st.laptop_id
    AND a.assigned_at = (SELECT MIN(assigned_at) FROM laptop_assignments x WHERE x.laptop_id = st.laptop_id);
UPDATE learning_sessions se SET udise = st.udise FROM students st
  WHERE se.udise IS NULL AND st.udise IS NOT NULL AND st.laptop_id = se.laptop_id AND st.student_id = se.student_id;
UPDATE lesson_attempts la SET udise = st.udise FROM students st
  WHERE la.udise IS NULL AND st.udise IS NOT NULL AND st.laptop_id = la.laptop_id AND st.student_id = la.student_id;

-- ---------------------------------------------------------------- reports
DROP VIEW IF EXISTS pilot_summary, school_summary, student_summary, student_progress,
                    laptop_directory, event_schools, daily_student_usage, daily_school_usage CASCADE;

-- Each child x lesson: tries, done or not, best stars, when first done.
CREATE VIEW student_progress AS
SELECT a.laptop_id, a.student_id, a.lesson_id, split_part(a.lesson_id, '_', 1) AS level,
       COUNT(*) AS attempts, bool_or(a.passed) AS done, bool_and(a.placed) AS placed,
       MAX(a.stars) FILTER (WHERE a.passed) AS best_stars, MIN(a.attempted_at) AS first_try_at,
       MIN(a.attempted_at) FILTER (WHERE a.passed) AS done_at
FROM lesson_attempts a
GROUP BY a.laptop_id, a.student_id, a.lesson_id;

-- Each child: school, avatar, how often they used Pragati, how far they got.
CREATE VIEW student_summary AS
SELECT st.laptop_id, st.student_id, st.udise, sc.name AS school, NULLIF(st.name, '') AS name, st.avatar,
       st.cls, st.lang, st.experience, st.created_at,
       COALESCE(se.sessions, 0) AS sessions, COALESCE(se.minutes, 0) AS minutes, se.last_session_at,
       COALESCE(pr.lessons_done, 0) AS lessons_done, COALESCE(pr.lessons_placed, 0) AS lessons_already_known,
       COALESCE(pr.stars, 0) AS stars, COALESCE(pr.attempts, 0) AS attempts
FROM students st
LEFT JOIN schools sc ON sc.udise = st.udise
LEFT JOIN (SELECT laptop_id, student_id, COUNT(*) AS sessions, ROUND(SUM(duration_s) / 60.0, 1) AS minutes,
                  MAX(started_at) AS last_session_at
           FROM learning_sessions GROUP BY laptop_id, student_id) se
       ON se.laptop_id = st.laptop_id AND se.student_id = st.student_id
LEFT JOIN (SELECT laptop_id, student_id,
                  COUNT(*) FILTER (WHERE done AND NOT placed) AS lessons_done,
                  COUNT(*) FILTER (WHERE placed) AS lessons_placed,
                  SUM(COALESCE(best_stars, 0)) AS stars, SUM(attempts) AS attempts
           FROM student_progress GROUP BY laptop_id, student_id) pr
       ON pr.laptop_id = st.laptop_id AND pr.student_id = st.student_id
WHERE NOT st.archived;

-- Day by day (India time), per child: how many times they used Pragati, minutes, lessons.
CREATE VIEW daily_student_usage AS
WITH s AS (
  SELECT laptop_id, student_id, udise, (started_at AT TIME ZONE 'Asia/Kolkata')::date AS day,
         COUNT(*) AS sessions, ROUND(SUM(duration_s) / 60.0, 1) AS minutes
  FROM learning_sessions GROUP BY 1, 2, 3, 4
), a AS (
  SELECT laptop_id, student_id, udise, (attempted_at AT TIME ZONE 'Asia/Kolkata')::date AS day,
         SUM(tries) AS attempts, COUNT(*) FILTER (WHERE passed AND NOT placed) AS lessons_passed,
         COALESCE(SUM(best_stars), 0) AS stars
  FROM (SELECT laptop_id, student_id, udise, attempted_at, lesson_id, COUNT(*) OVER w AS tries,
               bool_or(passed) OVER w AS passed, bool_and(placed) OVER w AS placed,
               MAX(stars) FILTER (WHERE passed) OVER w AS best_stars,
               ROW_NUMBER() OVER (PARTITION BY laptop_id, student_id, lesson_id,
                                  (attempted_at AT TIME ZONE 'Asia/Kolkata')::date ORDER BY attempted_at) AS n
        FROM lesson_attempts
        WINDOW w AS (PARTITION BY laptop_id, student_id, lesson_id, (attempted_at AT TIME ZONE 'Asia/Kolkata')::date)) x
  WHERE n = 1   -- one row per child x lesson x day: a lesson passed twice in a day gives its best stars once
  GROUP BY 1, 2, 3, 4
)
SELECT COALESCE(s.day, a.day) AS day, COALESCE(s.udise, a.udise) AS udise,
       COALESCE(s.laptop_id, a.laptop_id) AS laptop_id, COALESCE(s.student_id, a.student_id) AS student_id,
       COALESCE(s.sessions, 0) AS sessions, COALESCE(s.minutes, 0) AS minutes,
       COALESCE(a.attempts, 0) AS attempts, COALESCE(a.lessons_passed, 0) AS lessons_passed,
       COALESCE(a.stars, 0) AS stars
FROM s FULL JOIN a ON a.laptop_id = s.laptop_id AND a.student_id = s.student_id AND a.day = s.day;

-- Day by day, per school.
CREATE VIEW daily_school_usage AS
SELECT d.day, d.udise, sc.name AS school, COUNT(DISTINCT d.laptop_id) AS laptops_used,
       COUNT(DISTINCT (d.laptop_id, d.student_id)) AS students_active, SUM(d.sessions) AS sessions,
       SUM(d.minutes) AS minutes, SUM(d.attempts) AS attempts, SUM(d.lessons_passed) AS lessons_passed
FROM daily_student_usage d LEFT JOIN schools sc ON sc.udise = d.udise
GROUP BY d.day, d.udise, sc.name;

-- Each school: laptops, children, use and progress.
CREATE VIEW school_summary AS
SELECT s.udise, s.sama_school_id, s.name AS school, s.district, s.state, p.name AS partner_name,
       (SELECT COUNT(*) FROM laptop_assignments a WHERE a.udise = s.udise AND a.ended_at IS NULL) AS laptops_now,
       COUNT(ss.student_id) AS students,
       COUNT(ss.student_id) FILTER (WHERE ss.last_session_at > now() - interval '7 days') AS active_last_7_days,
       COALESCE(SUM(ss.sessions), 0) AS sessions,
       COALESCE(SUM(ss.minutes), 0) AS minutes,
       COALESCE(SUM(ss.lessons_done), 0) AS lessons_done,
       ROUND(AVG(ss.lessons_done), 1) AS avg_lessons_per_student,
       MAX(ss.last_session_at) AS last_activity_at
FROM schools s
LEFT JOIN partners p ON p.ngo_id = s.ngo_id
LEFT JOIN student_summary ss ON ss.udise = s.udise
GROUP BY s.udise, s.sama_school_id, s.name, s.district, s.state, p.name;

-- Laptops with their current school
CREATE VIEW laptop_directory AS
SELECT l.laptop_id, l.serial_number, l.mac_address, l.manufacturer, l.model, l.ram_gb, l.app_version,
       l.update_status, l.last_seen_at, l.key_ok AS own_key, s.udise, s.name AS school, s.district, s.state, p.name AS partner_name, a.assigned_at
FROM laptops l
LEFT JOIN laptop_assignments a ON a.laptop_id = l.laptop_id AND a.ended_at IS NULL
LEFT JOIN schools s ON s.udise = a.udise
LEFT JOIN partners p ON p.ngo_id = s.ngo_id;

-- Whole pilot
CREATE VIEW pilot_summary AS
SELECT
  (SELECT COUNT(*) FROM schools s WHERE EXISTS (SELECT 1 FROM laptop_assignments a WHERE a.udise = s.udise)) AS schools,
  (SELECT COUNT(*) FROM laptops) AS laptops,
  (SELECT COUNT(*) FROM students WHERE NOT archived) AS students,
  (SELECT COUNT(DISTINCT (laptop_id, student_id)) FROM learning_sessions WHERE started_at > now() - interval '7 days') AS active_last_7_days,
  (SELECT COUNT(*) FROM learning_sessions) AS sessions,
  (SELECT ROUND(COALESCE(SUM(duration_s), 0) / 60.0, 1) FROM learning_sessions) AS minutes,
  (SELECT COUNT(*) FROM student_progress WHERE done AND NOT placed) AS lessons_done;

-- ---------------------------------------------------------------- closed to Supabase's public API
-- Only this server reads the database (as the owner, which these rules do not limit). Supabase also opens every table
-- and view to its public "anon" key unless told not to; views ignore row security unless security_invoker is on.
-- If this database user may not change something here, the server still starts and says so in its log.
DO $$
DECLARE t TEXT; r TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['mentor_reviews', 'student_badges', 'typing_sessions', 'skill_scores', 'help_events',
                           'confidence_surveys', 'day_plans', 'rejected_events'] LOOP
    BEGIN
      EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXCEPTION WHEN insufficient_privilege THEN RAISE WARNING 'row security not set on %', t;
    END;
  END LOOP;
  FOREACH t IN ARRAY ARRAY['student_progress', 'student_summary', 'daily_student_usage', 'daily_school_usage',
                           'school_summary', 'laptop_directory', 'pilot_summary'] LOOP
    IF current_setting('server_version_num')::int >= 150000 THEN
      EXECUTE format('ALTER VIEW %I SET (security_invoker = true)', t);
    END IF;
    FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
        EXECUTE format('REVOKE ALL ON %I FROM %I', t, r);
      END IF;
    END LOOP;
  END LOOP;
END $$;
