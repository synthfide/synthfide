"""Daily identity history of every agent with a public card (kept on the mcp-data branch, agents/history).

Same layout and hash chain as mcp-score/history.py (snapshots/, latest.json.gz, events.jsonl,
manifest.jsonl; the snapshot key is "servers" so one verifier checks both). Events are neutral facts:
"payees changed", "card unreachable", never judgements.

  python agent_history.py HISTORY_DIR agents.json [--date YYYY-MM-DD] [--psl FILE]
  python agent_history.py verify HISTORY_DIR
"""

import json, os, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mcp-score"))
import history as H  # noqa: E402  hash chain, gz helpers, verifier
import claims as C  # noqa: E402
import agent_score as S  # noqa: E402
import agent_card as A  # noqa: E402
import reach as R  # noqa: E402

MIN_KEPT = 0.5
# website_statement is only the site claim. Verified periods are stored separately in sf_links.
TRACKED = ("url", "name", "provider", "endpoints", "signing_keys", "payees", "domain_claim", "website_statement")
CARRIED = TRACKED + ("interfaces",)  # last determined values kept in "known"; interfaces count as endpoints


def last_value(rec, k):
    """A record's value for k, or the last determined one it carries."""
    return rec.get(k) if rec.get(k) is not None else (rec.get("known") or {}).get(k)


def other_url(a, b):
    """True when two card URLs differ. Compared as shown (R.hide), so a record written before addresses were
    hidden matches today's record of the same card."""
    return bool(a and b and R.hide(a) != R.hide(b))


def change(k, p, c):
    """(old, new) when tracked field k differs between records p and c, else None. Addresses are compared as
    shown; endpoints are compared by full interface (address, protocol, version, tenant) when both records
    have them, and by address alone against a record written before interfaces were kept."""
    a, b = last_value(p, k), last_value(c, k)
    if a is None or b is None:
        return None
    if k == "url":
        return (a, b) if other_url(a, b) else None
    if k == "endpoints":
        a, b = sorted(set(R.hide_all(a))), sorted(set(R.hide_all(b)))
        ia, ib = last_value(p, "interfaces"), last_value(c, "interfaces")
        if ia is not None and ib is not None and ia != ib:
            return (a, b) if a != b else (ia, ib)
    return (a, b) if a != b else None


def snapshot(signals, registrable=C.registrable, failed=None):
    """Identity records by id. Ids whose record could not be built go to `failed` (never read as removed)."""
    out = {}
    for s in A.by_id(signals).values():
        try:
            ev = S.evaluate(s, registrable)
            rec = S.identity_record(s, ev)
        except Exception as e:  # one malformed record never stops the day's history
            print("skipped", s.get("id"), type(e).__name__, file=sys.stderr)
            if failed is not None:
                failed.append(s["id"])
            continue
        rec.update(
            rules=S.RULES_VERSION,
            score=ev["score"],
            status=ev["status"],
            target=R.hide_all(s.get("target")),
            reachable=s.get("reachable"),
            checked_at=s.get("checked_at"),
            attempted_at=s.get("attempted_at"),
        )
        out[s["id"]] = rec
    return out


def removed_ids(hdir):
    """A retired removal carries only the identity's acknowledgement flag."""
    return {n: e["last"] for n, e in H.removal_state(hdir).items()}


def removals(hdir):
    """{id: UTC time of its removal} for every agent whose card is removed now. Events written before removals
    carried a time count as removed at the end of their day (23:59:59Z)."""
    return {n: e["at"] if _utc(e.get("at")) else e["date"] + "T23:59:59Z" for n, e in H.removal_state(hdir).items()}


def ever_verified(hdir):
    """Ids whose domain link was ever recorded as verified, from the events log (for records older than the
    acknowledged flag)."""
    out = set()
    try:
        with open(os.path.join(hdir, "events.jsonl"), encoding="utf-8") as f:
            for l in f:
                if l.strip():
                    e = json.loads(l)
                    if e.get("type") == "domain_claim_changed" and True in (e.get("from"), e.get("to")):
                        out.add(e["agent"])
                    elif e.get("type") == "card_removed" and (e.get("last") or {}).get("domain_claim") is True:
                        out.add(e["agent"])
    except FileNotFoundError:
        pass
    return out


def data_as_of(signals):
    """When the scan behind these signals ended: its newest reading or attempt (UTC), or None."""
    ts = [
        t
        for x in (signals or {}).values()
        if isinstance(x, dict)
        for t in (x.get("attempted_at"), x.get("checked_at"))
        if _utc(t)
    ]
    return max(ts, default=None)


