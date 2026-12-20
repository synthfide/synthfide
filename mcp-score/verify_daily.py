"""Standalone daily record check. 独立核实每日记录。"""
import argparse
import base64
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from http.client import HTTPException, IncompleteRead
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener, urlopen

ARCHIVE = "https://synthfide.com/mcp/archive/"
DATA = "https://raw.githubusercontent.com/synthfide/synthfide/"
PUBLIC = "ed25519.pub"
WAYBACK = "https://web.archive.org"


def capture_time(url, name):
    match = re.fullmatch(re.escape(WAYBACK) + r"/web/([0-9]{14})(?:id_)?/" + re.escape(ARCHIVE + name), url)
    if not match:
        raise ValueError("invalid Wayback link for this file / 第三方副本地址与文件不符")
    return match[1]


def mirror_stamps(day, urls):
    names = (day + ".json", day + ".json.sig", "chain.jsonl", PUBLIC)
    if isinstance(urls, str):
        urls = [urls]
    if len(urls) == 1:
        stamp = capture_time(urls[0], names[0])
        copies = {}
        for line in download(DATA + "mcp-data/archive/mirrors.jsonl").splitlines():
            row = json.loads(line)
            if row.get("date") == day and row.get("file") in names and row.get("url"):
                copies[row["file"]] = row["url"]
        if not all(name in copies for name in names) or capture_time(copies[names[0]], names[0]) != stamp:
            raise ValueError("no matching set of copies / 找不到与清单对应的完整副本")
        urls = [copies[name] for name in names]
    if len(urls) != len(names):
        raise ValueError("expected one or four Wayback links / 请提供一个或四个副本地址")
    return {name: capture_time(url, name) for name, url in zip(names, urls)}


def replay(stamp, name):
    class Redirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise ValueError("unexpected Wayback redirect / 第三方副本跳转地址有误")

    url = f"{WAYBACK}/web/{stamp}id_/{ARCHIVE}{name}"
    with build_opener(Redirect).open(url, timeout=45) as response:
        return response.read()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def paths(day):
    return ("events.jsonl", "latest.json.gz", "manifest.jsonl", f"snapshots/{day}.json.gz")


