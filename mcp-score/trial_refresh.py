"""Refresh only the last UTC day's exercises in an unpublished ledger worktree."""

import hashlib
import json
import shutil
import sys
from pathlib import Path

import due
import history as H
import verify_daily as V


def require_today(ledger, day):
    if day != H._today():
        raise ValueError(H.DATE_ERROR)
    marker = ledger / "last-full-success.json"
    if not marker.is_file() or due.done_day(marker.read_bytes()) != day:
        raise ValueError(f"trials_only: no completed full run for {day} UTC / 当天还没有完成 full，请先运行 full。")
    folder = ledger / "history"
    head = H._last_line(folder / "manifest.jsonl")
    if not head or head["date"] != day:
        raise ValueError(f"trials_only: daily history does not end on {day} UTC")
    records = V.chain((ledger / "archive/chain.jsonl").read_bytes())
    if next(reversed(records)) != day or not records[day]["key_sha256"]:
        raise ValueError(f"trials_only: missing signed archive head for {day} UTC")
    problems = H.verify(folder)
    if problems:
        raise ValueError(problems)
    V.verify(day, ledger)


def refresh(ledger, work, day, results):
    require_today(ledger, day)
    exercises = H._file_trials(results, day)
    if not exercises:
        raise ValueError("trials_only: no complete same-day exercise results, keeping the signed record")
    folder = ledger / "history"
    snapshot = f"snapshots/{day}.json.gz"
    doc = H._read_gz(folder / snapshot)
    doc["trials"] = exercises
    body = H._canon(doc)
    lines = (folder / "manifest.jsonl").read_bytes().splitlines(keepends=True)
    head = json.loads(lines.pop())
    head["snapshot_sha256"] = hashlib.sha256(body).hexdigest()
    link = f"{head['prev']}|{day}|{head['snapshot_sha256']}|{head['events_sha256']}"
    head["chain"] = hashlib.sha256(link.encode()).hexdigest()
    H._write_gz(work / snapshot, body)
    (work / "manifest.jsonl").write_bytes(b"".join(lines) + (json.dumps(head, sort_keys=True) + "\n").encode())
    # Keep events, latest, changes and the public retention window byte-for-byte.
    for name in (snapshot, "manifest.jsonl"):
        shutil.copyfile(work / name, folder / name)
    problems = H.verify(folder)
    if problems:
        raise ValueError(problems)

    # Remove only the verified head in the local staging area. The normal
    # append signs the new history revision before either change is pushed.
    archive = ledger / "archive"
    index = archive / "chain.jsonl"
    version = V.digest((archive / (day + ".json")).read_bytes())
    saved = archive / "versions" / version
    saved.mkdir(parents=True)
    for name in ("chain.jsonl", V.PUBLIC):
        shutil.copyfile(archive / name, saved / name)
    with (archive / "versions.jsonl").open("ab") as stream:
        stream.write(V.encode({"date": day, "version": version, "chain": V.digest(index.read_bytes())}))
    prefix = index.read_bytes().splitlines(keepends=True)[:-1]
    if prefix:
        index.write_bytes(b"".join(prefix))
    else:
        index.unlink()
    for suffix in ("", ".sig", ".ots", V.TSR, V.CERTS, V.REKOR):
        path = archive / (day + ".json" + suffix)
        if path.exists():
            path.rename(saved / path.name)


if __name__ == "__main__":
    root, day, *args = sys.argv[1:]
    if args:
        refresh(Path(root), Path(args[0]), day, Path(args[1]))
    else:
        require_today(Path(root), day)