def still_removed(rec, removed_at):
    """True when a record of a removed card was read no later than its removal: an old reading (a restored cache)
    never brings a removed card back. Only a reading after the removal does."""
    if not removed_at:
        return False
    t = rec.get("checked_at") if isinstance(rec, dict) else None
    return not (_utc(t) and t > removed_at)


def diff(prev, cur, date, gone=None, at=None):
    """Neutral change events. A value of None means "not determined this time" and is never a change.
    A card that comes back after removal is compared with its last record before removal."""
    gone = gone or {}
    ev = []
    for n, c in sorted(cur.items()):  # events in id order: the scan's completion order never changes the history
        p = prev.get(n)
        if p is None:
            if n in gone:
                ev.append({"date": date, "agent": n, "type": "reappeared"})
                p = gone[n]
            else:
                ev.append({"date": date, "agent": n, "type": "first_seen"})
                continue
        changed = False
        if other_url(p.get("url"), c.get("url")):
            ev.append(
                {"date": date, "agent": n, "type": "url_changed", "from": R.hide(p["url"]), "to": R.hide(c["url"])}
            )
            continue  # another card under this id: compared with nothing older, its continuity starts today
        for k in TRACKED:
            d = change(k, p, dict(c, known={}))
            if d:
                ev.append({"date": date, "agent": n, "type": f"{k}_changed", "from": d[0], "to": d[1]})
                changed = True
        if p.get("card_sha256") and p.get("card_sha256") != c.get("card_sha256") and not changed:
            ev.append({"date": date, "agent": n, "type": "card_changed"})
        if p.get("reachable") is not None and c.get("reachable") is not None and p["reachable"] != c["reachable"]:
            ev.append({"date": date, "agent": n, "type": "reachable" if c["reachable"] else "unreachable"})
    for n, p in sorted(prev.items()):
        if n not in cur:
            e = {
                "date": date,
                "agent": n,
                "type": "card_removed",
                "last": dict({k: last_value(p, k) for k in CARRIED}, acknowledged=bool(p.get("acknowledged"))),
            }
            ev.append(dict(e, at=at[n]) if at and at.get(n) else e)
    return ev


def _utc(v):
    try:
        return isinstance(v, str) and datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ") == v
    except ValueError:
        return False


def removal_evidence(signals, rec):
    """The time of the evidence (truthy) only when today's signals show this card gone, else False. Either its URL answered 404 (or 410) twice in a
    row, both times after the card's last successful reading in the history (agent_scan.merge records the
    URL as gone_url with the time of the first miss), or its target now serves a valid card at another URL,
    read after the card's last reading. Anything else, including a target missing from the signals, a damaged
    signal or an old cache that joins two separate misses, is no evidence."""
    url, read = rec.get("url"), rec.get("checked_at")
    last = rec.get("attempted_at") or read
    if not isinstance(url, str) or not _utc(read) or not _utc(last):
        return False
    for s in signals.values():
        if not isinstance(s, dict) or not _utc(s.get("attempted_at")):
            continue
        at = s["attempted_at"]
        # two misses in a row: the first came after the last reading and no later than the last recorded attempt
        # (an attempt recorded after it, with any answer, would sit between the two misses)
        if (
            not other_url(s.get("gone_url"), url)
            and s.get("gone_url")
            and not s.get("card")
            and s.get("status") == 404
            and _utc(s.get("first_miss_at"))
            and read < s["first_miss_at"] < at
            and last <= s["first_miss_at"]
        ):
            return at
        if (
            rec.get("target")
            and isinstance(s.get("target"), str)
            and R.hide(s["target"]) == R.hide(rec["target"])
            and s.get("reachable") is True
            and _utc(s.get("checked_at"))
            and s["checked_at"] > last
            and _card_url(s.get("url"))
            and other_url(s["url"], url)
            and isinstance(s.get("card"), dict)
            and A.card_problem(s["card"]) is None
        ):
            return s["checked_at"]  # another card read successfully after this one's last reading
    return False


def _card_url(u):
    try:
        return isinstance(u, str) and u.startswith("https://") and bool(A.agent_id(u))
    except Exception:
        return False


def _newest(c, p):
    """The record to keep when today's record c meets the history's p for one id. The history never goes
    back in time: a reading older than the one held (an old cache restored, whatever URL it names) never
    replaces it, but a newer attempt that found nothing is still recorded, as an attempt that failed."""
    rc, rp = c.get("checked_at") or "", p.get("checked_at") or ""
    ac, ap = c.get("attempted_at") or rc, p.get("attempted_at") or rp
    if rc > rp or (rc == rp and ac >= ap):
        return c  # a newer reading (or the same one, tried again later)
    if ac > ap:
        return dict(p, attempted_at=ac, reachable=False)  # tried after the history's last attempt, and not read
    return p


