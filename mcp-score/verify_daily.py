"""Standalone daily record check. 独立核实每日记录。"""

import argparse
import base64
import gzip
import hashlib
import io
import json
import re
import ssl
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from functools import cache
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


def first_versions(catalog):
    first = {}
    for item in catalog:
        first.setdefault(item["date"], item["version"])
    return first


def mirror_stamps(day, urls):
    names = (day + ".json", day + ".json.sig", "chain.jsonl", PUBLIC)
    if isinstance(urls, str):
        urls = [urls]
    if len(urls) == 1:
        rows = [json.loads(line) for line in download(DATA + "mcp-data/archive/mirrors.jsonl").splitlines()]
        rows = [r for r in rows if r.get("date") == day and r.get("url") and r.get("file") in names]
        if any("version" not in r for r in rows):
            catalog = download(DATA + "mcp-data/archive/versions.jsonl", True) or b""
            first = first_versions(map(json.loads, catalog.splitlines())).get(day)
            if first is None:
                first = digest(download(DATA + "mcp-data/archive/" + names[0]))
            for row in rows:
                row.setdefault("version", first)
        versions = {r.get("version") for r in rows if r["file"] == names[0] and r["url"] == urls[0]}
        if len(versions) != 1:
            raise ValueError("no matching set of copies / 找不到与清单对应的完整副本")
        copies = {r["file"]: r["url"] for r in rows if r.get("version") in versions}
        copies[names[0]] = urls[0]
        if not all(name in copies for name in names):
            raise ValueError("no matching set of copies / 找不到与清单对应的完整副本")
        urls = [copies[name] for name in names]
    if len(urls) != len(names):
        raise ValueError("expected one or four Wayback links / 请提供一个或四个副本地址")
    stamps = {}
    for name, url in zip(names, urls):
        path = url.partition(ARCHIVE)[2]
        if path != name and not re.fullmatch(r"versions/[0-9a-f]{64}/" + re.escape(name), path):
            raise ValueError("invalid Wayback link for this file / 第三方副本地址与文件不符")
        stamps[name] = (capture_time(url, path), path)
    return stamps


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
        if (
            not isinstance(r, dict)
            or set(r) != {"date", "rules", "files", "previous_sha256", "key_sha256", "revision"}
            or encode(r) != line
        ):
            raise ValueError("invalid manifest format or order / 清单格式或顺序有误")
        day = r["date"]
        current = valid_day(day)
        if last and current <= last:
            raise ValueError(f"{last} → {day} repeated or reordered day / 日期重复或顺序有误")
        if r["previous_sha256"] != previous:
            raise ValueError(f"{day} broken link / 与前一份清单不符")
        files = r["files"]
        if (
            not isinstance(files, dict)
            or list(files) != list(paths(day))
            or not isinstance(r["rules"], str)
            or not r["rules"]
            or not isinstance(r["revision"], str)
            or not re.fullmatch("[0-9a-f]{40}", r["revision"])
        ):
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
    lines = latest.splitlines()[-len(records) :]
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
    if (published and not published.endswith(b"\n")) or not latest.startswith(published) or not latest.endswith(b"\n"):
        raise ValueError("manifest.jsonl truncated or rewritten / 分支历史被截断或改写")
    previous = json.loads(published.splitlines()[-1]) if published else {"date": "0001-01-01", "chain": "0" * 64}
    added = []
    for line in latest[len(published) :].splitlines():
        row = json.loads(line)
        if (
            not isinstance(row, dict)
            or valid_day(row.get("date")) <= valid_day(previous["date"])
            or row.get("prev") != previous.get("chain")
            or not all(
                isinstance(row.get(k), str) and re.fullmatch("[0-9a-f]{64}", row[k])
                for k in ("prev", "snapshot_sha256", "events_sha256")
            )
            or not all(type(row.get(k)) is int and row[k] >= 0 for k in ("events", "servers"))
            or not isinstance(row.get("rules"), str)
            or not row["rules"]
        ):
            raise ValueError("invalid manifest.jsonl extension / 分支新增历史有误")
        link = f"{row['prev']}|{row['date']}|{row['snapshot_sha256']}|{row['events_sha256']}"
        if digest(link.encode()) != row.get("chain"):
            raise ValueError("manifest.jsonl link differs / 分支历史断链")
        added.append(row)
        previous = row
    return added


