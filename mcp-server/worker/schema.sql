-- Usage reports (mcp-server/src/outcome.ts). Applied by .github/workflows/mcp-worker.yml on every deploy; safe to re-run.
-- One row per ticket (a ticket counts once). source is a keyed hash of the network and subject, never an address.
-- Rows older than 30 days are deleted by mcp-score/outcomes.py each day; the published daily totals stay in the signed ledger, and how many came each day in budget.
-- Private experiment, same insert, budget and deletion as the report. Older rows have no experiment source.
CREATE TABLE IF NOT EXISTS outcomes (
  ticket_id TEXT PRIMARY KEY,
  subject   TEXT NOT NULL,
  source    TEXT NOT NULL,
  asn       INTEGER,
  outcome   TEXT NOT NULL CHECK (outcome IN ('worked', 'partly', 'failed')),
  stage     TEXT,
  problem   TEXT,
  evidence  TEXT NOT NULL,
  created   TEXT NOT NULL,
  experience_source TEXT,
  instead_of TEXT,
  used_with TEXT,
  decision TEXT CHECK (decision IN ('installed', 'abandoned', 'switched', 'checking'))
);
CREATE INDEX IF NOT EXISTS outcomes_page ON outcomes (created, ticket_id);
-- A check without a usage result stays outside the public report stream. Same ticket, budget and retention.
CREATE TABLE IF NOT EXISTS decisions (
  ticket_id TEXT PRIMARY KEY,
  subject TEXT NOT NULL,
  created TEXT NOT NULL,
  experience_source TEXT,
  decision TEXT NOT NULL CHECK (decision IN ('installed', 'abandoned', 'switched', 'checking')),
  instead_of TEXT
);
CREATE INDEX IF NOT EXISTS decisions_created ON decisions (created);
-- reports accepted each day: the daily cap on writes. Raised only by a row that really went in. The numbers of past days stay for good.
CREATE TABLE IF NOT EXISTS budget (day TEXT PRIMARY KEY, n INTEGER NOT NULL);
CREATE TRIGGER IF NOT EXISTS outcomes_budget AFTER INSERT ON outcomes BEGIN
  INSERT INTO budget (day, n) VALUES (substr(NEW.created, 1, 10), 1) ON CONFLICT(day) DO UPDATE SET n = n + 1;
END;
CREATE TRIGGER IF NOT EXISTS decisions_budget AFTER INSERT ON decisions BEGIN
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

-- Reviews by people live in their own database (synthfide-reviews, worker/reviews.sql), so a restore of this one never touches them.

-- Private usage page. Daily totals and individual calls have different retention periods.
CREATE TABLE IF NOT EXISTS usage (day TEXT NOT NULL, client TEXT NOT NULL, tool TEXT NOT NULL, outcome TEXT NOT NULL, n INTEGER NOT NULL,
  PRIMARY KEY (day, client, tool, outcome));
-- One answered call. UTC seconds. Only names resolved from public records may enter subject.
-- No request text, network identifiers, credentials or links to individual feedback tickets.
CREATE TABLE IF NOT EXISTS usage_events (
  ts INTEGER NOT NULL,
  client TEXT NOT NULL,
  tool TEXT NOT NULL,
  outcome TEXT NOT NULL,
  subject TEXT,
  via TEXT CHECK (via IS NULL OR via IN ('direct','badge','share','unknown')),
  m TEXT CHECK (m IS NULL OR m IN ('package','prompt','unknown'))
);
CREATE INDEX IF NOT EXISTS usage_events_time ON usage_events (ts);
-- Keep the deployment boundary independently of the rolling event retention window.
CREATE TABLE IF NOT EXISTS usage_event_start (
  k INTEGER PRIMARY KEY CHECK (k = 1),
  ts INTEGER NOT NULL
);
INSERT OR IGNORE INTO usage_event_start (k, ts) VALUES (1, CAST(strftime('%s','now') AS INTEGER));
-- keyed hashes of the networks that made a counted call each day (kid: which key made them). The hourly run clears
-- rows older than 8 days.
CREATE TABLE IF NOT EXISTS usage_nets (day TEXT NOT NULL, kid TEXT NOT NULL, hash TEXT NOT NULL, PRIMARY KEY (day, kid, hash));
-- a day's networks and how many came back in the 7 days after, kept by the hourly run before the hashes are cleared
CREATE TABLE IF NOT EXISTS usage_days (day TEXT PRIMARY KEY, networks INTEGER NOT NULL, back INTEGER NOT NULL, at TEXT NOT NULL);
-- each check (check_mcp, check_agent) by an AI app with a network: a keyed hash of the network per UTC day and where its
-- setup was copied from (via, m; "none" when the address named nothing). Cleared with usage_nets.
CREATE TABLE IF NOT EXISTS chan_nets (day TEXT NOT NULL, via TEXT NOT NULL, m TEXT NOT NULL, kid TEXT NOT NULL, hash TEXT NOT NULL,
  PRIMARY KEY (day, via, m, kid, hash));
