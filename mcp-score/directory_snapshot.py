"""Validated snapshots for mcp-directories. A reservation never changes snapshot time."""

import gzip
import hashlib
import json
import math
import tempfile
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import sources

FILES = ("lists.json", "mcpso.json")


def validate(data):
    lists, pages = data["lists.json"]["lists"], data["mcpso.json"]["pages"]
    if set(lists) != set(sources.SOURCES) - {"mcp.so"} or not isinstance(pages, dict):
        raise ValueError("incomplete directory snapshot")
    state = data["mcpso.json"]
    for field in ("pending", "sitemap_pages"):
        if field in state and (type(state[field]) is not int or state[field] < 0):
            raise ValueError("invalid directory count")
    if "today" in state:
        current = state["today"]
        if not isinstance(current, dict) or type(current.get("stopped")) is not bool:
            raise ValueError("invalid stop state")
        spent = current.get("spent_s")
        if type(spent) not in (int, float) or not math.isfinite(spent) or spent < 0:
            raise ValueError("invalid time spent")
        day = current.get("day")
        if not isinstance(day, str) or datetime.strptime(day, "%Y-%m-%d").date().isoformat() != day:
            raise ValueError("invalid directory date")
    for rows in lists.values():
        if not isinstance(rows, list) or any(
            not isinstance(row, list) or len(row) != 2 or not all(isinstance(s, str) for s in row) for row in rows
        ):
            raise ValueError("invalid directory entries")
    for url, page in pages.items():
        if (
            not url.startswith("https://mcp.so/servers/")
            or not isinstance(page, dict)
            or not isinstance(page["repo"], (str, type(None)))
        ):
            raise ValueError("invalid mcp.so page")
    counts = {key: sources._distinct(rows) for key, rows in lists.items()}
    counts["mcp.so"] = sources._repos(pages)
    if not all(counts.values()):
        raise ValueError(f"empty directory: {counts}")
    synced = data["lists.json"].get("synced_at", {})
    if not isinstance(synced, dict) or not set(synced) <= set(lists):
        raise ValueError("unknown directory sync time")
    for stamp in [*synced.values(), data["mcpso.json"].get("synced_at")]:
        if stamp is not None:
            datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    return counts


def pack(folder, path):
    data = {name: json.loads((folder / name).read_bytes()) for name in FILES}
    doc = {"time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "counts": validate(data), "data": data}
    path.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))


def report(folder, stamp):
    page = json.loads((folder / "mcpso.json").read_bytes()) if (folder / "mcpso.json").exists() else {}
    message = (
        f"Directory snapshot UTC {stamp}, last complete sync {sources.sync_times(folder)}, "
        f"mcp.so pending {page.get('pending', 'unknown')}"
    )
    print(message)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            print(message, file=out)


def check_files(folder, doc):
    restored = {name: json.loads((folder / name).read_bytes()) for name in FILES}
    if restored != doc["data"] or validate(restored) != doc["counts"]:
        raise ValueError("directory files differ")


def directory_id(folder):
    if folder.is_symlink() or os.path.isjunction(folder):
        raise ValueError("expected a local directory")
    if not folder.exists():
        return None
    stat = folder.stat()
    return [stat.st_dev, stat.st_ino]


