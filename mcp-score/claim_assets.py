"""Static files the Worker needs for instant claims (mcp-server/src/claimhttp.ts), deployed with it as assets:

  python claim_assets.py SNAPSHOT.json PSL.dat OUT_DIR

  OUT_DIR/early/<xxx>.json  the Early Claim launch snapshot's names in that shard (lookup.shard: FNV-1a, 1024 shards)
  OUT_DIR/psl.json          the Public Suffix List (ICANN and PRIVATE sections) as {"rules", "wild", "exc"}

Both are checked before anything is written: the snapshot must hold its names (and its count must not change), the
list must be the full list. A missing or short file stops the deploy; the Worker never guesses either.
"""

import hashlib, json, os, sys
from lookup import shard
import claims as C


# The launch snapshot taken 2026-12-17T03:04:58Z: 94,181 names. It never changes; any other list stops the deploy.
SNAPSHOT_NAMES = 94181
SNAPSHOT_SHA256 = (
    "15334a351151ecfb5e05139894e50782cbc96f0f3203b32f0c013ccc4a20ed19"  # of the sorted names joined by newlines
)


def build(snap_path, psl_path, out):
    snap = json.load(open(snap_path))
    names = snap["names"]
    digest = hashlib.sha256("\n".join(sorted(names)).encode()).hexdigest()
    if len(names) != SNAPSHOT_NAMES or len(set(names)) != len(names) or digest != SNAPSHOT_SHA256:
        raise SystemExit(f"launch snapshot is not the one taken at launch: {len(names)} names, sha256 {digest}")
    rules, wild, exc = C.load_psl(psl_path)
    if len(rules) < 5_000 or "com" not in rules or "github.io" not in rules:
        raise SystemExit(f"public suffix list looks incomplete: {len(rules)} rules")
    by = {}
    for n in names:
        by.setdefault(shard(n), []).append(n)
    os.makedirs(os.path.join(out, "early"), exist_ok=True)
    for k in (format(i, "03x") for i in range(1024)):
        json.dump(sorted(by.get(k, [])), open(os.path.join(out, "early", k + ".json"), "w"), separators=(",", ":"))
    json.dump(
        {
            "rules": sorted(rules),
            "wild": sorted(wild),
            "exc": sorted(exc),
            "snapshot_taken_at": snap.get("taken_at"),
            "snapshot_names": len(names),
        },
        open(os.path.join(out, "psl.json"), "w"),
        separators=(",", ":"),
    )
    return len(names), len(rules)


if __name__ == "__main__":
    print("claim assets: %d eligible names, %d suffix rules" % build(*sys.argv[1:4]))