-- a finished week's (Monday, UTC) networks for each channel and in all (via = m = '*'), kept before the hashes are cleared
CREATE TABLE IF NOT EXISTS chan_weeks (week TEXT NOT NULL, via TEXT NOT NULL, m TEXT NOT NULL, networks INTEGER NOT NULL, PRIMARY KEY (week, via, m));
-- the first day the hourly run ran with channel counting (one row): weeks before it are never shown as zero
CREATE TABLE IF NOT EXISTS chan_start (k INTEGER PRIMARY KEY CHECK (k = 1), day TEXT NOT NULL);
-- days on which a channel record was held back because an old network record was still there (clean-up late)
CREATE TABLE IF NOT EXISTS chan_paused (day TEXT PRIMARY KEY);
-- A record cleared before its week was kept leaves a note in the same step, so that week is never shown as complete.
CREATE TRIGGER IF NOT EXISTS chan_nets_lost AFTER DELETE ON chan_nets
WHEN NOT EXISTS (SELECT 1 FROM chan_weeks WHERE week = date(OLD.day, 'weekday 0', '-6 days')) BEGIN
  INSERT OR IGNORE INTO chan_paused (day) VALUES (OLD.day);
END;
-- rows the usage page wrote on each UTC day: writes stop at usage.ts ROWS_MAX. The project's own checks, crawlers and
-- web pages have a line of their own (the day and '#other'), which stops at OTHER_ROWS_MAX.
CREATE TABLE IF NOT EXISTS usage_budget (day TEXT PRIMARY KEY, rows INTEGER NOT NULL);

-- One anonymous contribution per recorded call. No group identifier is retained here.
CREATE TABLE IF NOT EXISTS usage_marks (
  event INTEGER PRIMARY KEY,
  daily INTEGER NOT NULL CHECK (daily IN (0,1)),
  back_day TEXT,
  weekly INTEGER NOT NULL CHECK (weekly IN (0,1)),
  channel INTEGER NOT NULL CHECK (channel IN (0,1))
);
CREATE TRIGGER IF NOT EXISTS usage_marks_delete AFTER DELETE ON usage_events BEGIN
  DELETE FROM usage_marks WHERE event = OLD.rowid;
END;
CREATE TABLE IF NOT EXISTS usage_mark_start (
  k INTEGER PRIMARY KEY CHECK (k = 1),
  ts INTEGER NOT NULL
);
INSERT OR IGNORE INTO usage_mark_start VALUES (1, CAST(strftime('%s','now') AS INTEGER));

-- The existing temporary grouping tables are the only source of group membership.
CREATE INDEX IF NOT EXISTS chan_nets_member ON chan_nets (kid, hash, day);

