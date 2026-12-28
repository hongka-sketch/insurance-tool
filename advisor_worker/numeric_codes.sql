-- Run once on the existing advisor tables only.
ALTER TABLE advisor_codes ADD COLUMN code_cipher TEXT;
CREATE TABLE IF NOT EXISTS advisor_activation_attempts (
 bucket TEXT PRIMARY KEY NOT NULL,
 count INTEGER NOT NULL,
 expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS advisor_activation_expiry ON advisor_activation_attempts(expires);
