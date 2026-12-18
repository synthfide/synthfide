-- Usage reports (mcp-server/src/outcome.ts). Applied by .github/workflows/mcp-worker.yml on every deploy; safe to re-run.
-- One row per ticket (a ticket counts once). source is a keyed hash of the network and subject, never an address.
-- Rows older than 30 days are deleted by mcp-score/outcomes.py each day; only published daily totals are kept, in the signed ledger.
CREATE TABLE IF NOT EXISTS outcomes (
  ticket_id TEXT PRIMARY KEY,
  subject   TEXT NOT NULL,
  source    TEXT NOT NULL,
  asn       INTEGER,
  outcome   TEXT NOT NULL CHECK (outcome IN ('worked', 'partly', 'failed')),
  stage     TEXT,
  problem   TEXT,
  evidence  TEXT NOT NULL,
  created   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS outcomes_page ON outcomes (created, ticket_id);
-- reports accepted each day: the daily cap on writes. Raised only by a row that really went in.
CREATE TABLE IF NOT EXISTS budget (day TEXT PRIMARY KEY, n INTEGER NOT NULL);
CREATE TRIGGER IF NOT EXISTS outcomes_budget AFTER INSERT ON outcomes BEGIN
  INSERT INTO budget (day, n) VALUES (substr(NEW.created, 1, 10), 1) ON CONFLICT(day) DO UPDATE SET n = n + 1;
END;
-- each subject's days as the daily run judged them (held = 1: a burst, kept out of public counts). A day is judged
-- once, when it is complete; the decision never changes as the 30-day window moves (mcp-score/outcomes.py).
CREATE TABLE IF NOT EXISTS judged (subject TEXT NOT NULL, day TEXT NOT NULL, held INTEGER NOT NULL, PRIMARY KEY (subject, day));
CREATE INDEX IF NOT EXISTS judged_page ON judged (day, subject);
-- Instant claims (mcp-server/src/claim.ts). The only Early Claim ledger: places are given here and nowhere else.
-- A place is never deleted; a claim that ends marks its place lost (the count never goes down, places never reopen).
CREATE TABLE IF NOT EXISTS claims (
  name           TEXT PRIMARY KEY,
  method         TEXT NOT NULL CHECK (method IN ('github_login', 'file', 'dns', 'gist')),
  kind           TEXT NOT NULL CHECK (kind IN ('github', 'domain')),
  owner_key      TEXT NOT NULL,
  repo_key       TEXT NOT NULL,
  repo_id        INTEGER,
  owner_id       INTEGER,
  evidence       TEXT NOT NULL,
  first_verified TEXT NOT NULL,
  last_verified  TEXT NOT NULL,
  status         TEXT NOT NULL CHECK (status IN ('active', 'ended')),
  ended_at       TEXT,
  ended_why      TEXT,
  missing        INTEGER NOT NULL DEFAULT 0,
  first_missing  TEXT,
  version        INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS places (
  early_no   INTEGER PRIMARY KEY CHECK (early_no BETWEEN 1 AND 500),
  name       TEXT NOT NULL UNIQUE,
  owner_key  TEXT NOT NULL UNIQUE,
  repo_key   TEXT NOT NULL UNIQUE,
  awarded_at TEXT NOT NULL,
  method     TEXT NOT NULL,
  label      TEXT NOT NULL,
  lost_at    TEXT
);
CREATE TABLE IF NOT EXISTS claim_events (
  id     INTEGER PRIMARY KEY AUTOINCREMENT,
  name   TEXT NOT NULL,
  at     TEXT NOT NULL,
  source TEXT NOT NULL,
  method TEXT,
  result TEXT NOT NULL,
  detail TEXT
);
CREATE INDEX IF NOT EXISTS claim_events_name ON claim_events (name, at);
-- one live check per server at a time (claim.ts COOLDOWN_S)
CREATE TABLE IF NOT EXISTS claim_lock (name TEXT PRIMARY KEY, until INTEGER NOT NULL);
-- GitHub sign-in: each login state is used once
CREATE TABLE IF NOT EXISTS claim_nonce (nonce TEXT PRIMARY KEY, exp INTEGER NOT NULL);
