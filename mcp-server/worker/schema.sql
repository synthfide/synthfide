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

-- Delegation statements (delegation.ts): what a domain's /.well-known/synthfide.json lists under "delegates".
-- principals: one row per domain. entries/digest are the last valid list (only a valid list replaces them);
-- state is the last attempt. tok changes on every write, and a write applies only over the tok it read.
-- reading_until: one read of a domain at a time; reads_day/reads_n: that domain's reads today (its own budget);
-- next_scan_at: when the hourly run re-reads a monitored domain (moved forward on every attempt).
CREATE TABLE IF NOT EXISTS principals (
  principal       TEXT PRIMARY KEY,
  entries         TEXT,
  digest          TEXT,
  list_first_at   TEXT,
  list_seen_at    TEXT,
  state           TEXT NOT NULL,
  state_at        TEXT NOT NULL,
  fails           INTEGER NOT NULL DEFAULT 0,
  next_try_at     TEXT,
  monitored_since TEXT,
  next_scan_at    TEXT,
  reading_until   TEXT,
  reads_day       TEXT,
  reads_n         INTEGER NOT NULL DEFAULT 0,
  tok             TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS principals_scan ON principals (next_scan_at) WHERE monitored_since IS NOT NULL;
-- one row per detected change of one listed agent: first_observed, added, modified, removed, restored
CREATE TABLE IF NOT EXISTS delegation_events (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  principal   TEXT NOT NULL,
  agent       TEXT NOT NULL,
  type        TEXT NOT NULL CHECK (type IN ('first_observed', 'added', 'modified', 'removed', 'restored')),
  detected_at TEXT NOT NULL,
  previous_at TEXT,
  before      TEXT,
  after       TEXT
);
CREATE INDEX IF NOT EXISTS delegation_events_pair ON delegation_events (principal, agent, id);
-- each domain's last valid-list observation of each day (empty lists included): the daily ledger's list_seen_at
CREATE TABLE IF NOT EXISTS delegation_seen (principal TEXT NOT NULL, day TEXT NOT NULL, seen_at TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY (principal, day));
-- reads and event rows a day, by kind (fetch: any read; new: a domain read for the first time; events: event rows)
CREATE TABLE IF NOT EXISTS delegation_budget (day TEXT NOT NULL, kind TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (day, kind));

-- Reviews by people (review.ts): one row per GitHub account and subject; identity is the numeric GitHub id.
-- A delete clears rating and text and keeps the row (deleted = 1), so its version and hidden flag stay; the hourly run
-- removes such a row 30 days after the delete (180 days while hidden). rid: the page's id for its last write.
-- version rises on every create, edit and delete; a write names the version it saw.
CREATE TABLE IF NOT EXISTS reviews (
  subject TEXT NOT NULL,
  gh_id   INTEGER NOT NULL,
  login   TEXT NOT NULL,
  rating  TEXT CHECK (rating IS NULL OR rating IN ('good', 'ok', 'low')),
  text    TEXT,
  created TEXT NOT NULL,
  updated TEXT NOT NULL,
  version INTEGER NOT NULL,
  deleted INTEGER NOT NULL DEFAULT 0,
  hidden  INTEGER NOT NULL DEFAULT 0,
  rid     TEXT,
  PRIMARY KEY (subject, gh_id)
);
CREATE INDEX IF NOT EXISTS reviews_list ON reviews (subject, deleted, hidden, updated);
CREATE INDEX IF NOT EXISTS reviews_account ON reviews (gh_id);
-- posts and edits a day: key 'site' and 'gh:<id>'. Raised only by a create or an edit that really went in; deletes never count.
CREATE TABLE IF NOT EXISTS review_budget (day TEXT NOT NULL, key TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (day, key));
CREATE TRIGGER IF NOT EXISTS reviews_budget_new AFTER INSERT ON reviews WHEN NEW.deleted = 0 BEGIN
  INSERT INTO review_budget (day, key, n) VALUES (substr(NEW.updated, 1, 10), 'site', 1) ON CONFLICT(day, key) DO UPDATE SET n = n + 1;
  INSERT INTO review_budget (day, key, n) VALUES (substr(NEW.updated, 1, 10), 'gh:' || NEW.gh_id, 1) ON CONFLICT(day, key) DO UPDATE SET n = n + 1;
END;
CREATE TRIGGER IF NOT EXISTS reviews_budget_edit AFTER UPDATE OF version ON reviews WHEN NEW.deleted = 0 BEGIN
  INSERT INTO review_budget (day, key, n) VALUES (substr(NEW.updated, 1, 10), 'site', 1) ON CONFLICT(day, key) DO UPDATE SET n = n + 1;
  INSERT INTO review_budget (day, key, n) VALUES (substr(NEW.updated, 1, 10), 'gh:' || NEW.gh_id, 1) ON CONFLICT(day, key) DO UPDATE SET n = n + 1;
END;
-- k = 'frozen': no review changes at all (checked inside every statement that changes reviews; worker/REVIEWS.md)
CREATE TABLE IF NOT EXISTS review_state (k TEXT PRIMARY KEY, v TEXT NOT NULL);
