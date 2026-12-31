"""Applies a schema file to a D1 database through the Cloudflare REST API, one statement at a time.

  python d1_schema.py https://api.cloudflare.com/client/v4/accounts/<acc>/d1/database/<id>/query schema.sql

After deploying the Worker, run the same command with --finish-links in place of schema.sql.
Needs CLOUDFLARE_API_TOKEN. Every statement must be safe to repeat (CREATE ... IF NOT EXISTS). Exit 1 on any failure.
"""

import hashlib, json, os, re, sys, urllib.request


def statements(sql):
    """The schema's statements, without comments. A statement ends with ";" at the end of a line, except inside
    CREATE TRIGGER ... END; (whose body holds statements of its own). The schema holds no ";" inside a string."""
    out, cur, trigger = [], [], False
    for line in sql.splitlines():
        line = re.sub(r"--.*$", "", line).rstrip()
        if not line.strip():
            continue
        cur.append(line)
        if re.match(r"\s*CREATE\s+TRIGGER\b", line, re.I):
            trigger = True
        if line.endswith(";") and (not trigger or re.fullmatch(r"\s*END;", line, re.I)):
            out.append("\n".join(cur).strip().rstrip(";"))
            cur, trigger = [], False
    if cur:
        raise ValueError("schema ends inside a statement")
    return out


def fill_link_hashes(query):
    # Keep the exact stored spelling, including the path's case and final slash.
    previous = None
    while True:
        rows = query("""SELECT card, min(version) AS version FROM sf_links WHERE card_hash IS NULL
                        GROUP BY card ORDER BY card LIMIT 200""")["results"]
        if not rows:
            return
        if rows[0] == previous:
            raise RuntimeError("Website link update made no progress")
        previous = rows[0]
        hashes = {r["card"]: hashlib.sha256(r["card"].encode("utf-8")).hexdigest() for r in rows}
        query(
            """UPDATE sf_links SET card_hash = h.value FROM json_each(?) AS h
                 WHERE sf_links.card = h.key AND card_hash IS NULL""",
            [json.dumps(hashes)],
        )


def main(url, path):
    h = {"authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"], "content-type": "application/json"}

    def query(s, params=None):
        payload = {"sql": s}
        if params is not None:
            payload["params"] = params
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=h, method="POST")
        with urllib.request.urlopen(req, timeout=60) as r:
            body = json.loads(r.read())
            if not body.get("success") or not all(x.get("success") for x in body.get("result") or [{}]):
                raise SystemExit("schema statement failed: " + s[:80])
            return body["result"][0]

    if path == "--finish-links":
        # Block late writes before the final scan. An aborted insert leaves the site version free for retry.
        for name, event in (("insert", "INSERT"), ("update", "UPDATE OF card_hash, ended_at")):
            query(f"""CREATE TRIGGER IF NOT EXISTS sf_link_hash_{name} BEFORE {event} ON sf_links
                      WHEN NEW.ended_at IS NULL AND NEW.card_hash IS NULL BEGIN
                        SELECT RAISE(ABORT, 'Try again in a minute. / 请一分钟后重试。');
                      END""")
        return fill_link_hashes(query)
    with open(path, encoding="utf-8") as f:
        schema = statements(f.read())
    links = False
    for s in schema:
        query(s)
        if s.startswith("CREATE TABLE IF NOT EXISTS sf_links ("):
            links = True
            columns = {row["name"] for row in query("PRAGMA table_info(sf_links)")["results"]}
            if "card_hash" not in columns:
                query("ALTER TABLE sf_links ADD COLUMN card_hash TEXT")
        if s.startswith("CREATE TABLE IF NOT EXISTS outcomes ("):
            # Existing databases keep their rows. A retry after a partial migration adds only missing columns.
            columns = {row["name"] for row in query("PRAGMA table_info(outcomes)")["results"]}
            for name in ("experience_source", "instead_of", "used_with"):
                if name not in columns:
                    query("ALTER TABLE outcomes ADD COLUMN " + name + " TEXT")
            if "decision" not in columns:
                query(
                    "ALTER TABLE outcomes ADD COLUMN decision TEXT CHECK (decision IN ('installed', 'abandoned', 'switched', 'checking'))"
                )
    if links:
        fill_link_hashes(query)


if __name__ == "__main__":
    try:
        main(sys.argv[1], sys.argv[2])
    except Exception as e:
        print(f"::warning::D1 schema not applied: {type(e).__name__}", file=sys.stderr)
        sys.exit(1)
