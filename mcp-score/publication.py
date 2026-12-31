"""Bind a build to the scan that supplied the signed day."""

import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import score
import verify_daily as V

INPUTS = ("registry.json", "signals.json", "osv.json", "sources/lists.json", "sources/mcpso.json", "tools-kept.json.gz")


def fingerprints(folder):
    return {
        name: V.file_digest((folder / name).open("rb"))
        for name in INPUTS
        if name in INPUTS[:2] or (folder / name).is_file()
    }


def head(ledger):
    records = V.chain((ledger / "archive/chain.jsonl").read_bytes())
    return records[next(reversed(records))]


def sources(run, attempt, producers, files):
    jobs = {"registry", "scan"}
    if "osv.json" in files:
        jobs.add("osv")
    return {job: {"run": int(run), "attempt": int(producers[job])} for job in sorted(jobs)} | {
        "settle": {"run": int(run), "attempt": int(attempt)}
    }


def bind(ledger, data, day, at, producers):
    V.valid_day(day)
    score.scoring_time(at)
    run, attempt = int(os.environ["GITHUB_RUN_ID"]), int(os.environ["GITHUB_RUN_ATTEMPT"])
    files = fingerprints(data)
    record = {
        "day": day,
        "score_at": at,
        "rules": score.RULES_VERSION,
        "files": files,
        "producers": sources(run, attempt, producers, files),
    }
    raw = V.encode(record)
    (ledger / "rebuild.json").write_bytes(raw)
    return V.digest(raw)


def binding(ledger, day):
    raw = (ledger / "rebuild.json").read_bytes()
    entry = head(ledger)
    V.valid_day(day)
    snapshot = (ledger / f"history/snapshots/{day}.json.gz").read_bytes()
    return check_binding(raw, day, entry, snapshot)


def check_binding(raw, day, entry, snapshot):
    record = json.loads(raw)
    name = f"snapshots/{day}.json.gz"
    if (
        not set(INPUTS[:2]) <= record["files"].keys() <= set(INPUTS)
        or day != record["day"]
        or day != entry["date"]
        or V.digest(snapshot) != entry["files"][name]
        or json.loads(gzip.decompress(snapshot)).get("inputs_sha256") != V.digest(raw)
        or record["rules"] != score.RULES_VERSION
        or entry["rules"] != record["rules"]
    ):
        raise ValueError("Scan does not match the signed day / 扫描与签名记录不符")
    score.scoring_time(record["score_at"])
    jobs = record["producers"]
    run, attempt = jobs["settle"]["run"], jobs["settle"]["attempt"]
    if (
        jobs != sources(run, attempt, {k: v["attempt"] for k, v in jobs.items()}, record["files"])
        or run <= 0
        or any(not 0 < v["attempt"] <= attempt for v in jobs.values())
    ):
        raise ValueError("Invalid scan reference / 扫描来源有误")
    return record


def private_inputs(ledger, record, folder, *, save_from=None):
    import rebuild_store

    key = os.environ.get("LEDGER_PRIVATE_KEY", "")
    if not key and save_from is None:
        return False
    return rebuild_store.transfer(
        key, V.digest((ledger / "rebuild.json").read_bytes()), record["files"], folder, save_from=save_from
    )


def require_target(ledger, target):
    if target and V.digest((ledger / "archive/chain.jsonl").read_bytes()) != target:
        raise ValueError("Requested daily list differs / 指定的每日清单不符")


def restore(ledger, data, day, target=""):
    require_target(ledger, target)
    record = binding(ledger, day)
    producer = record["producers"]["settle"]
    if os.getenv("TRIALS_ONLY") == "true":
        completed = json.loads((ledger / "last-full-success.json").read_bytes())
        if completed["day"] != day or any(completed.get(k) != v for k, v in producer.items()):
            raise ValueError("Completed scan differs / 完成记录与原始扫描不符")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if not private_inputs(ledger, record, folder):
            # Earlier scans may still have only their original workflow attachment.
            subprocess.run(
                ["gh", "run", "download", str(producer["run"]), "-n", f"rebuild-{producer['attempt']}", "-D", tmp],
                check=True,
            )
        if fingerprints(folder) != record["files"]:
            raise ValueError("Scan files differ / 扫描文件内容不符")
        for name in INPUTS:
            dest = data / name
            if name in record["files"]:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(folder / name, dest)
            else:
                dest.unlink(missing_ok=True)
    return record["score_at"]


def check_scores(ledger, site):
    entry = head(ledger)
    latest = (ledger / "history/latest.json.gz").read_bytes()
    if V.digest(latest) != entry["files"]["latest.json.gz"] or entry["rules"] != score.RULES_VERSION:
        raise ValueError("Signed scores differ / 签名记录中的评分不符")
    expected = json.loads(gzip.decompress(latest))
    api = site / "mcp/api"
    rows = json.loads((api / "index.json").read_bytes())["servers"]
    if {r[0]: r[2] for r in rows if r[2] is not None} != {n: r["score"] for n, r in expected.items()}:
        raise ValueError("Published scores differ / 页面分数不符")
    for name, original in expected.items():
        built = json.loads((api / (name + ".json")).read_bytes())
        if built["name"] != name or any(built[k] != original[k] for k in ("rules", "score", "coverage", "status")):
            raise ValueError(f"{name} checks differ / 核对结果不符")


