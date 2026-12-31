"""Save public daily files at the Internet Archive. 将每日公开文件保存到互联网档案馆。"""

import argparse
import hashlib
import json
import math
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.error import HTTPError

from verify_daily import ARCHIVE, PUBLIC, WAYBACK, capture_time, chain, digest, encode, first_versions, replay


def retry_after(value):
    if value:
        try:
            if value.isascii() and value.isdecimal():
                return int(value)
            return parsedate_to_datetime(value).timestamp() - time.time()
        except (ValueError, TypeError, OverflowError, OSError):
            pass
    return 0


def save(name, expected):
    # Anonymous Save Page Now. Read the capture location without following a login or error redirect.
    conn = HTTPSConnection("web.archive.org", timeout=60)
    try:
        conn.request("GET", "/save/" + ARCHIVE + name, headers={"User-Agent": "Synthfide/1.0 (+%s)" % ARCHIVE})
        with conn.getresponse() as response:
            if not 200 <= response.status < 400:
                return {"error": f"http_{response.status}"}, retry_after(response.getheader("Retry-After"))
            url = response.getheader("Content-Location") or response.getheader("Location") or ""
    finally:
        conn.close()
    if url.startswith("/web/"):
        url = WAYBACK + url
    stamp = capture_time(url, name)
    if replay(stamp, name) != expected:
        return {"error": "content_differs"}, 0
    return {"url": url}, 0


def submit(name, expected):
    try:
        return save(name, expected)
    except HTTPError as exc:
        exc.close()
        return {"error": f"replay_http_{exc.code}"}, retry_after((exc.headers or {}).get("Retry-After"))
    except TimeoutError:
        return {"error": "timeout"}, 0
    except (HTTPException, OSError):
        return {"error": "network"}, 0
    except ValueError:
        return {"error": "invalid_capture_url"}, 0


def previous_versions(archive):
    path = archive / "versions.jsonl"
    return [json.loads(line) for line in path.read_bytes().splitlines()] if path.exists() else []


def queued(day, version, published=None):
    row = {"date": day, "status": "queued", "version": version}
    if published:
        row["published"] = published
    return row


def queue_published(archive, published, output):
    # The branch may already contain newer days. Only the exact published prefix
    # identifies a deployment, and only its signed head gets a queue entry.
    prefix = hashlib.sha256()
    for day, record in chain((archive / "chain.jsonl").read_bytes()).items():
        prefix.update(encode(record))
        if prefix.hexdigest() == published:
            row = encode(queued(day, digest(encode(record)), published)) if record["key_sha256"] else b""
            output.write_bytes(row)
            return
    for old in previous_versions(archive):
        if old["chain"] == published:
            output.write_bytes(encode(queued(old["date"], old["version"], published)))
            return
    raise ValueError("published list not found / 找不到已发布的清单汇总")


def mirror(archive, published, output=None):
    index = (archive / "chain.jsonl").read_bytes()
    if digest(index) != published:
        raise ValueError("published list differs / 已发布的清单汇总与分支不符")
    records = chain(index)
    head = next(reversed(records))
    log = archive / "mirrors.jsonl"
    output = output or log

    def append(row):
        with output.open("ab") as out:
            out.write(encode(row))

    # Each logged day schedules all four files. This also resumes older logs
    # that only contain a first failed attempt and its Retry-After.
    versions = {d: digest(encode(r)) for d, r in records.items()}
    catalog = previous_versions(archive)
    legacy = first_versions(catalog)
    earlier = [(old["date"], old["version"]) for old in catalog]
    jobs = {}
    ready = 0
    if log.exists():
        for line in log.read_bytes().splitlines():
            row = json.loads(line)
            day = row["date"]
            version = row.get("version", legacy.get(day, versions.get(day)))
            files = jobs.setdefault((day, version), {})
            if "file" in row:
                files.setdefault(row["file"], []).append(row)
            if "checked_at" in row:
                checked = datetime.fromisoformat(row["checked_at"]).timestamp()
                ready = max(ready, checked + row.get("retry_after", 21))

    deadline = time.monotonic() + 20 * 60
    wait = max(0, ready - time.time())
    active = (head, versions[head])
    for day, version in [*earlier, *versions.items()]:
        key = day, version
        if not records[day]["key_sha256"] or (key != active and key not in jobs):
            continue
        prefix = "" if version == versions[day] else f"versions/{version}/"
        if prefix and digest((archive / prefix / (day + ".json")).read_bytes()) != version:
            raise ValueError("Earlier list differs / 早前清单不符")
        for name in (day + ".json", day + ".json.sig", "chain.jsonl", PUBLIC):
            attempts = jobs.get(key, {}).get(name, [])
            if any("url" in r or r.get("error") == "chain_advanced" for r in attempts) or len(attempts) >= 2:
                continue
            if name == "chain.jsonl" and day != head and not prefix:
                # Save Page Now would fetch the new list from this mutable URL.
                append({"date": day, "version": version, "file": name, "error": "chain_advanced"})
                continue
            expected = (archive / prefix / name).read_bytes()
            for attempt in range(len(attempts) + 1, 3):
                if wait > deadline - time.monotonic():
                    # A cooldown on an older job can block even the first attempt today.
                    if records[head]["key_sha256"] and active not in jobs:
                        append(queued(*active))
                    return
                if wait:
                    time.sleep(wait)
                result, delay = submit(prefix + name, expected)
                wait = max(21, math.ceil(delay))
                row = {
                    "date": day,
                    "version": version,
                    "file": name,
                    "attempt": attempt,
                    "checked_at": datetime.fromtimestamp(time.time(), UTC).isoformat(),
                    **result,
                }
                if wait > 21:
                    row["retry_after"] = wait
                append(row)
                jobs.setdefault(key, {})
                print(day, name, result)
                if "url" in result:
                    break


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", action="store_true", help="record the published day without contacting Wayback")
    parser.add_argument("archive", type=Path)
    parser.add_argument("published")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.queue:
        if args.output is None:
            parser.error("--queue requires a separate output file")
        queue_published(args.archive, args.published, args.output)
    else:
        mirror(args.archive, args.published, args.output)
