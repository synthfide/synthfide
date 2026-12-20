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


def defer(path, scan, sealed=None):
    queue = waiting(path)
    day = date.fromisoformat(scan)
    if sealed is None:
        day -= timedelta(days=1)
        last = AH.H._last_line(path.parent / "history/manifest.jsonl")
        first = date.fromisoformat(last["date"]) + timedelta(days=1) if last else day
        while first <= day:
            queue[first.isoformat()] = {}
            first += timedelta(days=1)
    elif sealed.exists() or scan not in queue:
        queue[scan] = {"run": int(os.environ["GITHUB_RUN_ID"]), "attempt": int(os.environ["GITHUB_RUN_ATTEMPT"]),
                       "sha256": hashlib.sha256(sealed.read_bytes()).hexdigest() if sealed.exists() else None}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(AH.H._canon(queue) + b"\n")
    message = f"{path.parent.name} pending / 尚未完成 " + ", ".join(sorted(queue))
    print("::error::" + message)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            print(message, file=out)


def replay(path, work, scan, psl):
    queue = waiting(path)
    if not queue:
        return
    last = AH.H.prepare(work)
    AH.H.require_baseline(work, last, scan)
    suffixes = AH.C.load_psl(psl) if psl.is_file() else None
    for day, item in sorted(queue.items()):
        if day == scan or (last and day <= last["date"]):
            continue
        if not AH.H._is_date(day) or day > scan or not item["sha256"]:
            raise SystemExit(f"{day} pending / 当日扫描不可用")
        with tempfile.TemporaryDirectory() as tmp:
            name = f"agent-pending-{int(item['attempt'])}"
            subprocess.run(["gh", "run", "download", str(int(item["run"])), "-n", name, "-D", tmp], check=True)
            sealed = Path(tmp, "agents.json.sealed")
            plain = Path(tmp, "agents.json")
            if hashlib.sha256(sealed.read_bytes()).hexdigest() != item["sha256"]:
                raise SystemExit(f"{day} pending / 扫描文件不符")
            if plain.exists():
                raise SystemExit(f"{day} pending / 扫描附件异常")
            cache_crypt.main(["cache_crypt", "open", str(sealed), str(plain)])
            if not plain.exists():
                raise SystemExit(f"{day} pending / 扫描无法解密")
            signals = json.loads(plain.read_bytes())
            AH.require_scan(signals, day)
            last = AH.update(work, signals, day, (lambda h: AH.C.registrable(h, suffixes)) if suffixes else (lambda h: h))


if __name__ == "__main__":
    action, path, scan, *args = sys.argv[1:]
    if action == "defer":
        defer(Path(path), scan, Path(args[0]) if args else None)
    elif action == "replay":
        replay(Path(path), Path(args[0]), scan, Path(args[1]))
    else:
        raise SystemExit("unknown action")
