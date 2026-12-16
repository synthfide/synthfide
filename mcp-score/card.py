"""Score card (1200x630) for a server: the picture an agent shows when someone asks "what is my score?",
and the page's share image (og:image). card_data() gives the numbers for one card; card3d.html draws
it (Three.js) and render_cards.mjs saves it as a JPEG of at most 100 KB.

Rules for the picture (GPT-6.3 review): one language per card; a pending score is never drawn as a
number; "points available" is the sum of real tips, not 100 - score; tiers use the public fixed
thresholds in score.py; the percentile is shown only when it is 50% or more (same score does not
count as higher); the weekly change only when a comparable record from 7 days earlier exists; the
avatar is the project's initials (no third-party images); Early Claim is a small separate label;
every card says it measures transparency only, not security.
"""
import re

import score as S

def gain(r):
    """Points the project can still add: the sum of actionable tips, never more than 100 - score."""
    if r.get("score") is None:
        return 0
    g = sum(t.get("gain", 0) for t in r.get("tips", []))
    return max(0, min(g, 100 - r["score"]))


def groups(r):
    """One flag per check group: True when every applicable check in it is met."""
    out = []
    for gid, _en, _zh in S.GROUPS:
        cells = [r["status"][cid] for cid, grp, *_ in S.CHECKS if grp == gid and r["status"].get(cid) != "na"]
        out.append(bool(cells) and all(v == "pass" for v in cells))
    return out


def initials(r):
    t = (r.get("title") or r["name"].split("/")[-1]).strip()
    words = [w for w in re.split(r"[\s_\-./]+", t) if w and w[0].isalnum()]
    if not words:
        return "·"
    if len(words) == 1 or not words[1][0].isascii():
        caps = [c for c in words[0] if c.isupper()]
        if len(caps) >= 2:
            return "".join(caps[:2])
        return words[0][:2].upper() if words[0][:2].isascii() else words[0][0]
    return (words[0][0] + words[1][0]).upper()


def percentile(score, scores_sorted):
    """Share of scored servers with a strictly lower score, rounded down."""
    import bisect
    if score is None or not scores_sorted:
        return None
    return int(100 * bisect.bisect_left(scores_sorted, score) / len(scores_sorted))


def card_data(r, lang="en", ctx=None):
    ctx = ctx or {}
    sc = r.get("score")
    streak = ctx.get("streak")
    return {
        "lang": lang, "name": r["name"], "title": r.get("title") or r["name"].split("/")[-1], "avatar": initials(r),
        "score": sc, "tier": S.tier(sc, streak), "streak": streak if sc == 100 else None,
        "pct": percentile(sc, ctx.get("scores") or []), "scored": len(ctx.get("scores") or []),
        "delta": ctx.get("delta"), "passed": r.get("passed"), "total": r.get("total"), "gain": gain(r),
        "groups": groups(r), "early_no": ctx.get("early_no"),
    }
