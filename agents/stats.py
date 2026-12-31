"""Summary of a scan for the run log: how many sites were checked, cards found, and how each check came out.

python stats.py agents.json index.json
"""

import json, sys
from collections import Counter

sig, idx = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
cards = [s for s in sig.values() if s.get("card")]
rows = idx["agents"]
f = idx["fields"]
col = lambda k: [r[f.index(k)] for r in rows]  # noqa: E731
scores = [s for s in col("score") if s is not None]
print(f"- sites checked: {len(sig)} (unknown: {sum(1 for s in sig.values() if s.get('status') == 0)})")
print(f"- cards found: {len(cards)}, distinct profiles: {len(rows)}")
print(
    f"- from MCP Registry hosts: {sum(1 for s in cards if 'mcp_registry' in s.get('sources', []))}, from seeds: {sum(1 for s in cards if 'seed' in s.get('sources', []))}"
)
print(f"- signature: {dict(Counter(col('card_signature')))}")
print(f"- linked to domain: {dict(Counter(col('domain_claim')))}")
if scores:
    scores.sort()
    print(f"- transparency score: n={len(scores)} median={scores[len(scores) // 2]} min={scores[0]} max={scores[-1]}")