def encode(record):
    return (json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def valid_day(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError("invalid date / 日期无效")


def chain(data):
    """One exact manifest per line, including its LF. 每行保留清单的原始字节。"""
    records = {}
    previous = last = None
    for line in data.splitlines(keepends=True):
        r = json.loads(line)
        if not isinstance(r, dict) or set(r) != {"date", "rules", "files", "previous_sha256", "key_sha256", "revision"} or encode(r) != line:
            raise ValueError("invalid manifest format or order / 清单格式或顺序有误")
        day = r["date"]
        current = valid_day(day)
        if last and current <= last:
            raise ValueError(f"{last} → {day} repeated or reordered day / 日期重复或顺序有误")
        if r["previous_sha256"] != previous:
            raise ValueError(f"{day} broken link / 与前一份清单不符")
        files = r["files"]
        if (not isinstance(files, dict) or list(files) != list(paths(day))
                or not isinstance(r["rules"], str) or not r["rules"]
                or not isinstance(r["revision"], str) or not re.fullmatch("[0-9a-f]{40}", r["revision"])):
            raise ValueError(f"{day} invalid record / 文件列表、版本或规则有误")
        hashes = list(files.values()) + ([] if r["key_sha256"] is None else [r["key_sha256"]])
        if not all(isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h) for h in hashes):
            raise ValueError(f"{day} invalid SHA-256 / 文件指纹格式有误")
        records[day] = r
        previous, last = digest(line), current
    if not records:
        raise ValueError("empty archive / 存档为空")
    return records


def continuity(records):
    gaps = []
    previous = None
    step = timedelta(days=1)
    for day in records:
        current = valid_day(day)
        if previous and current - previous > step:
            first, last = previous + step, current - step
            gaps.append(str(first) if first == last else f"{first} … {last}")
        previous = current
    if gaps:
        return "archive missing dates / 存档缺少日期 " + ", ".join(gaps)
    return "archive dates continuous / 存档日期连续"


def signature(record, read, pinned=None):
    day = record["date"]
    if record["key_sha256"] is None:
        if pinned or read(day + ".json.sig", optional=True) is not None:
            raise ValueError(f"{day} signature expected / 缺少签名声明")
        return "unsigned / 未签名"
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    public = pinned.read_bytes() if pinned else read(PUBLIC)
    signed = read(day + ".json.sig")
    try:
        key = base64.b64decode(public.strip(), validate=True)
        if digest(key) != record["key_sha256"]:
            raise ValueError
        Ed25519PublicKey.from_public_bytes(key).verify(signed, encode(record))
    except (InvalidSignature, ValueError):
        raise ValueError(f"{day} invalid signature or key / 签名或公钥不符") from None
    return "valid signature / 签名有效"


def check_history(records, latest):
    head = next(reversed(records))
    if digest(latest) != records[head]["files"]["manifest.jsonl"]:
        raise ValueError(f"{head} manifest.jsonl differs from archive head / 历史末尾与存档不符")
    lines = latest.splitlines()[-len(records):]
    if len(lines) != len(records):
        raise ValueError("missing history / 历史缺失")
    for line, record in zip(lines, records.values()):
        item = json.loads(line)
        if not isinstance(item, dict) or (item.get("date"), item.get("rules")) != (record["date"], record["rules"]):
            raise ValueError(f"{record['date']} history date or rules differ / 历史日期或规则不符")


def check_branch(published, latest):
    """Only a complete, linked suffix can account for a publication delay."""
    if latest == published:
        return []
    if not published.endswith(b"\n") or not latest.startswith(published) or not latest.endswith(b"\n"):
        raise ValueError("manifest.jsonl truncated or rewritten / 分支历史被截断或改写")
    previous = json.loads(published.splitlines()[-1])
    added = []
    for line in latest[len(published):].splitlines():
        row = json.loads(line)
        if (not isinstance(row, dict) or valid_day(row.get("date")) <= valid_day(previous["date"])
                or row.get("prev") != previous.get("chain")
                or not all(isinstance(row.get(k), str) and re.fullmatch("[0-9a-f]{64}", row[k])
                           for k in ("prev", "snapshot_sha256", "events_sha256"))
                or not all(type(row.get(k)) is int and row[k] >= 0 for k in ("events", "servers"))
                or not isinstance(row.get("rules"), str) or not row["rules"]):
            raise ValueError("invalid manifest.jsonl extension / 分支新增历史有误")
        link = f"{row['prev']}|{row['date']}|{row['snapshot_sha256']}|{row['events_sha256']}"
        if digest(link.encode()) != row.get("chain"):
            raise ValueError("manifest.jsonl link differs / 分支历史断链")
        added.append(row)
        previous = row
    return added


def proof_status(data, raw):
    from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation
    from opentimestamps.core.op import OpSHA256
    from opentimestamps.core.serialize import BytesDeserializationContext
    from opentimestamps.core.timestamp import DetachedTimestampFile

    try:
        proof = DetachedTimestampFile.deserialize(BytesDeserializationContext(data))
        if not isinstance(proof.file_hash_op, OpSHA256) or proof.file_digest != hashlib.sha256(raw).digest():
            raise ValueError
        attestations = [a for _, a in proof.timestamp.all_attestations()]
        if any(isinstance(a, BitcoinBlockHeaderAttestation) for a in attestations):
            return "complete"
        if any(isinstance(a, PendingAttestation) for a in attestations):
            return "pending"
    except Exception:
        pass
    raise ValueError("invalid or unrelated time proof / 时间证明无效或与清单不符")


def timestamp(raw, data, verify):
    status = proof_status(data, raw) if data is not None else "missing"
    if not verify:
        return {"missing": "no time proof / 尚无时间证明", "pending": "time pending / 时间待确认",
                "complete": "proof matches, time unchecked / 证明对应清单，时间尚未核实"}[status]
    if status == "missing":
        raise ValueError("time proof missing / 缺少时间证明")
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "record.json").write_bytes(raw)
        proof = Path(tmp, "record.json.ots")
        proof.write_bytes(data)
        try:
            subprocess.run(["ots", "verify", str(proof)], check=True, timeout=120)
        except OSError as exc:
            raise ImportError("cannot run ots / 无法运行 ots") from exc
    return "time verified by ots / 时间已由 ots 核实"


def fetch(url, optional=False):
    try:
        return urlopen(url, timeout=45)
    except HTTPError as exc:
        if exc.code == 404:
            if optional:
                return None
            raise ValueError(f"file missing / 缺少文件 {url}") from None
        raise


