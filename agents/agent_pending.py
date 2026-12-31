"""Keep dates and encrypted scan references until their history is published."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import date, timedelta

import agent_history as AH
import cache_crypt


def waiting(path):
    return json.loads(path.read_bytes()) if path.exists() else {}


def reference(run, attempt, digest):
    if int(run) <= 0 or int(attempt) <= 0 or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("Incomplete scan reference / 扫描来源不完整")
    return {"run": int(run), "attempt": int(attempt), "sha256": digest}


def read_scan(sealed, day):
    with tempfile.TemporaryDirectory() as tmp:
        plain = Path(tmp, "agents.json")
        cache_crypt.main(["cache_crypt", "open", str(sealed), str(plain)])
        if not plain.exists():
            raise SystemExit(f"{day} pending / 扫描无法解密")
        signals = json.loads(plain.read_bytes())
        AH.require_scan(signals, day)
        return signals


def invalid(path, day, item):
    evidence = path.with_name("invalid-scans.jsonl")
    evidence.parent.mkdir(parents=True, exist_ok=True)
    with evidence.open("ab") as stream:
        stream.write(AH.H._canon({"date": day, **item}) + b"\n")


def defer(path, scan, sealed=None, *, source=None):
    queue = waiting(path)
    day = date.fromisoformat(scan)
    if sealed is not None:
        source = (
            os.environ["GITHUB_RUN_ID"],
            os.environ["GITHUB_RUN_ATTEMPT"],
            hashlib.sha256(sealed.read_bytes()).hexdigest(),
        )
        try:
            read_scan(sealed, scan)
        except AH.InvalidScan:
            invalid(path, scan, reference(*source))
            raise
    if source is not None:
        # "checked" covers the date and readable cards only. Earlier pending days
        # can still change which cards count when this day reaches the history.
        candidate = dict(reference(*source), checked=True)
        previous = queue.get(scan, {})
        if previous.get("sha256") and not previous.get("checked"):
            with tempfile.TemporaryDirectory() as tmp:
                original = fetch_original(scan, previous, Path(tmp))
                try:
                    read_scan(original, scan)
                except AH.InvalidScan:
                    invalid(path, scan, previous)
                    previous = {}
                else:
                    previous["checked"] = True
        if not previous.get("sha256"):
            queue[scan] = candidate
        else:
            # Only replay has the restored history. Keep the first reference
            # intact and retain distinct retries even if this queue has no history beside it.
            choices = previous.get("alternatives", [])
            if not any(item["sha256"] == candidate["sha256"] for item in [previous, *choices]):
                previous["alternatives"] = [*choices, candidate]
    else:
        day -= timedelta(days=1)
        last = AH.H._last_line(path.parent / "history/manifest.jsonl")
        first = date.fromisoformat(last["date"]) + timedelta(days=1) if last else day
        while first <= day:
            queue[first.isoformat()] = {}
            first += timedelta(days=1)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(AH.H._canon(queue) + b"\n")
    if source is not None and sealed is None:
        return
    message = f"{path.parent.name} pending / 尚未完成 " + ", ".join(sorted(queue))
    print("::error::" + message)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            print(message, file=out)


def fetch_original(day, item, folder):
    name = f"agent-pending-{int(item['attempt'])}"
    subprocess.run(["gh", "run", "download", str(int(item["run"])), "-n", name, "-D", str(folder)], check=True)
    sealed = folder / "agents.json.sealed"
    if hashlib.sha256(sealed.read_bytes()).hexdigest() != item["sha256"]:
        raise SystemExit(f"{day} pending / 扫描文件不符")
    if (folder / "agents.json").exists():
        raise SystemExit(f"{day} pending / 扫描附件异常")
    return sealed


def recover(path, scan, dest):
    item = waiting(path)[scan]
    with tempfile.TemporaryDirectory() as tmp:
        sealed = fetch_original(scan, item, Path(tmp))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(sealed.read_bytes())


def record_day(path, work, day, item, registrable, today=None):
    """Try the saved readings in order against the history through the previous day."""
    if not item and today is not None:
        signals = json.loads(today.read_bytes())
        AH.require_scan(signals, day)
        return AH.update(work, signals, day, registrable)

    first = item.copy()
    alternatives = first.pop("alternatives", [])
    for index, choice in enumerate([first, *alternatives]):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                signals = read_scan(fetch_original(day, choice, Path(tmp)), day)
            result = AH.update(work, signals, day, registrable)
        except AH.InvalidScan:
            invalid(path, day, choice)
            if today is not None and index == len(alternatives):
                raise
            continue
        if today is not None:
            # Build profiles from the reading that supplied today's record.
            today.write_bytes(AH.H._canon(signals) + b"\n")
        return result


def replay(path, work, scan, psl, today=None):
    queue = waiting(path)
    if not queue and today is None:
        return
    last = AH.H.prepare(work)
    AH.H.require_baseline(work, last, scan)
    suffixes = AH.C.load_psl(psl) if psl.is_file() else None
    registrable = (lambda h: AH.C.registrable(h, suffixes)) if suffixes else (lambda h: h)
    for day, item in sorted(queue.items()):
        if day == scan or (last and day <= last["date"]):
            continue
        if not AH.H._is_date(day) or day > scan or not item.get("sha256"):
            raise SystemExit(f"{day} pending / 当日扫描不可用")
        last = record_day(path, work, day, item, registrable) or last
    if today is not None:
        record_day(path, work, scan, queue.get(scan, {}), registrable, today)


if __name__ == "__main__":
    action, path, scan, *args = sys.argv[1:]
    if action == "check":
        AH.require_scan(json.loads(Path(path).read_bytes()), scan)
    elif action == "remember":
        defer(Path(path), scan, source=args)
    elif action == "defer":
        defer(Path(path), scan, Path(args[0]) if args else None)
    elif action == "recover":
        recover(Path(path), scan, Path(args[0]))
    elif action == "replay":
        work, psl = args
        replay(Path(path), Path(work), scan, Path(psl))
    elif action == "record":
        import argparse

        parser = argparse.ArgumentParser()
        parser.add_argument("work", type=Path)
        parser.add_argument("today", type=Path)
        parser.add_argument("--psl", type=Path, required=True)
        options = parser.parse_args(args)
        replay(Path(path), options.work, scan, options.psl, options.today)
    else:
        raise SystemExit("unknown action")
