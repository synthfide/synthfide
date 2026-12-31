"""Daily history of every scored server (kept on the mcp-data branch).

Layout under the history directory:
  snapshots/YYYY-MM-DD.json.gz   full daily record of every scored server
  latest.json.gz                 copy of the newest snapshot (for diffing)
  changes.json.gz                Registry baseline and 90 days of changes, separate from the score chain
  events.jsonl                   one line per change in the available days
  window.json                    verified private checkpoints, when a prefix has moved
  manifest.jsonl                 one line per day: file hash, event count, and a
                                 hash chain over all earlier days, so a rewritten
                                 past day breaks every later link.

A record holds the rules version, the 12 raw check results, score, version,
owner/repository and Registry status. Events are neutral facts ("version
changed", "check now met"), never judgements.

Usage: python history.py HISTORY_DIR registry.json signals.json [--date YYYY-MM-DD] [--score-at YYYY-MM-DDTHH:MM:SSZ]
                         [--trials-file PATH | --trials]
"""

import gzip, shutil
import zlib
import hashlib
import json
import os
import re
import sys
from datetime import date as date_cls, datetime, timezone

import before_install as BI
import changes as CH
import tool_list as TL
import score as S
from verify_daily import window

TRACKED = ("score", "version", "repository", "owner", "registry_status", "rules")


def record(entry, sig, now=None, osv=None, day=None, tools=None):
    r = S.evaluate(entry, sig, now)
    if r.get("score") is None:
        return None
    gh = (sig or {}).get("github") or {}
    meta = (entry.get("_meta") or {}).get("io.modelcontextprotocol.registry/official") or {}
    return {
        "rules": S.RULES_VERSION,
        "score": r["score"],
        "coverage": r.get("coverage"),
        "status": r["status"],
        "version": r.get("version"),
        "repository": r.get("repository"),
        "owner": gh.get("owner"),
        "registry_status": meta.get("status"),
        "checked_at": (sig or {}).get("checked_at"),
        "before": before(entry, sig, osv, day, tools),
    }


def before(entry, sig, osv, day=None, tools=None):
    """Per package way to install (type:name@version), the values read for it: the OSV record count of that exact version
    and whether that npm version declares install scripts, each with the day it was read. osv is only the read made
    for this day (the caller leaves out an older one), so an old read never counts as today's. Per readable remote address
    (remote:<hash of the address>), the fingerprint of the address's newest complete tool list and the UTC time it was
    read, with the changes the state holds (tool_list.ledger_record); diff() turns the new ones into events and they are
    not kept."""
    out = {}
    for f in BI.facts(entry, sig, osv):
        v = f["via"]
        if v["type"] == "remote" or not v.get("version"):
            continue
        rec = {}
        if f.get("vulnerabilities"):
            rec["osv"], rec["osv_at"] = f["vulnerabilities"]["count"], f["vulnerabilities"]["checked_at"]
        if f.get("install_scripts"):
            if f["install_scripts"].get("checked_at") == day:  # only a read made that day; an older one is carried
                rec["scripts"], rec["scripts_at"] = f["install_scripts"]["status"], day
        out[f"{v['type']}:{v['id']}@{v['version']}"] = rec  # kept even empty: carry() fills it for a way still declared
    s = entry.get("server") if isinstance(entry.get("server"), dict) else {}
    for r in s.get("remotes") if isinstance(s.get("remotes"), list) else []:
        u = TL.readable(r, s.get("name"))
        if not u:
            continue
        done = (((tools or {}).get("recorded") or {}).get(TL.key_of(u)) or {}).get(s.get("name"), "")
        rec = TL.ledger_record(TL.entry_of(r, tools, s.get("name")), s.get("name"), done)
        out["remote:" + TL.key_of(u)] = rec
    return out


def carry(prev, cur):
    """A value that could not be read today keeps the last value read for the same way to install, with its own date,
    so a failed read never looks like a change."""
    for n, c in cur.items():
        pb, cb = (prev.get(n) or {}).get("before"), c.get("before")
        if not isinstance(pb, dict) or not isinstance(cb, dict):
            continue
        for via, b in cb.items():
            a = pb.get(via) or {}
            if "tools" in a and "tools" in b and str(a.get("tools_at") or "") > str(b.get("tools_at") or ""):
                b["tools"], b["tools_at"] = a["tools"], a["tools_at"]  # an older read never replaces a newer one
            for k in ("osv", "scripts", "tools"):
                if k in a and k not in b:
                    b[k], b[k + "_at"] = a[k], a.get(k + "_at")
    for c in cur.values():
        if isinstance(c.get("before"), dict):
            c["before"] = {v: b for v, b in c["before"].items() if b}
    return cur


