-- Admin sessions are separate from adviser sessions and sample data.
CREATE TABLE IF NOT EXISTS advisor_admin_sessions (
 token_hash TEXT PRIMARY KEY NOT NULL,
 expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS advisor_admin_session_expiry ON advisor_admin_sessions(expires);
