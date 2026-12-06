-- Ledger schema (design.md §4 M4)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY,
  doi TEXT,
  version TEXT,               -- version_of_record | preprint | accepted_manuscript | ...
  role TEXT NOT NULL,         -- main | si | preprint | erratum | patent | thesis | poster
  sha256 TEXT,
  source_url TEXT,
  access_status TEXT NOT NULL,-- fetched | inbox | not_open_access | failed
  failure_reason TEXT,
  title TEXT,
  added_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS identities (
  id TEXT PRIMARY KEY,
  doc_id TEXT NOT NULL REFERENCES documents(id),
  sample TEXT, material TEXT, instrument TEXT,
  condition_json TEXT,        -- temperature, distance, date, run, ...
  verbatim TEXT NOT NULL      -- source text the identity was read from
);

CREATE TABLE IF NOT EXISTS claims (
  id TEXT PRIMARY KEY,
  doc_id TEXT NOT NULL REFERENCES documents(id),
  statement TEXT NOT NULL,
  supporting_refs_json TEXT,
  better_direction_json TEXT,
  verbatim TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "values" (
  id TEXT PRIMARY KEY,
  doc_id TEXT NOT NULL REFERENCES documents(id),
  page INTEGER, bbox_json TEXT,
  raw TEXT NOT NULL,
  parsed TEXT,                -- Decimal as string; NULL if extraction failed
  decimals INTEGER, sig_figs INTEGER, unit TEXT,
  table_id TEXT, row_key TEXT, col_key TEXT,
  method TEXT, dataset TEXT, metric TEXT,
  is_own_method INTEGER,
  identity_id TEXT REFERENCES identities(id),
  data_nature TEXT,           -- measured | fitted | simulated | cited | derived | unknown
  extraction_method TEXT NOT NULL,
  status TEXT NOT NULL        -- ok | extraction_failed | extraction_uncertain | manual_estimate
);

CREATE TABLE IF NOT EXISTS curves (
  id TEXT PRIMARY KEY,
  doc_id TEXT NOT NULL REFERENCES documents(id),
  figure TEXT, panel TEXT, label TEXT,
  x_scale TEXT, y_scale TEXT,  -- linear | log
  points_json TEXT NOT NULL,
  source TEXT NOT NULL,        -- vector | raster
  px_resolution_json TEXT,
  identity_id TEXT REFERENCES identities(id),
  status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS images (
  id TEXT PRIMARY KEY,
  doc_id TEXT NOT NULL REFERENCES documents(id),
  page INTEGER, bbox_json TEXT,
  sha256_pixels TEXT, phash TEXT,
  role TEXT                    -- experimental | schematic | chart | logo | scalebar | unknown
);

CREATE INDEX IF NOT EXISTS idx_values_doc ON "values"(doc_id);
CREATE INDEX IF NOT EXISTS idx_values_raw ON "values"(raw);
CREATE INDEX IF NOT EXISTS idx_images_sha ON images(sha256_pixels);