def download(url, optional=False):
    response = fetch(url, optional)
    if response is not None:
        with response:
            return response.read()


def check_complete(source):
    # HTTPResponse can reach EOF before the declared Content-Length.
    remaining = getattr(source, "length", None)
    if isinstance(remaining, int) and remaining > 0:
        raise IncompleteRead(b"", remaining)


def file_digest(source):
    with source:
        checksum = hashlib.file_digest(source, "sha256").hexdigest()
        check_complete(source)
    return checksum


def read_event_tail(url, published, expected):
    """Hash the published bytes in place and keep only the unpublished lines."""
    count = 0
    for line in published.splitlines():
        row = json.loads(line)
        if not isinstance(row, dict) or type(row.get("events")) is not int or row["events"] < 0:
            raise ValueError("invalid manifest.jsonl event count / 历史事件数量有误")
        count += row["events"]
    prefix = hashlib.sha256()
    with fetch(url) as source:
        for _ in range(count):
            line = source.readline()
            if not line:
                check_complete(source)
                raise ValueError("events.jsonl truncated / 分支事件被截断")
            prefix.update(line)
        tail = list(source)
        check_complete(source)
    if prefix.hexdigest() != expected:
        raise ValueError("events.jsonl prefix differs / 分支已发布事件不符")
    return tail


def check_event_tail(added, tail):
    if len(tail) != sum(row["events"] for row in added):
        raise ValueError("events.jsonl count differs / 分支新增事件数量不符")
    lines = iter(tail)
    for row in added:
        checksum = hashlib.sha256()
        for _ in range(row["events"]):
            line = next(lines)
            try:
                event = json.loads(line)
            except ValueError:
                raise ValueError("events.jsonl invalid JSON / 分支事件格式有误") from None
            if not line.endswith(b"\n") or not isinstance(event, dict) or event.get("date") != row["date"]:
                raise ValueError("events.jsonl invalid entry / 分支新增事件有误")
            # history.commit hashes compact JSON without line separators.
            checksum.update(encode(event)[:-1])
        if checksum.hexdigest() != row["events_sha256"]:
            raise ValueError(f"{row['date']} events.jsonl differs / 分支新增事件不符")


def check_branch_files(published, files, check_latest, mirrored=False):
    base = DATA + "mcp-data/history/"
    added = check_branch(published, download(base + "manifest.jsonl"))
    if check_latest and not added and file_digest(fetch(base + "latest.json.gz")) != files["latest.json.gz"]:
        added = check_branch(published, download(base + "manifest.jsonl"))
        if not added:
            raise ValueError("latest.json.gz differs / 分支文件内容不符")

    for _ in range(3):
        tail = read_event_tail(base + "events.jsonl", published, files["events.jsonl"])
        if len(tail) == sum(row["events"] for row in added):
            break
        # A newer manifest may already be ahead of the events we just read.
        refreshed = check_branch(published, download(base + "manifest.jsonl"))
        if refreshed == added:
            break
        added = refreshed
    else:
        raise OSError("mcp-data kept changing / 核实期间分支持续变化")
    check_event_tail(added, tail)
    if added and mirrored:
        return f" · mcp-data has newer records / 当前分支已有更新日期的记录，最新日期为 {added[-1]['date']}"
    return f" · mcp-data ahead / 发布尚未同步，分支已到 {added[-1]['date']}" if added else ""