def contents(folder):
    files = {}
    for p in folder.iterdir():
        if p.name not in FILES or p.is_symlink() or not p.is_file():
            raise ValueError(f"only {', '.join(FILES)} allowed in {folder}")
        with p.open("rb") as stream:
            files[p.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return files


def finish(transaction, stage=None):
    expected = {"state.json"}
    if stage is not None:
        contents(stage)
        expected.add("ready")
    if {p.name for p in transaction.iterdir()} != expected:
        raise FileExistsError(f"Directory kept / 已保留目录 {transaction}")
    # Retire the marker and any unused staged files in a single rename.
    with tempfile.TemporaryDirectory(dir=transaction.parent) as tmp:
        transaction.rename(Path(tmp, "finished"))


def clean_previous(transaction, state):
    old = transaction / "previous"
    identity = directory_id(old)
    if identity is not None:
        files = contents(old)
        if identity != state["old"] or not files.items() <= state["files"].items():
            raise ValueError("Kept the changed original files / 原文件已变动，已保留")
        for name in FILES:
            if name in files:
                (old / name).unlink()
        old.rmdir()
    finish(transaction)


def resume(folder, transaction, doc):
    identity = directory_id(transaction)
    if identity is None:
        return False
    marker = transaction / "state.json"
    if marker.is_symlink() or not marker.is_file():
        raise FileExistsError(f"Directory kept / 已保留目录 {transaction}")
    state = json.loads(marker.read_bytes())
    if state["transaction"] != identity or state["target"] != folder.name:
        raise ValueError("Restore record does not match / 恢复记录与目录不符")
    old, stage = transaction / "previous", transaction / "ready"
    if directory_id(stage) is not None:
        # The new directory never took its place, or a failed check moved it back.
        if directory_id(stage) != state["new"]:
            raise ValueError("Prepared directory changed / 待恢复的目录已变动")
        if directory_id(old) is not None:
            if directory_id(old) != state["old"] or contents(old) != state["files"]:
                raise ValueError("The previous files changed / 原文件已变动，已保留")
            if directory_id(folder) is not None:
                folder.rmdir()  # the caller may have created an empty destination again
            old.rename(folder)
        finish(transaction, stage)
        return False
    # An interrupted cleanup can leave only some of the original files.
    if directory_id(folder) != state["new"] or contents(folder) != state["installed"]:
        raise ValueError("Restored files changed / 恢复后的文件已变动，已保留原文件")
    data = {name: json.loads((folder / name).read_bytes()) for name in FILES}
    validate(data)
    clean_previous(transaction, state)
    return data == doc["data"]


def install(folder, transaction, doc):
    original = directory_id(folder)
    files = contents(folder) if original is not None else {}
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp, "ready")
        stage.mkdir()
        for name in FILES:
            sources.SC._save(doc["data"][name], str(stage / name))
        check_files(stage, doc)
        state = {
            "target": folder.name,
            "transaction": directory_id(Path(tmp)),
            "old": original,
            "files": files,
            "new": directory_id(stage),
            "installed": contents(stage),
        }
        Path(tmp, "state.json").write_text(json.dumps(state), encoding="utf-8")
        Path(tmp).rename(transaction)
    old, stage = transaction / "previous", transaction / "ready"
    if original is not None:
        folder.rename(old)
    try:
        stage.rename(folder)
        check_files(folder, doc)
    except BaseException:
        if directory_id(folder) == state["new"]:
            folder.rename(stage)
        resume(folder, transaction, doc)
        raise
    clean_previous(transaction, state)


def lock_restore(stream):
    try:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (PermissionError, BlockingIOError) as exc:
        raise BlockingIOError("Please try restoring this directory again later. / 请稍后再恢复此目录。") from exc


def unpack(folder, path):
    doc = json.loads(gzip.decompress(path.read_bytes()))
    datetime.strptime(doc["time"], "%Y-%m-%dT%H:%M:%SZ")
    if validate(doc["data"]) != doc["counts"]:
        raise ValueError("directory count mismatch")
    folder.parent.mkdir(parents=True, exist_ok=True)
    transaction = folder.with_name("." + folder.name + ".restore")
    # Keep one stable file across renames. Closing it or exiting releases the lock.
    with transaction.with_suffix(".restore.lock").open("a+b") as lock:
        lock_restore(lock)
        if not resume(folder, transaction, doc):
            install(folder, transaction, doc)
        report(folder, doc["time"])


if __name__ == "__main__":
    action, folder, path = sys.argv[1:]
    {"pack": pack, "unpack": unpack, "report": report}[action](Path(folder), path if action == "report" else Path(path))
