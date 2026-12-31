"""Confirm a finished full run and save its exact record on mcp-data."""

import base64
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

MARKER = "last-full-success.json"
CONFIRM = "Confirm all daily checks / 确认当天检查全部完成"
LEGACY = "Mark today's full run as complete (full runs later today are then cancelled)"
REPAIR = (
    "Open Repair daily record in Actions and check the original run number. / "
    "请在 Actions 中打开“修复每日记录”，核对原任务编号。"
)
RETRY = "Could not check the record. Try again later. / 暂时无法核对记录，请稍后重试。"


def done_day(text):
    """The day in a marker, or None if the text is not a valid marker."""
    try:
        d = json.loads(text)
    except Exception:
        return None
    day = d.get("day") if isinstance(d, dict) else None
    try:
        return day if date.fromisoformat(day).isoformat() == day else None
    except (ValueError, TypeError):
        return None


def api(repo, path, body=None, missing=False):
    cmd = ["gh", "api", f"repos/{repo}/{path}"]
    if body is not None:
        cmd += ["-X", "PUT", "--input", "-"]
    # One lost answer must not stop the day's start. A write is sent once: save() reads it back and decides.
    for wait in (5, 20, None) if body is None else (None,):
        try:
            result = subprocess.run(
                cmd, input=json.dumps(body) if body else None, capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                return json.loads(result.stdout)
            if missing and "HTTP 404" in result.stderr:
                return None
        except (ValueError, subprocess.TimeoutExpired):
            pass
        if wait:
            time.sleep(wait)
    raise OSError(RETRY)


def remote(repo, name):
    entry = api(repo, f"contents/{name}?ref=mcp-data", missing=True)
    if entry is None:
        return None, None
    return base64.b64decode("".join(entry["content"].split()), validate=True), entry["sha"]


def identity(origin):
    run, attempt = origin["run"], origin["attempt"]
    if any(type(n) is not int or n <= 0 for n in (run, attempt)):
        raise ValueError
    return run, attempt


def confirmed(repo, origin):
    run, attempt = identity(origin)
    path = f"actions/runs/{run}/attempts/{attempt}"
    info = api(repo, path)
    if (
        info["id"] != run
        or info["run_attempt"] != attempt
        or info["path"] != ".github/workflows/mcp-score.yml"
        or info["head_branch"] != "main"
        or info["head_repository"]["full_name"] != repo
        or info["display_title"] != "MCP Transparency Score (full)"
        or info["event"] not in ("schedule", "workflow_dispatch")
        or info["status"] != "completed"
    ):
        raise ValueError
    jobs = api(repo, path + "/jobs?per_page=100")
    for job in jobs["jobs"]:
        if job["name"] == "settle":
            for step in job["steps"]:
                if step["name"] in (CONFIRM, LEGACY) and step["conclusion"] == "success":
                    if not step["completed_at"]:
                        raise ValueError
                    return step["completed_at"]
            return None
    raise ValueError


def scan(raw, today):
    day = done_day(raw)
    if not day or day > today:
        return None
    try:
        origin = json.loads(raw)["producers"]["settle"]
        identity(origin)
    except (TypeError, KeyError, ValueError):
        return None
    return day, origin


def check_snapshot(repo, ref, raw, day):
    import publication

    chain = publication.V.chain(historical(repo, ref, "archive/chain.jsonl"))
    latest = next(reversed(chain))
    snapshot = historical(repo, ref, f"history/snapshots/{latest}.json.gz")
    publication.check_binding(raw, day, chain[latest], snapshot)


def pending(repo, today):
    """A finished scan with a lost final write must not start another scan."""
    try:
        raw, _ = remote(repo, "rebuild.json")
        if raw is None:
            return False
        record = scan(raw, today)
        if not record:
            raise SystemExit(REPAIR)
        day, origin = record
        if day == today:
            return bool(confirmed(repo, origin))
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit(RETRY) from None
    try:
        check_snapshot(repo, "mcp-data", raw, day)
    except (OSError, subprocess.SubprocessError):
        raise SystemExit(RETRY) from None
    except Exception:
        raise SystemExit(REPAIR) from None
    return False


def save(repo, raw, today, repair=False):
    day = done_day(raw)
    if not day or day > today:
        raise SystemExit(REPAIR)
    for attempt in range(3):
        try:
            old, sha = remote(repo, MARKER)
            if old == raw:
                return
            previous = done_day(old)
            if old is not None:
                if previous and day < previous <= today:
                    raise SystemExit(REPAIR)
                if not repair and (not previous or previous >= day):
                    raise SystemExit(REPAIR)
            body = {
                "branch": "mcp-data",
                "message": f"Daily record / 每日记录 {day}",
                "content": base64.b64encode(raw).decode(),
            }
            if sha:
                body["sha"] = sha
            try:
                api(repo, f"contents/{MARKER}", body)
            except OSError:
                pass  # The server may have saved the file before the response was lost.
            if remote(repo, MARKER)[0] == raw:
                return
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if attempt < 2:
            time.sleep(5)
    raise SystemExit("Save not confirmed. / 未能确认保存成功。" + REPAIR)


def historical(repo, ref, name):
    # Files travel as base64 text: gh rewrites raw output as text and stops on compressed files.
    entry = api(repo, f"contents/{name}?ref={ref}")
    if entry["encoding"] != "base64":  # over 1 MB, GitHub lists the file without its content
        entry = api(repo, f"git/blobs/{entry['sha']}")
    raw = base64.b64decode("".join(entry["content"].split()), validate=True)
    if len(raw) != entry["size"]:
        raise OSError(RETRY)
    return raw


def snapshots(repo, today):
    page = 1
    while True:
        changes = api(repo, f"commits?sha=mcp-data&path=rebuild.json&per_page=100&page={page}")
        for change in changes:
            ref = change["sha"]
            raw = historical(repo, ref, "rebuild.json")
            record = scan(raw, today)
            if record:
                yield ref, raw, *record
        if len(changes) < 100:
            return
        page += 1


def recover(repo, number, today):
    import publication

    ledger = Path("ledger")
    try:
        if not number.isdecimal():
            raise ValueError
        current, sha = remote(repo, "rebuild.json")
        replacement = None
        damaged = current is not None and not scan(current, today)
        for ref, raw, day, origin in snapshots(repo, today):
            if damaged and replacement is None:
                # Restore only the inputs bound to the latest day, even when repairing an older run.
                publication.check_binding(
                    raw, day, publication.head(ledger), (ledger / f"history/snapshots/{day}.json.gz").read_bytes()
                )
                replacement = raw
            if str(origin["run"]) == number:
                check_snapshot(repo, ref, raw, day)
                break
        else:
            raise ValueError
        finished = confirmed(repo, origin)
        if not finished:
            raise ValueError
        record = {"day": day, **origin, "finished_at": finished, "completed_by": origin["run"]}
    except Exception:
        raise SystemExit("Cannot confirm this run. Nothing changed. / 无法确认该任务已完成，未更改记录。") from None
    save(repo, publication.V.encode(record), today, repair=True)
    if replacement is not None:
        try:
            api(
                repo,
                "contents/rebuild.json",
                {
                    "branch": "mcp-data",
                    "sha": sha,
                    "message": f"Restore daily inputs / 恢复每日资料 {number}",
                    "content": base64.b64encode(replacement).decode(),
                },
            )
            if remote(repo, "rebuild.json")[0] != replacement:
                raise SystemExit(REPAIR)
        except (OSError, ValueError, TypeError, KeyError):
            raise SystemExit(REPAIR) from None


if __name__ == "__main__":
    repo = os.environ["GITHUB_REPOSITORY"]
    today = datetime.now(timezone.utc).date().isoformat()
    action, value = sys.argv[1:]
    if action == "save":
        save(repo, Path(value).read_bytes(), today)
    elif action == "repair":
        recover(repo, value, today)
    else:
        raise SystemExit(REPAIR)