ACK_FILE = "acknowledged.json"


def acknowledged_ids(hdir):
    """Ids that ever confirmed their record (a verified domain link or a correct profile citation), from every scan,
    also a second scan on a day the history already holds: only ever added to (agents/api/acknowledged.json)."""
    try:
        with open(os.path.join(hdir, ACK_FILE), encoding="utf-8") as f:
            return set(json.load(f).get("ids") or [])
    except (FileNotFoundError, TypeError):
        return set()
    except ValueError:
        raise SystemExit(ACK_FILE + " does not parse: not overwritten")


def record_acknowledged(hdir, cur):
    have = acknowledged_ids(hdir)
    new = have | {n for n, r in cur.items() if r.get("domain_claim") is True or r.get("citation") == "cited"}
    if new != have:
        tmp = os.path.join(hdir, ACK_FILE + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"ids": sorted(new)}, f)
        os.replace(tmp, os.path.join(hdir, ACK_FILE))


def update(hdir, signals, date=None, registrable=C.registrable):
    date = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    last = H.prepare(hdir)  # an unfinished write is rolled back, then the whole history must verify
    H.require_baseline(hdir, last, date)
    os.makedirs(os.path.join(hdir, "snapshots"), exist_ok=True)
    failed = []
    cur = snapshot(signals, registrable, failed)
    if last and last["date"] >= date:
        record_acknowledged(hdir, cur)
        return {"date": date, "skipped": True}
    prev = H._read_gz(os.path.join(hdir, "latest.json.gz")) or {}
    rm = removals(hdir)
    for n in [n for n in cur if n not in prev and still_removed(cur[n], rm.get(n))]:
        del cur[n]  # an old reading of a removed card (a restored cache): still removed
    for n in failed:  # a record we could not build today keeps yesterday's: no change, no removal
        if n in prev:
            cur[n] = prev[n]
    if not cur:
        raise InvalidScan(f"No current cards to record for {date} / {date} 没有可记录的现有卡片")
    removed_at = {n: t for n in prev if n not in cur for t in [removal_evidence(signals, prev[n])] if t}
    removed = len(removed_at)
    if removed > 5 and len(prev) - removed < len(prev) * MIN_KEPT:
        raise InvalidScan(
            f"This scan found {removed} of {len(prev)} cards missing. The previous record was kept. / "
            f"本次扫描发现原有的 {len(prev)} 张卡片中有 {removed} 张消失，已保留原记录。"
        )
    record_acknowledged(hdir, cur)
    for n in list(cur):  # the history never goes back in time (see _newest)
        if n in prev:
            cur[n] = _newest(cur[n], prev[n])
    tried = {}  # targets checked today without a card (any answer): their last attempt, read from the signals
    for s in signals.values():
        if (
            isinstance(s, dict)
            and not s.get("card")
            and isinstance(s.get("target"), str)
            and _utc(s.get("attempted_at"))
        ):
            tried[R.hide(s["target"])] = max(tried.get(R.hide(s["target"]), ""), s["attempted_at"])
    for n in set(prev) - set(cur) - set(removed_at):  # no reading today shows it gone: kept as it was
        cur[n] = prev[n]
    for n in sorted(cur):  # any target of this card checked today without a card, after its last reading and
        c = cur[n]  # its last attempt, is recorded as the newest attempt (whichever record was kept for the id)
        p = prev.get(n) or {}  # a target is a host or, for a seed, the card URL itself
        t = max(
            (
                tried.get(R.hide(x), "")
                for x in {c.get("target"), p.get("target"), c.get("url"), p.get("url")}
                if isinstance(x, str)
            ),
            default="",
        )
        if t and t > (c.get("attempted_at") or "") and t > (c.get("checked_at") or ""):
            cur[n] = dict(c, attempted_at=t, reachable=False)
    gone = removed_ids(hdir)
    legacy = (
        ever_verified(hdir)
        if any("acknowledged" not in r for r in list(prev.values()) + list(gone.values()))
        else set()
    )
    for n, c in cur.items():  # remember the last value that was determined, so unknown-then-new is still a change
        p = prev.get(n) or gone.get(n) or {}
        # kept by id, also across another card under this id; records written before the flag existed read the history
        was = bool(p.get("acknowledged")) or (
            "acknowledged" not in p and (n in legacy or last_value(p, "domain_claim") is True)
        )
        if other_url(p.get("url"), c.get("url")):
            p = {}  # another card under this id: nothing else is carried over from the old one
        kn = {k: (c[k] if c.get(k) is not None else last_value(p, k)) for k in CARRIED}
        c["known"] = {k: v for k, v in kn.items() if v is not None}
        # once its domain link was verified or its card cited its own profile, an agent has acknowledged its record,
        # for good: kept through removal, never cleared (a note for the other agent is never given to it again)
        c["acknowledged"] = bool(was or c.get("domain_claim") is True or c.get("citation") == "cited")
    return H.commit(hdir, date, S.RULES_VERSION, cur, diff(prev, cur, date, gone, at=removed_at), last)


