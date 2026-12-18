-- Reviews by people (mcp-server/src/review.ts), in their own D1 database: synthfide-reviews (binding REVIEWS).
-- Applied by .github/workflows/mcp-worker.yml on every deploy; safe to re-run. Kept apart from synthfide-outcomes so
-- that a restore of that database never brings back a deleted or hidden review (worker/REVIEWS.md).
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