def verify(target, ledger=None, pinned=None, check_time=False, report=None, mirror=None):
    supplied = Path(target)
    if supplied.is_file():
        content = supplied.read_bytes()
        obj = json.loads(content)
        day = obj.get("date") if isinstance(obj, dict) else None
        valid_day(day)
        if mirror is None and ledger is None and supplied.parent.name == "archive" and (supplied.parent.parent / "history").is_dir():
            ledger = supplied.parent.parent
    else:
        valid_day(target)
        day, content = target, None

    if mirror is not None:
        if ledger:
            raise ValueError("choose --ledger or --mirror / 本地目录和第三方副本请选一项")
        stamps = mirror_stamps(day, mirror)
    public = None

    def read(name, optional=False):
        nonlocal public
        if mirror is not None:
            if name == PUBLIC:
                if public is None:
                    public = replay(stamps[PUBLIC], PUBLIC)
                return public
            if name in stamps:
                return replay(stamps[name], name)
            # Older records may predate mirroring. Time proofs can be upgraded later.
            return download(DATA + "mcp-data/archive/" + name, optional)
        if ledger:
            path = ledger / "archive" / name
            try:
                return path.read_bytes()
            except FileNotFoundError:
                if not optional:
                    raise
        else:
            return download(ARCHIVE + name, optional)

    records = chain(read("chain.jsonl"))
    if mirror is not None and next(reversed(records)) != day:
        raise ValueError("Wayback list ends on another date / 第三方清单汇总的最后一天与所选日期不符")
    dates = continuity(records)
    if report:
        report(dates)
    if day not in records:
        raise ValueError(f"{day} absent from archive / 存档中没有这一天")
    record = records[day]
    if mirror is not None and record["key_sha256"] is None:
        raise ValueError("signature expected / 第三方副本缺少签名声明")
    raw = encode(record)
    if raw != read(day + ".json") or content is not None and content != raw:
        raise ValueError(f"{day} manifest differs / 清单不符")
    if mirror is not None and pinned and read(PUBLIC).strip() != pinned.read_bytes().strip():
        raise ValueError("public key differs / 第三方副本与留存的公钥不符")
    signed = signature(record, read, pinned)
    head = next(reversed(records))
    if ledger:
        published = (ledger / "history" / "manifest.jsonl").read_bytes()
    else:
        published = download(f"{DATA}{records[head]['revision']}/history/manifest.jsonl")
    check_history(records, published)

    # Snapshots are immutable and must still exist in the current history.
    for d, entry in records.items():
        if d != day:
            if read(d + ".json") != encode(entry):
                raise ValueError(f"{d} manifest differs / 清单不符")
            signature(entry, read, pinned if entry["key_sha256"] else None)
        name = f"snapshots/{d}.json.gz"
        source = (ledger / "history" / name).open("rb") if ledger else fetch(f"{DATA}mcp-data/history/{name}")
        if file_digest(source) != entry["files"][name]:
            raise ValueError(f"{name} differs / 快照不符")

    for name, expected in record["files"].items():
        if name.startswith("snapshots/") or (name == "manifest.jsonl" and day == head):
            continue
        revision = record["revision"]
        if not ledger:
            source = fetch(f"{DATA}{revision}/history/{name}")
        elif day != head:
            # Retrieve the version before later appends or replacement of latest.json.gz.
            try:
                result = subprocess.run(["git", "-C", str(ledger), "show", f"{revision}:history/{name}"],
                                        check=True, stdout=subprocess.PIPE)
            except FileNotFoundError as exc:
                raise ImportError("cannot run git / 无法运行 git") from exc
            source = io.BytesIO(result.stdout)
        else:
            source = (ledger / "history" / name).open("rb")
        if file_digest(source) != expected:
            raise ValueError(f"{name} differs / 文件内容不符")
    sync = "" if ledger else check_branch_files(published, records[head]["files"], day == head, mirrored=mirror is not None)
    proof = timestamp(raw, read(day + ".json.ots", optional=True), check_time)
    result = f"{day} files and links match / 文件和清单顺序一致 · {signed} · {proof}{sync}"
    return result if report else f"{result}\n{dates}"


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", help="YYYY-MM-DD or manifest file / 日期或清单文件")
    parser.add_argument("--ledger", type=Path, help="local mcp-data checkout / 本地 mcp-data 分支目录")
    parser.add_argument("--mirror", metavar="URL", nargs="+",
                        help="Wayback manifest URL, optionally followed by signature, daily list and key URLs / 清单副本地址，可依次附上签名、汇总和公钥副本地址")
    parser.add_argument("--key", type=Path, help="require a saved public key / 必须匹配留存的公钥")
    parser.add_argument("--time", action="store_true", help="run ots verify / 用 ots 核实时间")
    opts = parser.parse_args(args)
    try:
        print("一致 / MATCH", verify(opts.target, opts.ledger, opts.key, opts.time, report=print, mirror=opts.mirror))
        return 0
    except (FileNotFoundError, ValueError) as exc:
        print("不一致 / MISMATCH", exc)
        return 1
    except (ImportError, OSError, HTTPException, subprocess.SubprocessError) as exc:
        print("无法核实 / CHECK FAILED", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
