-- Separate access-control tables; never query or mutate insurance samples.
CREATE TABLE IF NOT EXISTS advisor_codes (
 id TEXT PRIMARY KEY NOT NULL,
 code_hash TEXT NOT NULL UNIQUE,
 label TEXT NOT NULL CHECK(length(label) BETWEEN 1 AND 80),
 created INTEGER NOT NULL,
 revoked INTEGER
);
CREATE TABLE IF NOT EXISTS advisor_sessions (
 token_hash TEXT PRIMARY KEY NOT NULL,
 code_id TEXT NOT NULL REFERENCES advisor_codes(id),
 expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS advisor_session_code ON advisor_sessions(code_id);
CREATE INDEX IF NOT EXISTS advisor_session_expiry ON advisor_sessions(expires);
CREATE TABLE IF NOT EXISTS advisor_admin_attempts (
 bucket TEXT PRIMARY KEY NOT NULL,
 count INTEGER NOT NULL,
 expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS advisor_attempt_expiry ON advisor_admin_attempts(expires);