def osv_of_day(osv, day):
    """The OSV file only when it was read on this day; a read that failed leaves an older file, which is no observation
    of this day."""
    return osv if isinstance(osv, dict) and str(osv.get("checked_at") or "")[:10] == day else None


def snapshot(reg, sig, now=None, osv=None, day=None, tools=None):
    out = {}
    for e in reg:
        n = e["server"]["name"]
        if n in sig:
            rec = record(e, sig[n], now, osv, day, tools)
            if rec:
                out[n] = rec
    return out


def tools_recorded(hdir):
    """{(server, via): time of the newest tool-list change already in the history's events}: what the history itself
    has committed, whatever happened to any other copy of that progress."""
    out = {}
    for line in _read(os.path.join(hdir, "events.jsonl")).split(b"\n"):
        if b'"tools_changed"' in line:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("type") == "tools_changed":
                k = (e.get("server"), e.get("via"))
                out[k] = max(out.get(k, ""), str(e.get("at") or ""))
    return out


def tool_events(n, pb, cb, date, done=None):
    """Every change of a remote tool list the history has not recorded yet, each with its own two complete reads: the
    changes the state still holds that end after the newest list this record has (all of them while it has none) and
    after the newest change of this server and way already in the events (done: tools_recorded())."""
    ev = []
    for via, b in sorted((cb or {}).items()) if isinstance(cb, dict) else []:
        a = (pb or {}).get(via) if isinstance(pb, dict) else None
        since = str((a or {}).get("tools_at") or "") if "tools" in (a or {}) else ""
        since = max(since, (done or {}).get((n, via), ""))
        for ch in b.get("changes") or [] if isinstance(b, dict) else []:
            if isinstance(ch, list) and len(ch) == 4 and str(ch[1] or "") > since:
                ev.append(
                    {
                        "date": date,
                        "server": n,
                        "type": "tools_changed",
                        "via": via,
                        "from": ch[2],
                        "to": ch[3],
                        "since": ch[0],
                        "at": ch[1],
                    }
                )
    return ev


def diff(prev, cur, date, done=None):
    ev = []
    for n, c in cur.items():
        p = prev.get(n)
        ev += tool_events(n, (p or {}).get("before"), c.get("before"), date, done)
        if p is None:
            ev.append({"date": date, "server": n, "type": "first_seen", "score": c["score"]})
            continue
        for k in TRACKED:
            if p.get(k) != c.get(k):
                ev.append({"date": date, "server": n, "type": f"{k}_changed", "from": p.get(k), "to": c.get(k)})
        pb, cb = p.get("before"), c.get("before")
        if isinstance(pb, dict) and isinstance(
            cb, dict
        ):  # same way to install, both values read; a carried one is no news
            for via in sorted(set(pb) & set(cb)):
                a, b = pb[via], cb[via]
                for k in ("osv", "scripts"):
                    if k in a and k in b and b.get(k + "_at") == date and a[k] != b[k]:
                        ev.append(
                            {
                                "date": date,
                                "server": n,
                                "type": f"{k}_changed",
                                "via": via,
                                "from": a[k],
                                "to": b[k],
                                "since": a.get(k + "_at"),
                            }
                        )
        if p.get("rules") == c.get("rules"):
            for chk, st in c["status"].items():
                was = p["status"].get(chk)
                if was != st and S.U not in (was, st):  # only completed checks are history
                    ev.append({"date": date, "server": n, "type": "check_changed", "check": chk, "from": was, "to": st})
    for n in prev:
        if n not in cur:
            ev.append({"date": date, "server": n, "type": "no_longer_scored"})
    return ev


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _read_gz(path):
    try:
        with gzip.open(path, "rb") as f:
            return json.loads(f.read())
    except FileNotFoundError:
        return None


def _write_gz(path, data):
    # mtime=0 keeps the bytes (and so the hash) reproducible.
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
        f.write(data)


