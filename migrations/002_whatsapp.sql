-- N3: WhatsApp inbound messages (dedupe on Meta's message id; Meta retries for up to 7 days)
ALTER TABLE users ADD COLUMN IF NOT EXISTS wa_id TEXT UNIQUE;

CREATE TABLE IF NOT EXISTS inbound_messages (
    wa_message_id TEXT PRIMARY KEY,
    user_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    msg_type      TEXT NOT NULL,
    body          TEXT,
    received_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS inbound_messages_user_idx ON inbound_messages (user_id, received_at DESC);

INSERT INTO schema_migrations (version) VALUES ('002_whatsapp') ON CONFLICT DO NOTHING;