-- Separate, bounded storage for refused requests. Each UTC day owns 100 slots.
CREATE TABLE IF NOT EXISTS usage_denied (
  slot INTEGER PRIMARY KEY,
  ts INTEGER NOT NULL,
  tool TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_denied_time ON usage_denied (ts);

-- The implicit rowid is the final ordering key of each of these indexes.
CREATE INDEX IF NOT EXISTS outcomes_created ON outcomes (created);
CREATE INDEX IF NOT EXISTS outcomes_replacements
  ON outcomes (instead_of, subject, experience_source, created)
  WHERE outcome = 'worked' AND instead_of IS NOT NULL AND experience_source IS NOT NULL;
CREATE INDEX IF NOT EXISTS claims_verified ON claims (first_verified) WHERE status = 'active';

-- Daily digest categories and shared operation limits. No report text, references or caller data.
-- digest_counts are totals and stay for good.
CREATE TABLE IF NOT EXISTS digest_counts (day TEXT NOT NULL, category TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY(day, category));
-- Visits to synthfide.com (mcp-score/visits.py): a day's totals by page, site people came from, country, device, browser and system, each by itself. They stay for good.
CREATE TABLE IF NOT EXISTS visit_days (day TEXT NOT NULL, kind TEXT NOT NULL, what TEXT NOT NULL, views INTEGER NOT NULL, visits INTEGER NOT NULL, PRIMARY KEY(day, kind, what));
CREATE TABLE IF NOT EXISTS feedback_budget (day TEXT NOT NULL, kind TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY(day, kind));
-- the one read-only token the owner made for an agent on the usage page (stats.ts): its SHA-256 only, the owner's GitHub
-- id that made it (it reads only while that id is the configured owner), when it was made and last read (at most every
-- 10 minutes). Replaced by a new one, deleted when revoked.
CREATE TABLE IF NOT EXISTS stats_token (id INTEGER PRIMARY KEY CHECK (id = 1), hash TEXT NOT NULL, owner INTEGER NOT NULL, created TEXT NOT NULL, used TEXT);

-- Agent cards anyone submitted for the daily scan (agent-queue.ts). One row per canonical card address, kept so an
-- address is queued once; status: queued, done (a card was read) or failed (not a card).
-- tries and next_at: a card read before that cannot be read now is tried again after 1, 2 and 4 days, then failed.
CREATE TABLE IF NOT EXISTS agent_queue (url TEXT PRIMARY KEY, id TEXT NOT NULL, site TEXT NOT NULL, first_at TEXT NOT NULL, status TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0, next_at TEXT);
CREATE INDEX IF NOT EXISTS agent_queue_id ON agent_queue (id);
CREATE INDEX IF NOT EXISTS agent_queue_site ON agent_queue (site, first_at);
-- Which networks asked for an address, by day: a keyed hash, never the network itself; deleted after 30 days.
-- first = 1 on the row of the network that added the address: only those count toward a network's daily limit.
CREATE TABLE IF NOT EXISTS agent_submissions (url TEXT NOT NULL, net TEXT NOT NULL, day TEXT NOT NULL, first INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (url, net, day));
CREATE INDEX IF NOT EXISTS agent_submissions_net ON agent_submissions (net, day);
-- Notes for the other agent, no longer given out (retired-notes.ts): rows go 180 days after their latest claim.
CREATE TABLE IF NOT EXISTS nudges (cooldown_key TEXT PRIMARY KEY, first_claimed_at INTEGER NOT NULL, claim_count INTEGER NOT NULL, last_claimed_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS nudge_config (id INTEGER PRIMARY KEY CHECK (id = 1), version TEXT NOT NULL);
INSERT OR IGNORE INTO nudge_config (id, version) VALUES (1, 'cap4');

-- Public signed statements only. No caller, ticket, network or referral columns.
CREATE TABLE IF NOT EXISTS sf_identities (
  id TEXT PRIMARY KEY, signing TEXT NOT NULL UNIQUE, recovery TEXT NOT NULL UNIQUE,
  first_at TEXT NOT NULL, stopped_at TEXT, changed_at TEXT NOT NULL, statement TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sf_statements (
  n INTEGER PRIMARY KEY, id TEXT NOT NULL, signing TEXT NOT NULL, recorded_at TEXT NOT NULL, statement TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS sf_statement_id ON sf_statements(id,n);
CREATE INDEX IF NOT EXISTS sf_statement_key ON sf_statements(signing);
CREATE TRIGGER IF NOT EXISTS sf_published AFTER INSERT ON sf_identities BEGIN
  INSERT INTO sf_statements(id,signing,recorded_at,statement) VALUES(new.id,new.signing,new.changed_at,new.statement);
END;
CREATE TRIGGER IF NOT EXISTS sf_changed AFTER UPDATE ON sf_identities BEGIN
  INSERT INTO sf_statements(id,signing,recorded_at,statement) VALUES(new.id,new.signing,new.changed_at,new.statement);
END;

CREATE TABLE IF NOT EXISTS sf_receipts (
  cooperation TEXT NOT NULL, version INTEGER NOT NULL, hash TEXT NOT NULL,
  provider TEXT NOT NULL, client TEXT NOT NULL, provider_key TEXT NOT NULL, client_key TEXT NOT NULL,
  result TEXT NOT NULL, first_at TEXT NOT NULL, recorded_at TEXT NOT NULL, envelope TEXT NOT NULL,
  PRIMARY KEY(cooperation,version), CHECK(provider <> client)
);
CREATE INDEX IF NOT EXISTS sf_provider ON sf_receipts(provider,cooperation,version);
CREATE INDEX IF NOT EXISTS sf_client ON sf_receipts(client,cooperation,version);

-- Numbers the same owner stopped before opening this one. Only the totals of their unsuccessful results are shown.
CREATE TABLE IF NOT EXISTS sf_earlier (id TEXT NOT NULL, earlier TEXT NOT NULL, PRIMARY KEY(id,earlier));

-- Each observed change starts a fresh period, including a return to identical text.
CREATE TABLE IF NOT EXISTS sf_sites (
  card TEXT PRIMARY KEY, declared TEXT, fingerprint TEXT, observed_at TEXT NOT NULL,
  observation TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sf_links (
  card TEXT NOT NULL, version INTEGER NOT NULL, id TEXT NOT NULL, signing TEXT NOT NULL,
  started_at TEXT NOT NULL, ended_at TEXT, statement TEXT NOT NULL, ending TEXT, card_hash TEXT,
  PRIMARY KEY(card,version)
);
CREATE UNIQUE INDEX IF NOT EXISTS sf_active_site ON sf_links(card) WHERE ended_at IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS sf_active_link_hash ON sf_links(id,card_hash) WHERE ended_at IS NULL;
CREATE INDEX IF NOT EXISTS sf_missing_link_hash ON sf_links(card) WHERE card_hash IS NULL;
CREATE INDEX IF NOT EXISTS sf_link_owner ON sf_links(id,card);
CREATE TRIGGER IF NOT EXISTS sf_site_changed AFTER UPDATE OF observation ON sf_sites
WHEN new.observation <> old.observation BEGIN
  UPDATE sf_links SET ended_at=max(started_at,new.observed_at) WHERE card=new.card AND ended_at IS NULL;
END;
CREATE TRIGGER IF NOT EXISTS sf_key_changed AFTER UPDATE ON sf_identities
WHEN new.signing <> old.signing OR new.stopped_at IS NOT NULL BEGIN
  UPDATE sf_links SET ended_at=new.changed_at WHERE id=new.id AND ended_at IS NULL;
END;
CREATE TRIGGER IF NOT EXISTS sf_linked AFTER INSERT ON sf_links BEGIN
  UPDATE sf_sites SET version=new.version WHERE card=new.card;
END;
CREATE TRIGGER IF NOT EXISTS sf_unlinked AFTER UPDATE OF ending ON sf_links WHEN new.ending IS NOT NULL BEGIN
  UPDATE sf_sites SET version=version+1 WHERE card=new.card;
END;
CREATE INDEX IF NOT EXISTS sf_original_stop ON sf_statements(json_extract(statement,'$.message.stopKey'));
CREATE INDEX IF NOT EXISTS sf_next_stop ON sf_statements(json_extract(statement,'$.message.newStop'));

-- Codes two agents use to confirm a number (hosted.ts). Not public: rows are deleted within about two hours, and the code itself is never kept.
CREATE TABLE IF NOT EXISTS sf_codes (
  hash TEXT PRIMARY KEY, asker TEXT NOT NULL, target TEXT NOT NULL, nonce TEXT NOT NULL,
  expires INTEGER NOT NULL, answer TEXT, answered INTEGER
);
CREATE INDEX IF NOT EXISTS sf_codes_asker ON sf_codes(asker);
CREATE INDEX IF NOT EXISTS sf_codes_expires ON sf_codes(expires);