def _last_line(path):
    try:
        with open(path, encoding="utf-8") as f:
            lines = [l for l in f if l.strip()]
        return json.loads(lines[-1]) if lines else None
    except FileNotFoundError:
        return None


def removal_state(hdir, before=None):
    """Replay only identity transitions, starting at the retired prefix if present."""
    state = json.loads(_read(os.path.join(hdir, "removed.json")) or b"{}")
    for line in _read(os.path.join(hdir, "events.jsonl")).splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        if not e.get("agent") or (before and e["date"] >= before):
            continue
        if e.get("type") == "card_removed":
            last = e.get("last") or {}
            state[e["agent"]] = {"date": e["date"], "at": e.get("at"), "last": last}
        elif e.get("type") in ("first_seen", "reappeared"):
            state.pop(e["agent"], None)
    return state


def require_baseline(hdir, last, day):
    if last and last["date"] < day and not os.path.isfile(os.path.join(hdir, "latest.json.gz")):
        raise SystemExit(f"{day} pending / 缺少 {last['date']} 基线，尚未完成 {day}")


def recent_changes(hdir, today=None):
    doc = _read_gz(os.path.join(hdir, "changes.json.gz")) or {}
    return CH.recent(doc, today or datetime.now(timezone.utc).date().isoformat())


def _today():
    return datetime.now(timezone.utc).date().isoformat()


def _trial_day(exercises):
    stamps = []
    for group in exercises.values():
        needs_list = (
            group.get("connected")
            or group.get("listed") is not None
            or group.get("list_ms") is not None
            or group.get("list_at") is not None
        )
        previous_stop = None
        for row in group["results"]:
            stop = row.get("stopped_at")
            # A list can fail before any bytes are sent, leaving no duration.
            if (
                row["attempted"]
                or "completed_at" in row
                or stop not in ("initialize", "notifications/initialized", "retry_after")
            ):
                needs_list = True
            stamps.append(row.get("at"))
            # Only the first connection failure ran the call. Later questions inherit its stop.
            if (
                row["attempted"]
                or "completed_at" in row
                or stop == "answer"
                or (stop in ("connect", "tools/call") and stop != previous_stop)
            ):
                stamps.append(row.get("completed_at"))
            previous_stop = stop
        if needs_list:
            stamps.append(group.get("list_at"))
    if not stamps or not all(TL._is_ts(t) for t in stamps) or len({t[:10] for t in stamps}) != 1:
        raise ValueError("Exercises must share one UTC date. / 练习须在同一个 UTC 日期内完成。")
    return stamps[0][:10]


DATE_ERROR = "--trials only allows today's UTC date. / --trials 只允许使用 UTC 当天日期。"


def _trials_for_day(data, day):
    """The scan date is fixed. Missing or mixed-day evidence leaves just the exercises unverified."""
    import trials

    try:
        if _trial_day(data) == day and trials.complete_run(data):
            return data
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    print(f"{day}: Exercises not verified. / 练习未验证。", file=sys.stderr)
    return None


def _file_trials(path, day):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    return _trials_for_day(data, day)


def update(
    hdir, reg, sig, date=None, now=None, osv=None, tools=None, run_trials=False, trials_file=None, inputs_sha256=None
):
    if run_trials:
        if trials_file is not None:
            raise ValueError("Choose --trials or --trials-file. / 请选择 --trials 或 --trials-file。")
        today = _today()
        pinned = date is not None or now is not None
        date = date or (now.date().isoformat() if now else today)
        if date != today:
            raise ValueError(DATE_ERROR)
    elif date and now is None:  # date-only backfills keep their historical scoring time
        now = datetime.fromisoformat(date).replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    date = date or now.strftime("%Y-%m-%d")
    os.makedirs(os.path.join(hdir, "snapshots"), exist_ok=True)
    last = prepare(hdir)
    path = os.path.join(hdir, "changes.json.gz")
    staged = path + ".next"
    # A stop after the manifest was written leaves a complete, promotable file.
    if last and os.path.exists(staged) and _read_gz(staged)["date"] == last["date"]:
        os.replace(staged, path)
    if last and last["date"] >= date:
        return {"date": date, "skipped": True}
    exercises = _file_trials(trials_file, date) if trials_file is not None else None
    if run_trials:
        import trials

        exercises = trials.run(day=date if pinned else None) or None
        if exercises and pinned:
            exercises = _trials_for_day(exercises, date)
        elif exercises:
            actual = _trial_day(exercises)
            if not today <= actual <= _today():
                raise ValueError(DATE_ERROR)
            if actual != date:  # An unpinned live run may have waited for midnight.
                date, now = actual, datetime.now(timezone.utc)
        osv = osv_of_day(osv, date)
    prev = _read_gz(os.path.join(hdir, "latest.json.gz")) or {}
    cur = carry(prev, snapshot(reg, sig, now, osv, date, tools))
    ev = diff(prev, cur, date, tools_recorded(hdir))
    for c in cur.values():  # the changes became events; the record keeps the newest list and its time
        for b in (c.get("before") or {}).values():
            b.pop("changes", None)
    doc = CH.advance(_read_gz(path) or {}, reg, sig, tools, date)
    _write_atomic(staged, gzip.compress(_canon(doc), compresslevel=6, mtime=0))
    line = commit(hdir, date, S.RULES_VERSION, cur, ev, last, exercises, inputs_sha256)
    os.replace(staged, path)
    return line


