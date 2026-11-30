-- 001_init: multi-user core schema for the Jarvis agent (startup version).
-- Run once per database:  python scripts/migrate.py
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;  -- gen_random_uuid()

CREATE TABLE IF NOT EXISTS schema_migrations (
    version    TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per customer.
CREATE TABLE IF NOT EXISTS users (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone       TEXT UNIQUE NOT NULL,              -- E.164, also their WhatsApp id
    name        TEXT,
    language    TEXT NOT NULL DEFAULT 'en-IN',     -- en-IN, te-IN, hi-IN
    timezone    TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    plan        TEXT NOT NULL DEFAULT 'free',      -- free | pro
    agent_number TEXT,                             -- Vobiz number their calls forward to
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- People in each user's life (callers, clients, family).
CREATE TABLE IF NOT EXISTS contacts (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    phone       TEXT,
    relation    TEXT,                              -- client, family, vendor...
    vip         BOOLEAN NOT NULL DEFAULT false,    -- always ring through
    notes       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, phone)
);

-- Long-term memory: one fact per row, with time validity so new facts supersede old ones.
CREATE TABLE IF NOT EXISTS facts (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    content     TEXT NOT NULL,
    category    TEXT,                              -- preference, person, routine, work...
    embedding   vector(768),                       -- Gemini embedding, 768 dims
    source      TEXT,                              -- call, whatsapp, manual
    valid_from  TIMESTAMPTZ NOT NULL DEFAULT now(),
    valid_to    TIMESTAMPTZ,                       -- NULL = still true
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS facts_user_idx ON facts (user_id) WHERE valid_to IS NULL;
CREATE INDEX IF NOT EXISTS facts_embedding_idx ON facts USING hnsw (embedding vector_cosine_ops);

-- Short-term memory: what happened in each conversation (call, chat).
CREATE TABLE IF NOT EXISTS episodes (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel     TEXT NOT NULL,                     -- call | whatsapp | app
    summary     TEXT,
    transcript  TEXT,
    embedding   vector(768),
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at    TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS episodes_user_idx ON episodes (user_id, started_at DESC);

-- Follow-ups the agent chases ("send the quote to Ravi by Friday").
CREATE TABLE IF NOT EXISTS promises (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    contact_id  UUID REFERENCES contacts(id) ON DELETE SET NULL,
    what        TEXT NOT NULL,
    due_at      TIMESTAMPTZ,
    status      TEXT NOT NULL DEFAULT 'open',      -- open | done | dropped
    last_nudged_at TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS promises_open_idx ON promises (due_at) WHERE status = 'open';

-- Recurring routines (morning brief, study, workout).
CREATE TABLE IF NOT EXISTS routines (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,                     -- brief | reminder
    title       TEXT NOT NULL,
    rrule       TEXT NOT NULL,                     -- iCal RRULE, e.g. FREQ=DAILY;BYHOUR=7;BYMINUTE=0
    channel     TEXT NOT NULL DEFAULT 'whatsapp',  -- whatsapp | call
    active      BOOLEAN NOT NULL DEFAULT true,
    streak      INT NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One-off reminders, and each firing of a routine.
CREATE TABLE IF NOT EXISTS reminders (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    routine_id  UUID REFERENCES routines(id) ON DELETE CASCADE,
    text        TEXT NOT NULL,
    fire_at     TIMESTAMPTZ NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',   -- pending | sent | done | snoozed | skipped
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS reminders_due_idx ON reminders (fire_at) WHERE status = 'pending';

-- Every call the agent answers for a user.
CREATE TABLE IF NOT EXISTS call_logs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    caller_phone TEXT,
    caller_name TEXT,
    contact_id  UUID REFERENCES contacts(id) ON DELETE SET NULL,
    purpose     TEXT,
    category    TEXT,                              -- spam | sales | delivery | known | important
    summary     TEXT,
    action      TEXT,                              -- callback | replied | blocked | none
    language    TEXT,
    duration_s  INT,
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS call_logs_user_idx ON call_logs (user_id, started_at DESC);
