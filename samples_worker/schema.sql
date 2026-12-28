CREATE TABLE IF NOT EXISTS samples (
    sample_id TEXT PRIMARY KEY NOT NULL,
    product_code TEXT NOT NULL,
    product_version TEXT NOT NULL,
    category TEXT NOT NULL,
    currency TEXT NOT NULL CHECK(currency='USD'),
    payload TEXT NOT NULL CHECK(json_valid(payload)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS samples_product_idx ON samples(product_code, product_version, created_at, sample_id);
