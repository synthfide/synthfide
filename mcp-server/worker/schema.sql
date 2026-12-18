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