# Trust anchors are independent of the downloaded archive.
# https://freetsa.org/freetsa.html (DER) and https://rekor.sigstore.dev/api/v1/log/publicKey
FREETSA_ROOT = "a6379e7cecc05faa3cbf076013d745e327bbbaa38c0b9af22469d4701d18aabc"
REKOR_KEY = (
    "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE2G2Y+2tabdTV5BcGiBIx0a9fAFwr"
    "kBbmLSGtks4L3qX6yYY0zufBnhC8Ur/iy55GhWP/9A/bY2LhC30M9+RYtw=="
)
TSR, CERTS, REKOR = ".tsr", ".tsa.pem", ".rekor"


def openssl(*args, data=None, tool="ts", deadline=None):
    try:
        with tempfile.TemporaryDirectory() as tmp:
            if data is not None:
                path = Path(tmp, "response.tsr")
                path.write_bytes(data)
                args = (*args, "-in", str(path))
            timeout = 5 if deadline is None else min(5, deadline - time.monotonic())
            if timeout <= 0:
                raise TimeoutError
            return subprocess.run(["openssl", tool, *args], capture_output=True, check=True, timeout=timeout).stdout
    except subprocess.CalledProcessError:
        raise ValueError("invalid timestamp / 时间戳无效") from None


@cache
def local_roots():
    return frozenset(ssl.create_default_context().get_ca_certs(binary_form=True))


def timestamp_query(raw, deadline=None):
    return openssl("-query", "-sha256", "-digest", digest(raw), "-cert", "-no_nonce", deadline=deadline)