def check_manifest(folder, item):
    def read(name, optional=False):
        path = folder / name
        return None if optional and not path.exists() else path.read_bytes()

    if read(item["date"] + ".json") != V.encode(item):
        raise ValueError("Daily file differs / 当天清单不符")
    V.signature(item, read)


def stamp(ledger, site, *, target="", verify_scores=False):
    from daily_archive import editions

    dest = site / "mcp/archive"
    seal = dest / "chain.sha256"
    seal.unlink(missing_ok=True)
    require_target(ledger, target)
    if target or verify_scores:
        check_scores(ledger, site)
    index = (ledger / "archive/chain.jsonl").read_bytes()
    if (dest / "chain.jsonl").read_bytes() != index:
        raise ValueError("Daily list differs / 每日清单不符")
    current = V.chain(index)
    for item in current.values():
        check_manifest(dest, item)
    rows = editions(ledger / "archive")
    if (dest / "editions.json").read_bytes() != V.encode(rows) or editions(dest) != rows:
        raise ValueError("Edition list differs / 版本目录不符")
    for row in rows:
        if not row.get("earlier"):
            continue
        day, version = row["date"], row["version"]
        if day not in current or not re.fullmatch("[a-f0-9]{64}", version):
            raise ValueError("Invalid earlier version / 早前版本有误")
        folder = dest / "versions" / version
        previous = (folder / "chain.jsonl").read_bytes()
        records = V.chain(previous)
        if (
            V.digest(previous) != row["chain"]
            or next(reversed(records)) != day
            or V.digest(V.encode(records[day])) != version
            or not records[day]["key_sha256"]
            or records[day]["previous_sha256"] != current[day]["previous_sha256"]
        ):
            raise ValueError("Earlier list differs / 早前清单不符")
        check_manifest(folder, records[day])
    seal.write_text(V.digest(index) + "\n", encoding="ascii")


def matches(site, index):
    archive = site / "mcp/archive"
    expected = V.digest(index)
    try:
        return (archive / "chain.sha256").read_text(encoding="ascii").strip() == expected and V.digest(
            (archive / "chain.jsonl").read_bytes()
        ) == expected
    except (OSError, UnicodeError):
        return False


def stage(ledger, site, data):
    index = (ledger / "archive/chain.jsonl").read_bytes()
    if not matches(site, index):
        raise ValueError("Build differs from the daily list / 网站与每日清单不符")
    entry = head(ledger)
    record = binding(ledger, entry["date"])
    if entry["key_sha256"]:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            if (
                fingerprints(data) != record["files"]
                or not private_inputs(ledger, record, folder, save_from=data)
                or fingerprints(folder) != record["files"]
            ):
                raise ValueError("Scan backup differs / 扫描原件回读不符")
        pending = {"chain": V.digest(index), "run": int(os.environ["GITHUB_RUN_ID"]), "sha": os.environ["GITHUB_SHA"]}
        (ledger / "publication.json").write_bytes(V.encode(pending))


def pending(ledger):
    path = ledger / "publication.json"
    if not path.exists():
        return None
    item = json.loads(path.read_bytes())
    if item["chain"] != V.digest((ledger / "archive/chain.jsonl").read_bytes()):
        return None
    log = ledger / "archive/mirrors.jsonl"
    if log.exists():
        for line in log.read_bytes().splitlines():
            if json.loads(line).get("published") == item["chain"]:
                return None
    return item


def marker(ledger, day):
    from datetime import datetime, timezone

    record = binding(ledger, day)
    origin = record["producers"]["settle"]
    return {
        "day": day,
        **origin,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "completed_by": int(os.environ["GITHUB_RUN_ID"]),
    }


if __name__ == "__main__":
    action, *args = sys.argv[1:]
    ledger, data, site = Path("ledger"), Path("mcp-score/data"), Path("_site")
    day = os.getenv("SCAN_DAY")
    target = os.getenv("TARGET_CHAIN", "")
    if action == "bind":
        bind(ledger, data, day, os.environ["SCORE_AT"], dict(zip(("registry", "scan", "osv"), args)))
    elif action == "restore":
        print("SCORE_AT=" + restore(ledger, data, args[0] if args else day, target))
        print("CHECK_SCORES=1")
    elif action == "stamp":
        stamp(ledger, site, target=target, verify_scores=os.environ.get("CHECK_SCORES") == "1")
    elif action == "stage":
        stage(ledger, site, data)
    elif action == "marker":
        sys.stdout.buffer.write(V.encode(marker(ledger, day)))
    elif action == "matches":
        sys.exit(0 if matches(site, Path(args[0]).read_bytes()) else 1)
    elif action == "pending":
        item = pending(ledger)
        if item:
            print("chain=" + item["chain"])
            print("run=" + str(int(item["run"])))
            print("sha=" + item["sha"])
    else:
        raise SystemExit("Unknown action / 操作无效")