def _step(name):
    """Where a test may stop a write (tests/test_gates.py Interrupted); does nothing otherwise."""


PENDING = "pending.json"  # written before a day's files change, removed once its manifest line is written


def _sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except FileNotFoundError:
        return None


def _fsync(path):
    # Windows needs a writable handle to flush the newly written file.
    fd = os.open(path, os.O_RDWR if os.name == "nt" else os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def commit(hdir, date, rules, cur, ev, last, exercises=None, inputs_sha256=None):
    """Write one day: snapshot, latest, events and the hash-chained manifest line (shared with agents/).
    A pending record is written first and removed last: the day, the chain and the byte sizes of manifest
    and events before the write, and the hash of the previous latest (kept as latest.json.gz.prev). recover()
    uses it to undo exactly this write if it stops partway, and nothing else."""
    if exercises is not None and _trial_day(exercises) != date:
        raise ValueError("Exercise and snapshot dates differ. / 练习日期与快照日期不一致。")
    man, evp, lat = (os.path.join(hdir, f) for f in ("manifest.jsonl", "events.jsonl", "latest.json.gz"))
    size = lambda p: os.path.getsize(p) if os.path.exists(p) else 0  # noqa: E731
    pend = {
        "date": date,
        "prev_chain": last["chain"] if last else "0" * 64,
        "manifest_size": size(man),
        "events_size": size(evp),
        "latest_sha256": _sha(lat),
    }
    if pend["latest_sha256"]:
        shutil.copyfile(lat, lat + ".prev")
        _fsync(lat + ".prev")
    _write_atomic(os.path.join(hdir, PENDING), json.dumps(pend, sort_keys=True).encode())
    _step("pending")
    doc = {"date": date, "rules": rules, "servers": cur}
    if inputs_sha256:
        doc["inputs_sha256"] = inputs_sha256
    if exercises is not None:
        doc["trials"] = exercises
    body = _canon(doc)
    snap = os.path.join(hdir, "snapshots", f"{date}.json.gz")
    _write_gz(snap, body)
    _fsync(snap)
    _step("snapshot")
    _write_gz(lat, _canon(cur))
    _fsync(lat)
    _step("latest")
    with open(evp, "a", encoding="utf-8") as f:
        for e in ev:
            f.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    _step("events")
    snap_hash = hashlib.sha256(body).hexdigest()
    ev_hash = hashlib.sha256(b"".join(_canon(e) for e in ev)).hexdigest()
    prev_chain = pend["prev_chain"]
    chain = hashlib.sha256(f"{prev_chain}|{date}|{snap_hash}|{ev_hash}".encode()).hexdigest()
    line = {
        "date": date,
        "servers": len(cur),
        "events": len(ev),
        "snapshot_sha256": snap_hash,
        "events_sha256": ev_hash,
        "prev": prev_chain,
        "chain": chain,
        "rules": rules,
    }
    with open(man, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    _step("manifest")
    os.remove(os.path.join(hdir, PENDING))  # the day is complete
    _step("cleared")
    if os.path.exists(lat + ".prev"):
        os.remove(lat + ".prev")
    return line


def _write_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _is_date(v):
    try:
        return isinstance(v, str) and date_cls.fromisoformat(v).isoformat() == v
    except ValueError:
        return False


def _is_hash(v):
    return isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) is not None


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return b""


def _pending_problem(hdir, pend):
    """Why a pending record cannot be trusted to undo a write (None when it can). The history it names as
    "before the write" must itself verify completely: the manifest up to the recorded size, the events up to
    the recorded size (day by day, count and hash), every snapshot of those days, and the recorded copy of
    latest; the day must be later than all of them; whatever lies past the recorded sizes must belong to it."""
    try:
        return _pending_check(hdir, pend)
    except Exception as e:  # a record that does not even read as expected is untrusted, never a crash
        return f"pending record unreadable ({type(e).__name__})"


def _pending_check(hdir, pend):
    want = {"date": str, "prev_chain": str, "manifest_size": int, "events_size": int}
    if (
        not isinstance(pend, dict)
        or any(not isinstance(pend.get(k), t) or isinstance(pend.get(k), bool) for k, t in want.items())
        or "latest_sha256" not in pend
    ):
        return "pending record incomplete"
    if (
        not _is_date(pend["date"])
        or not _is_hash(pend["prev_chain"])
        or pend["manifest_size"] < 0
        or pend["events_size"] < 0
    ):
        return "pending record malformed"
    man, evp, lat = (os.path.join(hdir, f) for f in ("manifest.jsonl", "events.jsonl", "latest.json.gz"))
    raw, evraw = _read(man), _read(evp)
    if len(raw) < pend["manifest_size"] or len(evraw) < pend["events_size"]:
        return "files shorter than the pending record says"
    head, evhead = raw[: pend["manifest_size"]], evraw[: pend["events_size"]]
    if not head:  # the first day: nothing came before it, so nothing but this day's own files may exist
        sd = os.path.join(hdir, "snapshots")
        others = [f for f in (os.listdir(sd) if os.path.isdir(sd) else []) if f != f"{pend['date']}.json.gz"]
        if (
            pend["prev_chain"] != "0" * 64
            or pend["latest_sha256"] is not None
            or evhead
            or others
            or os.path.exists(lat + ".prev")
        ):
            return "pending record does not match an empty history"
    else:
        if not _is_hash(pend["latest_sha256"]):
            return "pending record malformed"
        copy = (
            lat + ".prev"
            if _sha(lat + ".prev") == pend["latest_sha256"]
            else lat
            if _sha(lat) == pend["latest_sha256"]
            else None
        )
        if not copy:
            return "no intact copy of the previous latest"
        lines = _manifest_lines(head)
        if lines is None:
            return "manifest before the write is unreadable"
        if lines[-1].get("chain") != pend["prev_chain"]:
            return "pending record does not follow the last finished day"
        if any(m["date"] >= pend["date"] for m in lines):
            return "pending record names a finished day"
        bad = _check(hdir, head, evhead, _read_gz(copy), skip={pend["date"]})
        if bad:
            return "history before the write does not verify: " + bad[0]
    for l in evraw[pend["events_size"] :].split(b"\n")[:-1]:  # complete lines past the record belong to this day only
        if json.loads(l).get("date") != pend["date"]:
            return "events past the pending record belong to another day"
    return None


def _manifest_lines(raw):
    """Manifest lines as dicts with a valid date, or None. Blank lines are damage, not padding."""
    if not raw.endswith(b"\n"):
        return None
    lines = []
    for l in raw[:-1].split(b"\n"):
        try:
            m = json.loads(l)
        except ValueError:
            return None
        if not isinstance(m, dict) or not _is_date(m.get("date")):
            return None
        lines.append(m)
    return lines


def recover(hdir):
    """Undo a day whose write stopped partway, and nothing else. Only a pending record whose earlier history
    verifies (see _pending_problem) allows any change. Then three cases:
      finished    the day's manifest line is complete and the whole history verifies: only the record goes;
      unfinished  nothing, or only part of one line, was added to the manifest: manifest and events go back
                  to their recorded sizes, that day's snapshot goes, latest goes back to its recorded copy;
      undecided   anything else: every file stays as it is and verify() reports the history.
    Running it again after it stops is safe."""
    pp, man, evp, lat = (os.path.join(hdir, f) for f in (PENDING, "manifest.jsonl", "events.jsonl", "latest.json.gz"))
    if not os.path.exists(pp):
        if os.path.exists(lat + ".prev"):  # a finished write stopped before removing its backup copy
            os.remove(lat + ".prev")
            return ["backup of the previous latest removed"]
        return []
    try:
        pend = json.loads(_read(pp))
    except ValueError:
        return []
    if _pending_problem(hdir, pend):
        return []  # verify() reports the pending record; every file stays as it is
    date = pend["date"]
    tail = _read(man)[pend["manifest_size"] :]
    if b"\n" in tail:  # a whole line was written: finished only if it is exactly this day's line and all verifies
        if tail.count(b"\n") != 1 or not tail.endswith(b"\n"):
            return []
        try:
            m = json.loads(tail)
            if (
                not isinstance(m, dict)
                or m.get("date") != date
                or m.get("prev") != pend["prev_chain"]
                or _check(hdir, _read(man), _read(evp), _read_gz(lat))
            ):
                return []
        except Exception:  # a file that does not even read (a broken gzip, bad JSON) decides nothing
            return []
        os.remove(
            pp
        )  # same order as commit(): the record first, then the backup (removed alone when no record is left)
        _step("confirm pending")
        if os.path.exists(lat + ".prev"):
            os.remove(lat + ".prev")
        return ["finished write confirmed"]
    done = []
    for path, n in ((man, pend["manifest_size"]), (evp, pend["events_size"])):
        if os.path.exists(path) and os.path.getsize(path) > n:
            with open(path, "r+b") as f:
                f.truncate(n)
                f.flush()
                os.fsync(f.fileno())
            done.append(f"{os.path.basename(path)} cut back to before {date}")
            _step("undo " + os.path.basename(path))
        if n == 0 and os.path.exists(path):
            os.remove(path)  # the first day: no history yet (also when a run stopped right after cutting it)
    snap = os.path.join(hdir, "snapshots", f"{date}.json.gz")
    if os.path.exists(snap):
        os.remove(snap)
        done.append(f"snapshot {date} removed")
        _step("undo snapshot")
    if pend["latest_sha256"] and _sha(lat) != pend["latest_sha256"]:
        os.replace(lat + ".prev", lat)
        done.append("latest.json.gz restored")
        _step("undo latest")
    elif not pend["latest_sha256"] and os.path.exists(lat):
        os.remove(lat)
        done.append("latest.json.gz removed")
    if os.path.exists(lat + ".prev"):
        os.remove(lat + ".prev")
    os.remove(pp)
    return done or ["nothing had been written"]


def prepare(hdir):
    """Before any history is extended (agents and MCP alike): roll back an unfinished write, then require the
    whole history to verify. Returns the manifest's last line (None for a new history); stops otherwise."""
    undone = recover(hdir)
    if undone:
        print("recovered:", "; ".join(undone), file=sys.stderr)
    if os.path.exists(os.path.join(hdir, "manifest.jsonl")) or leftovers(hdir):
        bad = verify(hdir)
        if bad:
            raise SystemExit("history does not verify: " + "; ".join(bad[:5]))
    return _last_line(os.path.join(hdir, "manifest.jsonl"))


def leftovers(hdir):
    """History files present without a manifest: never read as an empty history."""
    sd = os.path.join(hdir, "snapshots")
    return [
        f
        for f in ("latest.json.gz", "events.jsonl", PENDING)
        if os.path.exists(os.path.join(hdir, f)) and (f == PENDING or os.path.getsize(os.path.join(hdir, f)))
    ] + (["snapshots"] if os.path.isdir(sd) and os.listdir(sd) else [])


def verify(hdir):
    """Recompute every manifest link from the stored snapshots and events. Returns list of problems."""
    try:
        return _verify(hdir)
    except Exception as e:  # damage that does not even parse is a problem to report, never a crash
        return [f"history unreadable ({type(e).__name__})"]


def _verify(hdir):
    if os.path.exists(os.path.join(hdir, PENDING)):
        return ["a write was stopped partway (pending.json): run the history update to roll it back"]
    man = os.path.join(hdir, "manifest.jsonl")
    if not os.path.exists(man):
        return ["manifest missing"]
    return _check(
        hdir, _read(man), _read(os.path.join(hdir, "events.jsonl")), _read_gz(os.path.join(hdir, "latest.json.gz"))
    )


def _check(hdir, man_raw, ev_raw, latest, skip=()):
    """Problems with a history given as manifest bytes, events bytes and the latest record; snapshots are read
    from hdir. `skip` names days whose snapshot file may exist beyond the manifest (a write in progress)."""
    from collections import defaultdict

    bad, prev = [], "0" * 64
    if not man_raw:
        return ["manifest empty"]
    for f, raw in (
        ("manifest.jsonl", man_raw),
        ("events.jsonl", ev_raw),
    ):  # the next append must start on a line of its own
        if raw and not raw.endswith(b"\n"):
            bad.append(f"{f} does not end with a line break")
    lines = _manifest_lines(man_raw if man_raw.endswith(b"\n") else man_raw + b"\n")
    if lines is None:
        return bad + ["manifest unreadable"]
    if [m["date"] for m in lines] != sorted({m["date"] for m in lines}):
        bad.append("manifest days out of order or repeated")
    events = defaultdict(list)
    for l in ev_raw.split(b"\n"):
        if l.strip():
            e = json.loads(l)
            events[e.get("date")].append(e)
    marker = os.path.join(hdir, "window.json")
    cutoff = window(_read(marker))[-1]["before"] if os.path.exists(marker) else ""
    dates = {m["date"] for m in lines if m["date"] >= cutoff}
    for d in sorted(set(events) - dates):
        bad.append(f"{d}: events without a manifest entry")
    for m in lines:
        if m["prev"] != prev:
            bad.append(f"{m['date']}: chain broken")
        want = hashlib.sha256(
            f"{m['prev']}|{m['date']}|{m['snapshot_sha256']}|{m['events_sha256']}".encode()
        ).hexdigest()
        if want != m["chain"]:
            bad.append(f"{m['date']}: chain hash differs")
        prev = m["chain"]
        if m["date"] < cutoff:
            continue
        p = os.path.join(hdir, "snapshots", f"{m['date']}.json.gz")
        try:
            with gzip.open(p, "rb") as f:
                body = f.read()
            h = hashlib.sha256(body).hexdigest()
            doc = json.loads(body)
            if len(doc.get("servers", {})) != m.get("servers"):
                bad.append(f"{m['date']}: server count differs")
            if doc.get("date") != m["date"] or doc.get("rules") != m.get("rules"):
                bad.append(f"{m['date']}: day or rules differ from the snapshot")  # rules is outside the chain hash
        except FileNotFoundError:
            bad.append(f"{m['date']}: snapshot missing")
            h = None
        if h and h != m["snapshot_sha256"]:
            bad.append(f"{m['date']}: snapshot hash differs")
        ev = events.get(m["date"], [])
        if (
            len(ev) != m.get("events")
            or hashlib.sha256(b"".join(_canon(e) for e in ev)).hexdigest() != m["events_sha256"]
        ):
            bad.append(f"{m['date']}: events differ")
    last = lines[-1]["date"]
    snap = _read_gz(os.path.join(hdir, "snapshots", f"{last}.json.gz")) or {}
    if latest != snap.get("servers"):
        bad.append(f"latest.json.gz differs from the {last} snapshot")
    directory = os.path.join(hdir, "snapshots")
    extra = sorted(
        {f[:-8] for f in (os.listdir(directory) if os.path.isdir(directory) else []) if f.endswith(".json.gz")}
        - dates
        - set(skip)
    )
    bad += [f"{d}: snapshot not in the manifest" for d in extra]
    return bad


def context(hdir, today=None, days=None, trial_days=None):
    """For every server in the newest snapshot: weekly score change (or None) and the number of
    consecutive daily records at 100 under the current rules (or None when there is no history).
    The streak is counted up to `days` + 1 records (31 by default), which is all the Diamond rule needs."""
    from datetime import date as D, timedelta

    days = days or S.DIAMOND_DAYS
    try:  # only days recorded in the manifest count (a stray snapshot file is ignored)
        snaps = sorted(
            {json.loads(l)["date"] for l in open(os.path.join(hdir, "manifest.jsonl"), encoding="utf-8") if l.strip()}
        )
    except FileNotFoundError:
        snaps = []
    if not snaps:
        return {}
    last = snaps[-1]
    t = D.fromisoformat(today or last)
    by_date = {}
    for k in range(days + 1):
        dd = (t - timedelta(days=k)).isoformat()
        if dd in snaps:
            try:  # a day whose file cannot be read is left out, like a day not recorded
                doc = _read_gz(os.path.join(hdir, "snapshots", f"{dd}.json.gz")) or {}
                by_date[dd] = doc.get("servers", {})
                # Earlier exercises give context to a verified run. They cannot stand in for a missing one.
                if trial_days is not None and doc.get("trials") and (k == 0 or t.isoformat() in trial_days):
                    trial_days[dd] = doc["trials"]
            except (OSError, ValueError, EOFError, zlib.error):
                continue
    cur = by_date.get(t.isoformat()) or {}
    week = by_date.get((t - timedelta(days=7)).isoformat())
    out = {}
    for n, c in cur.items():
        delta = week_score = None
        if week and n in week and week[n].get("rules") == c.get("rules"):
            delta, week_score = c["score"] - week[n]["score"], week[n]["score"]
        streak = 0
        for k in range(days + 1):
            rec = by_date.get((t - timedelta(days=k)).isoformat(), {}).get(n)
            if not rec or rec.get("score") != 100 or rec.get("rules") != c.get("rules"):
                break
            streak += 1
        out[n] = {"delta": delta, "streak": streak, "week_score": week_score, "rules": c.get("rules")}
    return out


def events_by_server(hdir, limit=12):
    """Newest events per server (oldest first within each list), read in one pass."""
    from collections import defaultdict, deque

    out = defaultdict(lambda: deque(maxlen=limit))
    try:
        with open(os.path.join(hdir, "events.jsonl"), encoding="utf-8") as f:
            for line in f:
                e = json.loads(line)
                out[e["server"]].append(e)
    except FileNotFoundError:
        pass
    return {k: list(v) for k, v in out.items()}


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "verify":
        probs = verify(a[1])
        print("\n".join(probs) or "ok")
        sys.exit(1 if probs else 0)
    date, osv = None, None
    run_trials = "--trials" in a
    if run_trials:
        a.remove("--trials")
    if "--date" in a:
        i = a.index("--date")
        if i + 1 == len(a) or (run_trials and a[i + 1] != _today()):
            raise SystemExit(DATE_ERROR if run_trials else "--date YYYY-MM-DD")
        date = a[i + 1]
        del a[i : i + 2]
    if "--osv" in a:  # public vulnerability records (before_install.py osv); a file that cannot be read records none
        i = a.index("--osv")
        try:
            osv = json.load(open(a[i + 1], encoding="utf-8"))
        except (OSError, ValueError):
            osv = None
        del a[i : i + 2]
    tools = None
    if "--tools" in a:  # the state of remote tool lists (tool_list.py read); none when it is missing or not valid
        i = a.index("--tools")
        try:
            tools = TL.load_state(a[i + 1], TL.now_ts())
        except (TL.BadState, FileNotFoundError):
            tools = None
        del a[i : i + 2]
    trials_file = None
    if "--trials-file" in a:
        i = a.index("--trials-file")
        if run_trials or i + 1 == len(a):
            raise SystemExit("Choose --trials or --trials-file PATH. / 请选择 --trials 或 --trials-file 路径。")
        trials_file = a[i + 1]
        del a[i : i + 2]
    now = None
    if "--score-at" in a:
        i = a.index("--score-at")
        now = S.scoring_time(a[i + 1])
        del a[i : i + 2]
    inputs_sha256 = None
    if "--scan-inputs" in a:
        i = a.index("--scan-inputs")
        with open(a[i + 1], "rb") as source:
            inputs_sha256 = hashlib.file_digest(source, "sha256").hexdigest()
        del a[i : i + 2]
    hdir, regp, sigp = a
    reg = json.load(open(regp, encoding="utf-8"))
    reg = reg if isinstance(reg, list) else reg.get("servers", reg)
    sig = json.load(open(sigp, encoding="utf-8"))
    if not run_trials:
        if not date:
            now = now or datetime.now(timezone.utc)
            date = now.date().isoformat()
        osv = osv_of_day(osv, date)
    print(
        json.dumps(
            update(
                hdir,
                reg,
                sig,
                date,
                now=now,
                osv=osv,
                tools=tools,
                run_trials=run_trials,
                trials_file=trials_file,
                inputs_sha256=inputs_sha256,
            )
        )
    )