def context(hdir, today=None, days=30):
    """Per agent: first_seen, last change per tracked field, changes in the window, events (newest first)
    and availability = days the card was reachable / days observed in the window."""
    out = defaultdict(
        lambda: {
            "first_seen": None,
            "current_since": None,
            "last_change": {},
            "changes_30d": 0,
            "events": [],
            "observed": 0,
            "reachable_days": 0,
        }
    )
    if not hdir or not os.path.isdir(hdir):
        return {}
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    since = (datetime.fromisoformat(today) - timedelta(days=days)).strftime("%Y-%m-%d")
    try:
        with open(os.path.join(hdir, "events.jsonl"), encoding="utf-8") as f:
            for l in f:
                if not l.strip():
                    continue
                e = json.loads(l)
                c = out[e["agent"]]
                if e["type"] == "url_changed":  # another card under this id: nothing older belongs to it
                    back = c["last_change"].get("reappeared") == e["date"]  # came back under a new URL the same day
                    c.update(
                        first_seen=e["date"],
                        last_change={"reappeared": e["date"]} if back else {},
                        changes_30d=0,
                        events=[],
                    )
                if e["type"] == "first_seen" and not c["first_seen"]:
                    c["first_seen"] = e["date"]
                if e["type"] in ("first_seen", "reappeared", "url_changed"):
                    c["current_since"] = e[
                        "date"
                    ]  # a card that came back, or another card under this id, starts a new period
                if e["type"] == "reappeared":
                    c["last_change"]["reappeared"] = e["date"]
                if e["type"].endswith("_changed"):
                    c["last_change"][e["type"][:-8]] = e["date"]
                    if e["date"] > since:
                        c["changes_30d"] += 1
                c["events"].append(e)
    except FileNotFoundError:
        pass
    snaps = (
        sorted(
            f[:-8]
            for f in os.listdir(os.path.join(hdir, "snapshots"))
            if f.endswith(".json.gz") and since < f[:-8] <= today
        )
        if os.path.isdir(os.path.join(hdir, "snapshots"))
        else []
    )
    for d in snaps:
        for n, r in ((H._read_gz(os.path.join(hdir, "snapshots", f"{d}.json.gz")) or {}).get("servers") or {}).items():
            if (r.get("attempted_at") or r.get("checked_at") or "")[:10] != d:
                continue  # not checked that day: a carried-over result is not an observation
            if out[n]["current_since"] and d < out[n]["current_since"]:
                continue  # before this card's current period (another card, or before a removal)
            out[n]["observed"] += 1
            out[n]["reachable_days"] += 1 if r.get("reachable") is True else 0
    for c in out.values():
        c["events"] = c["events"][::-1][:12]
    return dict(out)


class InvalidScan(SystemExit):
    """A readable scan that cannot supply a daily record."""


def require_scan(sigs, day):
    if not isinstance(sigs, dict) or not any(
        max(s.get(k) or "" for k in ("scanned_at", "attempted_at", "checked_at"))[:10] == day
        for s in sigs.values()
        if isinstance(s, dict)
    ):
        raise InvalidScan("no agent was checked on " + day + ": history not extended")
    if not snapshot(sigs, lambda host: host):
        raise InvalidScan("no usable agent cards on " + day + ": history not extended")


if __name__ == "__main__":
    if sys.argv[1] == "verify":
        bad = H.verify(sys.argv[2])
        print("\n".join(bad) or "history verified")
        sys.exit(1 if bad else 0)
    date = sys.argv[sys.argv.index("--date") + 1] if "--date" in sys.argv else None
    psl = sys.argv[sys.argv.index("--psl") + 1] if "--psl" in sys.argv else None
    psl = C.load_psl(psl) if psl and os.path.exists(psl) else None
    sigs = json.load(open(sys.argv[2]))
    day = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    require_scan(sigs, day)
    print(update(sys.argv[1], sigs, date, (lambda h: C.registrable(h, psl)) if psl else (lambda h: h)))
