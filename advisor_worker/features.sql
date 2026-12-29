-- A single independent visibility switch, closed by default; no sample or activation writes.
CREATE TABLE IF NOT EXISTS advisor_features (
 name TEXT PRIMARY KEY NOT NULL CHECK(name='estimate'),
 enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1))
);