def timestamp_fields(data):
    """Decode the signed TSTInfo sequence (RFC 3161 section 2.4.2)."""
    from typing import Annotated
    from cryptography.hazmat import asn1

    @asn1.sequence
    class Accuracy:
        seconds: int | None
        millis: Annotated[int | None, asn1.Implicit(0)]
        micros: Annotated[int | None, asn1.Implicit(1)]

    @asn1.sequence
    class TSTInfo:
        version: int
        policy: asn1.TLV
        imprint: asn1.TLV
        serial: int
        gen_time: asn1.TLV
        accuracy: Accuracy | None
        ordering: bool | None
        nonce: int | None
        tsa: Annotated[list[asn1.TLV] | None, asn1.Implicit(0)]
        extensions: Annotated[list[asn1.TLV] | None, asn1.Implicit(1)]

    info = asn1.decode_der(TSTInfo, data)
    stamp = re.fullmatch(rb"(\d{14})(?:\.(\d+))?Z", info.gen_time.data)
    if info.gen_time.tag_bytes != b"\x18" or not stamp:
        raise ValueError("invalid timestamp / 时间戳无效")
    when = datetime.strptime(stamp[1].decode(), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    fraction = (stamp[2] or b"").decode()
    accuracy = info.accuracy
    if accuracy is None:
        return when, fraction, None
    if (accuracy.seconds or 0) < 0 or any(
        n is not None and not 1 <= n <= 999 for n in (accuracy.millis, accuracy.micros)
    ):
        raise ValueError("invalid accuracy / 时间精度无效")
    delta = timedelta(
        seconds=accuracy.seconds or 0, milliseconds=accuracy.millis or 0, microseconds=accuracy.micros or 0
    )
    return when, fraction, delta


def timestamp_report(when, fraction, accuracy):
    # Accuracy is in whole microseconds. Finer digits remain unchanged after addition.
    recorded = when.strftime("%Y-%m-%dT%H:%M:%S") + ("." + fraction if fraction else "") + "+00:00"
    result = f"{recorded} recorded by service / 服务记录时间"
    if accuracy is None:
        return result
    upper = when.replace(microsecond=int(fraction[:6].ljust(6, "0"))) + accuracy
    precision = max(len(fraction), 6 if accuracy.microseconds % 1000 else 3 if accuracy.microseconds else 0)
    digits = (f"{upper.microsecond:06d}" + fraction[6:])[:precision]
    latest = upper.strftime("%Y-%m-%dT%H:%M:%S") + ("." + digits if digits else "") + "+00:00"
    return f"{result} · existed by / 最迟存在时间 {latest}"


def verify_tsr(raw, response, pem, *, deadline=None):
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding

    certs = x509.load_pem_x509_certificates(pem)
    trusted = [
        c
        for c in certs
        if digest(c.public_bytes(Encoding.DER)) == FREETSA_ROOT or c.public_bytes(Encoding.DER) in local_roots()
    ]
    if not trusted:
        raise ValueError("unknown timestamp authority / 时间戳服务证书不受信任")
    with tempfile.TemporaryDirectory() as tmp:
        ca, chain = Path(tmp, "ca.pem"), Path(tmp, "chain.pem")
        ca.write_bytes(b"".join(c.public_bytes(Encoding.PEM) for c in trusted))
        chain.write_bytes(pem)
        query = Path(tmp, "request.tsq")
        query.write_bytes(timestamp_query(raw, deadline))
        token = openssl("-reply", "-token_out", data=response, deadline=deadline)
        # CMS checks the signature before decoding genTime. ts checks the full
        # response, imprint and chain at that instant, including for expired signers.
        info = openssl(
            "-verify",
            "-binary",
            "-inform",
            "DER",
            "-noverify",
            "-certfile",
            str(chain),
            data=token,
            tool="cms",
            deadline=deadline,
        )
        when, fraction, accuracy = timestamp_fields(info)
        openssl(
            "-verify",
            "-queryfile",
            str(query),
            "-CAfile",
            str(ca),
            "-untrusted",
            str(chain),
            "-attime",
            str(int(when.timestamp())),
            data=response,
            deadline=deadline,
        )
    return timestamp_report(when, fraction, accuracy)


def b64(data):
    return base64.b64encode(data).decode("ascii")


def unb64(text):
    return base64.b64decode(text, validate=True)


def rekord(raw, public, signed):
    """Rekor v1 verifies plain Ed25519 over the manifest, then logs only its hash."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    key = unb64(public.strip())
    if digest(key) != json.loads(raw)["key_sha256"]:
        raise ValueError
    verifier = Ed25519PublicKey.from_public_bytes(key)
    verifier.verify(signed, raw)
    pem = verifier.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    return {
        "apiVersion": "0.0.1",
        "kind": "rekord",
        "spec": {
            "data": {"hash": {"algorithm": "sha256", "value": digest(raw)}},
            "signature": {"format": "x509", "content": b64(signed), "publicKey": {"content": b64(pem)}},
        },
    }


def check_inclusion(uuid, entry, key):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec

    proof = entry["verification"]["inclusionProof"]
    size, index = proof["treeSize"], proof["logIndex"]
    # The proof index is local to its shard. The signed entry index is global.
    if not (type(size) is type(index) is int and 0 <= index < size <= 2**63 and index <= entry["logIndex"]):
        raise ValueError
    node = hashlib.sha256(b"\x00" + unb64(entry["body"])).digest()
    if not re.fullmatch(r"(?:[0-9a-f]{16})?" + node.hex(), uuid):
        raise ValueError
    last = size - 1
    for sibling in proof["hashes"]:
        if not last or not re.fullmatch("[0-9a-f]{64}", sibling):
            raise ValueError
        other = bytes.fromhex(sibling)
        if index & 1 or index == last:
            node = hashlib.sha256(b"\x01" + other + node).digest()
            while index and not index & 1:
                index >>= 1
                last >>= 1
        else:
            node = hashlib.sha256(b"\x01" + node + other).digest()
        index >>= 1
        last >>= 1
    if last or node.hex() != proof["rootHash"]:
        raise ValueError
    note, signatures = proof["checkpoint"].split("\n\n")
    origin, count, root = note.splitlines()
    shard = int(origin.removeprefix("rekor.sigstore.dev - "))
    if (
        origin != f"rekor.sigstore.dev - {shard}"
        or count != str(size)
        or root != b64(node)
        or len(uuid) == 80
        and uuid[:16] != f"{shard:016x}"
    ):
        raise ValueError
    sig = next(line for line in signatures.splitlines() if line.startswith("— rekor.sigstore.dev "))
    value = unb64(sig.split(" ")[2])
    if value[:4] != bytes.fromhex(entry["logID"][:8]):
        raise ValueError
    key.verify(value[4:], (note + "\n").encode(), ec.ECDSA(hashes.SHA256()))


def verify_rekor(data, expected):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    ((uuid, entry),) = json.loads(data).items()
    der = unb64(REKOR_KEY)
    if (
        entry["logID"] != digest(der)
        or json.loads(unb64(entry["body"])) != expected
        or type(entry["logIndex"]) is not int
        or type(entry["integratedTime"]) is not int
        or entry["integratedTime"] <= 0
    ):
        raise ValueError
    key = serialization.load_der_public_key(der)
    payload = {name: entry[name] for name in ("body", "integratedTime", "logID", "logIndex")}
    key.verify(
        unb64(entry["verification"]["signedEntryTimestamp"]), encode(payload).rstrip(b"\n"), ec.ECDSA(hashes.SHA256())
    )
    check_inclusion(uuid, entry, key)
    return datetime.fromtimestamp(entry["integratedTime"], timezone.utc).isoformat()


def time_proofs(raw, read, required, pinned=None):
    name = json.loads(raw)["date"] + ".json"
    verified, failed = [], []
    unavailable = False
    for suffix, label in [(TSR, "public timestamp service / 公共时间戳服务"), (REKOR, "public log / 公开透明日志")]:
        try:
            data = read(name + suffix, optional=True)
            if data is None:
                continue
            if suffix == TSR:
                when = verify_tsr(raw, data, read(name + CERTS))
            else:
                public = pinned.read_bytes() if pinned else read(PUBLIC)
                when = verify_rekor(data, rekord(raw, public, read(name + ".sig")))
            verified.append(f"{label} ({when})")
        except (ImportError, OSError, HTTPException, subprocess.SubprocessError) as exc:
            unavailable = True
            if suffix == TSR and isinstance(exc, FileNotFoundError) and exc.filename == "openssl":
                label += " (install OpenSSL / 请安装 OpenSSL)"
            failed.append(label)
        except Exception:
            failed.append(label)
    warning = " · unverified / 未核实 " + ", ".join(failed) if failed else ""
    if verified:
        return "time verified / 时间证明已核实 " + " + ".join(verified) + warning
    legacy = read(name + ".ots", optional=True)
    if legacy is not None:
        return timestamp(raw, legacy, required) + warning
    if failed:
        if required:
            error = OSError if unavailable else ValueError
            raise error("no verified time proof / 没有通过核实的时间证明" + warning)
        return "time unconfirmed / 时间尚未确认" + warning
    return timestamp(raw, None, required) + warning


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
        pass  # ignore: every failure ends in the ValueError below
    raise ValueError("invalid or unrelated time proof / 时间证明无效或与清单不符")


def timestamp(raw, data, verify):
    try:
        status = proof_status(data, raw) if data is not None else "missing"
    except ImportError:
        # The old header identifies SHA-256 and the exact manifest even without the optional client.
        header = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94\x01\x08"
        if not data.startswith(header + hashlib.sha256(raw).digest()) or len(data) <= len(header) + 32:
            raise ValueError("invalid time proof / 时间证明无效") from None
        if not verify:
            return "legacy proof header matches, time unchecked / 旧证明文件头对应清单，时间尚未核实"
    if not verify:
        return {
            "missing": "no time proof / 尚无时间证明",
            "pending": "time pending / 时间待确认",
            "complete": "proof matches, time unchecked / 证明对应清单，时间尚未核实",
        }[status]
    if data is None:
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
    return branch_status(added, mirrored)


def branch_status(added, mirrored):
    if added and mirrored:
        return f" · mcp-data has newer records / 当前分支已有更新日期的记录，最新日期为 {added[-1]['date']}"
    return f" · mcp-data ahead / 发布尚未同步，分支已到 {added[-1]['date']}" if added else ""


def window(data, head=None):
    """Each entry identifies the exact tree saved before retiring a prefix."""
    cuts = json.loads(data)
    if not isinstance(cuts, list) or not cuts:
        raise ValueError("invalid public window / 公开日期范围无效")
    previous = ""
    for cut in cuts:
        if (
            not isinstance(cut, dict)
            or set(cut) != {"before", "revision"}
            or not isinstance(cut["revision"], str)
            or not re.fullmatch("[0-9a-f]{40}", cut["revision"])
            or valid_day(cut["before"]).isoformat() <= previous
            or head
            and valid_day(cut["before"]) > valid_day(head) - timedelta(days=2)
        ):
            raise ValueError("invalid public window / 公开日期范围无效")
        previous = cut["before"]
    return cuts


def original(repo, revision, name):
    try:
        return subprocess.run(
            ["git", "-C", str(repo), "show", f"{revision}:{name}"], check=True, stdout=subprocess.PIPE
        ).stdout
    except FileNotFoundError as exc:
        raise ImportError("cannot run git / 无法运行 git") from exc


def check_original(repo, record):
    for name, expected in record["files"].items():
        if digest(original(repo, record["revision"], "history/" + name)) != expected:
            raise ValueError(f"{record['date']} {name} differs / 文件内容不符")


def check_early(day, anchor, published, cuts, ledger, private, base):
    """Only the later signature authenticates this row, not a same-day archive."""
    lines = published.splitlines(keepends=True)
    rows = [json.loads(line) for line in lines]
    prefix = b"".join(line for line, row in zip(lines, rows) if row["date"] <= anchor["date"])
    if digest(prefix) != anchor["files"]["manifest.jsonl"]:
        raise ValueError("signed manifest.jsonl differs / 后续签名覆盖的清单不符")
    if not any(row["date"] == day for row in rows):
        raise ValueError(f"{day} absent from archive / 存档中没有这一天")
    check_branch(b"", prefix)
    row = next(r for r in rows if r["date"] == day)
    cut = next((c for c in cuts if day < c["before"]), None)
    if cut and not private:
        return "private record, fingerprint verified / 完整记录不公开，指纹已核实"

    def read(name):
        if private:
            revision = cut["revision"] if cut else anchor["revision"]
            return original(private, revision, "history/" + name)
        return (ledger / "history" / name).read_bytes() if ledger else download(base + name)

    try:
        body = gzip.decompress(read(f"snapshots/{day}.json.gz"))
    except (gzip.BadGzipFile, EOFError) as exc:
        raise ValueError(f"{day} invalid snapshot / 快照损坏") from exc
    if digest(body) != row["snapshot_sha256"]:
        raise ValueError(f"{day} snapshot differs / 快照不符")
    lines = read("events.jsonl").splitlines(keepends=True)
    check_event_tail([row], [line for line in lines if json.loads(line).get("date") == day])
    return (
        "private snapshot and events match / 私有快照与当天变化一致"
        if private
        else "public snapshot and events match / 公开快照与当天变化一致"
    )


def verify(target, ledger=None, pinned=None, check_time=False, report=None, private=None, mirror=None, version=None):
    """Retry the entire read when either boundary of the public data changes."""
    for _ in range(3):
        observed = {}
        messages = []
        try:
            result = verify_once(
                target,
                ledger,
                pinned,
                check_time,
                messages.append if report else None,
                private,
                mirror,
                observed,
                version,
            )
        except (ValueError, FileNotFoundError) as exc:
            error = exc
        else:
            error = None
        if any(download(url, optional=True) != data for url, data in observed.items()):
            continue
        for message in messages:
            report(message)
        if error:
            raise error
        return result
    raise OSError("mcp-data kept changing / 核实期间分支持续变化")


def verify_once(target, ledger, pinned, check_time, report, private, mirror, observed, version):
    supplied = Path(target)
    if supplied.is_file():
        content = supplied.read_bytes()
        obj = json.loads(content)
        day = obj.get("date") if isinstance(obj, dict) else None
        valid_day(day)
        if (
            mirror is None
            and ledger is None
            and supplied.parent.name == "archive"
            and (supplied.parent.parent / "history").is_dir()
        ):
            ledger = supplied.parent.parent
    else:
        valid_day(target)
        day, content = target, None

    if version is not None and not re.fullmatch("[0-9a-f]{64}", version):
        raise ValueError("Invalid version / 版本有误")
    prefix = f"versions/{version}/" if version else ""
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
                    public = replay(*stamps[PUBLIC])
                return public
            if name in stamps:
                return replay(*stamps[name])
            # Older records may predate mirroring. Time proofs can be upgraded later.
            return download(DATA + "mcp-data/archive/" + prefix + name, optional)
        name = prefix + name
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
    early = day < next(iter(records)) and content is None
    if early:
        record = next((r for r in records.values() if r["key_sha256"]), None)
        if not record:
            raise OSError(f"{day} no covering signature / 没有后续签名覆盖")
    elif day not in records:
        raise ValueError(f"{day} absent from archive / 存档中没有这一天")
    else:
        record = records[day]
    anchor = record["date"]
    if mirror is not None and record["key_sha256"] is None:
        raise ValueError("signature expected / 第三方副本缺少签名声明")
    raw = encode(record)
    if raw != read(anchor + ".json") or content is not None and content != raw:
        raise ValueError(f"{anchor} manifest differs / 清单不符")
    if mirror is not None and pinned and read(PUBLIC).strip() != pinned.read_bytes().strip():
        raise ValueError("public key differs / 第三方副本与留存的公钥不符")
    signed = signature(record, read, pinned)
    head = next(reversed(records))
    if mirror is not None:
        for _, path in stamps.values():
            if "/" in path and path.split("/")[1] != digest(raw):
                raise ValueError("Copies differ / 副本版本不符")
        if not version:
            saved = f"versions/{digest(raw)}/"
            if download(DATA + "mcp-data/archive/" + saved + day + ".json", True) == raw:
                version, prefix = digest(raw), saved
    if version:
        if day != head or digest(raw) != version or not record["key_sha256"]:
            raise ValueError("Signed version differs / 签名版本不符")
        proof = time_proofs(raw, read, check_time, pinned)
        scope = "Earlier signed list / 早前签名清单"
        if private:
            check_original(private, record)
            scope += " · all four original files match / 四份原始文件一致"
        return f"{day} {scope} · {signed} · {proof}"
    base = DATA + "mcp-data/history/"
    marker = ledger / "history/window.json" if ledger else None
    data = (marker.read_bytes() if marker.exists() else None) if ledger else download(base + "window.json", True)
    if not ledger:
        observed[base + "window.json"] = data
    cutoff = ""
    cuts = []
    if data is not None:
        # The old Git revision may no longer be public. The signed digest
        # authenticates the exact manifest prefix even while the site catches up.
        current = (ledger / "history/manifest.jsonl").read_bytes() if ledger else download(base + "manifest.jsonl")
        if not ledger:
            observed[base + "manifest.jsonl"] = current
        lines = current.splitlines(keepends=True)
        rows = [json.loads(line) for line in lines]
        if not rows or not all(isinstance(r, dict) and isinstance(r.get("date"), str) for r in rows):
            raise ValueError("invalid manifest.jsonl / 历史清单无效")
        cuts = window(data, rows[-1]["date"])
        cutoff = cuts[-1]["before"]
        published = b"".join(line for line, row in zip(lines, rows) if row["date"] <= head)
    elif ledger:
        published = (ledger / "history" / "manifest.jsonl").read_bytes()
    else:
        published = download(f"{DATA}{records[head]['revision']}/history/manifest.jsonl")
    check_history(records, published)

    for d, entry in records.items():
        if d != anchor:
            if read(d + ".json") != encode(entry):
                raise ValueError(f"{d} manifest differs / 清单不符")
            signature(entry, read, pinned if entry["key_sha256"] else None)
        if d < cutoff:
            continue
        name = f"snapshots/{d}.json.gz"
        source = (ledger / "history" / name).open("rb") if ledger else fetch(f"{DATA}mcp-data/history/{name}")
        if file_digest(source) != entry["files"][name]:
            raise ValueError(f"{name} differs / 快照不符")

    proof = time_proofs(raw, read, check_time, pinned)
    if cutoff:  # what every date shares is checked first, whichever date was asked for
        added = check_branch(published, current)
        visible = [r for r in rows if r["date"] >= cutoff]
        events = (ledger / "history/events.jsonl").read_bytes() if ledger else download(base + "events.jsonl")
        check_event_tail(visible, events.splitlines(keepends=True))
        if not added:
            latest = (ledger / "history/latest.json.gz").open("rb") if ledger else fetch(base + "latest.json.gz")
            if file_digest(latest) != records[head]["files"]["latest.json.gz"]:
                raise ValueError("latest.json.gz differs / 分支文件内容不符")
        sync = branch_status(added, mirror is not None)
    if early:
        if not cutoff and ledger:
            for name in ("events.jsonl", "latest.json.gz"):
                if file_digest((ledger / "history" / name).open("rb")) != records[head]["files"][name]:
                    raise ValueError(f"{name} differs / 文件内容不符")
            sync = ""
        elif not cutoff:
            sync = check_branch_files(published, records[head]["files"], True, mirrored=mirror is not None)
        status = check_early(day, record, published, cuts, ledger, private, base)
        result = (
            f"{day} {status} · covered by later signature / 后续签名覆盖 {anchor} ({signed})"
            f" · no independent signature or time proof for this day / 当天没有独立签名或时间证明"
            f" · {anchor} {proof}{sync}"
        )
        return result if report else f"{result}\n{dates}"
    if cutoff:
        if private:
            check_original(private, record)
            status = "all four original files match / 四份原始文件一致"
        elif day < cutoff:
            status = "Full record is private, fingerprint verified / 完整记录不公开，指纹已核实"
        else:
            status = "public snapshot and daily events match / 公开快照与当天变化一致"
        result = f"{day} {status} · {signed} · {proof}{sync}"
        return result if report else f"{result}\n{dates}"

    for name, expected in record["files"].items():
        if private or name.startswith("snapshots/") or (name == "manifest.jsonl" and day == head):
            continue
        revision = record["revision"]
        if not ledger:
            source = fetch(f"{DATA}{revision}/history/{name}")
        elif day != head:
            # Retrieve the version before later appends or replacement of latest.json.gz.
            source = io.BytesIO(original(ledger, revision, "history/" + name))
        else:
            source = (ledger / "history" / name).open("rb")
        if file_digest(source) != expected:
            raise ValueError(f"{name} differs / 文件内容不符")
    sync = (
        ""
        if ledger
        else check_branch_files(published, records[head]["files"], day == head, mirrored=mirror is not None)
    )
    if private:
        check_original(private, record)
    result = f"{day} files and links match / 文件和清单顺序一致 · {signed} · {proof}{sync}"
    return result if report else f"{result}\n{dates}"


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", help="YYYY-MM-DD or manifest file / 日期或清单文件")
    parser.add_argument("--version", help="Check an earlier signed list / 核实早前签名清单")
    parser.add_argument("--ledger", type=Path, help="local mcp-data checkout / 本地 mcp-data 分支目录")
    parser.add_argument("--private", type=Path, help="full private Git clone / 完整私有 Git 副本目录")
    parser.add_argument(
        "--mirror",
        metavar="URL",
        nargs="+",
        help="Wayback manifest URL, optionally followed by signature, daily list and key URLs / 清单副本地址，可依次附上签名、汇总和公钥副本地址",
    )
    parser.add_argument("--key", type=Path, help="require a saved public key / 必须匹配留存的公钥")
    parser.add_argument(
        "--time", action="store_true", help="require a verified time proof / 要求至少一份时间证明通过核实"
    )
    opts = parser.parse_args(args)
    try:
        print(
            "一致 / MATCH",
            verify(
                opts.target,
                opts.ledger,
                opts.key,
                opts.time,
                report=print,
                private=opts.private,
                mirror=opts.mirror,
                version=opts.version,
            ),
        )
        return 0
    except (FileNotFoundError, ValueError) as exc:
        print("不一致 / MISMATCH", exc)
        return 1
    except (ImportError, OSError, HTTPException, subprocess.SubprocessError) as exc:
        print("无法核实 / CHECK FAILED", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
