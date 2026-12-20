"""Append the verified MCP history head once. 每天只存一份已核实的 MCP 历史记录。"""
import base64
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

from daily_proofs import CERTS, REKOR, TSR, try_timestamp
from verify_daily import PUBLIC, chain, check_history, digest, encode, paths, signature, valid_day


def signing_key():
    value = os.environ.get("SYNTHFIDE_SIGNING_KEY")
    if not value:
        return None
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    try:
        return Ed25519PrivateKey.from_private_bytes(base64.b64decode(value, validate=True))
    except ValueError:
        raise ValueError("invalid SYNTHFIDE_SIGNING_KEY / 签名密钥格式错误") from None


def append(ledger, revision):
    history, archive = ledger / "history", ledger / "archive"
    archive.mkdir(exist_ok=True)
    index = archive / "chain.jsonl"
    before = index.read_bytes() if index.exists() else b""
    records = chain(before) if index.exists() else {}
    if sorted(p.stem for p in archive.glob("*.json")) != list(records):
        raise ValueError("archive index differs / 存档目录与清单不符")

    def read(name, optional=False):
        path = archive / name
        return None if optional and not path.exists() else path.read_bytes()

    for day, record in records.items():
        if read(day + ".json") != encode(record):
            raise ValueError(f"{day} manifest differs / 清单不符")
        signature(record, read)
    latest = (history / "manifest.jsonl").read_bytes()
    head = json.loads(latest.splitlines()[-1])
    day = head["date"]
    valid_day(day)
    files = {}
    for name in paths(day):
        with (history / name).open("rb") as source:
            files[name] = hashlib.file_digest(source, "sha256").hexdigest()
    previous = next(reversed(records), None)
    if previous == day:
        marker = history / "window.json"
        if marker.exists():
            # The saved revision includes the events that have since moved.
            from verify_daily import check_event_tail, window
            cutoff = window(marker.read_bytes(), day)[-1]["before"]
            rows = [json.loads(line) for line in latest.splitlines()]
            check_event_tail([r for r in rows if r["date"] >= cutoff],
                             (history / "events.jsonl").read_bytes().splitlines(keepends=True))
            files["events.jsonl"] = records[day]["files"]["events.jsonl"]
        if records[day]["files"] != files:
            raise ValueError(f"{day} already archived with different files / 当天文件与存档不符")
        return
    key = signing_key()
    public = key.public_key().public_bytes_raw() if key else None
    record = {"date": day, "rules": head["rules"], "files": files, "revision": revision,
              "key_sha256": digest(public) if public else None,
              "previous_sha256": digest(read(previous + ".json")) if previous else None}
    raw = encode(record)
    # Never invent a scan for a missed day. The independent check reports any gap.
    check_history(chain(before + raw), latest)
    if key:
        encoded = base64.b64encode(public) + b"\n"
        if read(PUBLIC, optional=True) not in (None, encoded):
            raise ValueError("public key changed / 公钥发生变化")
        (archive / PUBLIC).write_bytes(encoded)
        (archive / (day + ".json.sig")).write_bytes(key.sign(raw))
        signature(record, read)
    (archive / (day + ".json")).write_bytes(raw)
    index.write_bytes(before + raw)


def timestamps(archive):
    manifests = sorted(archive.glob("*.json"), reverse=True)
    if not manifests:
        return
    start = time.monotonic()
    try_timestamp(manifests[0], start + 35)
    # Resume toward older dates even as a new head arrives each day.
    cursor = archive / "timestamp-cursor.txt"
    last = cursor.read_text(encoding="ascii").strip() if cursor.exists() else ""
    history = manifests[1:]
    offset = next((i for i, path in enumerate(history) if path.name < last), 0)
    deadline = start + 180
    for manifest in history[offset:] + history[:offset]:
        if deadline - time.monotonic() < 35:
            break
        try_timestamp(manifest, deadline)
        last = manifest.name
    if history:
        cursor.write_text(last + "\n", encoding="ascii")


def publish(ledger, site):
    dest = site / "mcp" / "archive"
    dest.mkdir(parents=True, exist_ok=True)
    here = Path(__file__).parent
    shutil.copyfile(here / "archive.html", dest / "index.html")
    shutil.copyfile(here / "verify_daily.py", dest / "verify_daily.py")
    archive = ledger / "archive"
    for pattern in ("*.json", "*.json.sig", "*.json.ots", "*.json" + TSR, "*.json" + CERTS,
                    "*.json" + REKOR, "chain.jsonl", PUBLIC):
        for path in archive.glob(pattern):
            shutil.copyfile(path, dest / path.name)


if __name__ == "__main__":
    action, root, *args = sys.argv[1:]
    if action == "append":
        append(Path(root), *args)
    elif action == "timestamps":
        timestamps(Path(root) / "archive")
    elif action == "publish":
        publish(Path(root), Path(*args))
    else:
        sys.exit("unknown action / 操作无效")
