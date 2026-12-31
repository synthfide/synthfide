"""Keep daily originals in a separate Git repository. 完整记录在独立仓库保存。"""

import gzip
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import timedelta
from email.utils import mktime_tz, parsedate_tz
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import history as H
import verify_daily as V

HISTORIES = ("history", "agents/history", "outcomes/history", "delegations/history")
BRANCH = "refs/heads/ledger"
MAX_WAIT = 600  # seconds; a longer rate limit stops the run, and the next one starts afresh


def git(repo, *args, env=None):
    if args[0] == "commit-tree":
        env = dict(os.environ)
        for role in ("AUTHOR", "COMMITTER"):
            env[f"GIT_{role}_NAME"] = "github-actions[bot]"
            env[f"GIT_{role}_EMAIL"] = "41898282+github-actions[bot]@users.noreply.github.com"
    return (
        subprocess.run(["git", "-C", str(repo), *args], check=True, stdout=subprocess.PIPE, env=env)
        .stdout.decode()
        .strip()
    )


def asked_wait(exc, pause):
    """Seconds to wait before asking GitHub again, never less than it names; None when asking again is no use."""
    after, reset = exc.headers.get("Retry-After") or "", exc.headers.get("X-RateLimit-Reset") or ""
    named = [int(after)] if after.isdecimal() else []
    if date := parsedate_tz(after):  # the header may also hold an HTTP date
        named.append(max(1, mktime_tz(date) - int(time.time()) + 1))
    if exc.headers.get("X-RateLimit-Remaining") == "0" and reset.isdecimal():
        named.append(max(1, int(reset) - int(time.time()) + 1))
    if exc.code >= 500:
        return max([pause, *named])
    if exc.code not in (403, 429):
        return None
    if named:
        return max(named)
    # a secondary limit may name no time and say so only in the body; GitHub asks for at least a minute then
    text = f"{exc.reason} {exc.read(4096).decode('utf-8', 'replace')}".lower()
    return 60 if exc.code == 429 or "rate limit" in text else None


def github(path):
    """GET from the GitHub API. The run's own token (GH_TOKEN, valid only for this repository and this run) lifts
    the limit of 60 requests an hour that all jobs behind one address share. After a rate limit the request is
    repeated when GitHub allows it, unless that is more than MAX_WAIT away; a server error is repeated soon. Every
    other answer goes to the caller."""
    request = Request("https://api.github.com" + path)
    if token := os.environ.get("GH_TOKEN"):
        request.add_unredirected_header("Authorization", "Bearer " + token)  # never follows a redirect elsewhere
    for pause in (5, 20, 60, None):
        try:
            return urlopen(request, timeout=20)
        except HTTPError as exc:
            wait = pause and asked_wait(exc, pause)  # no pause left: this was the last try
            if wait is None or wait > MAX_WAIT:
                raise
            time.sleep(wait)


def connect(tmp, key):
    name = os.environ.get("LEDGER_REPOSITORY") or "synthfide/synthfide-ledger"
    if not re.fullmatch(r"[\w-]+/[\w.-]+", name, re.ASCII) or name.endswith(".git"):
        raise ValueError("invalid repository / 仓库名无效")
    # Require both invisibility and authenticated SSH access. The run's token has no access to other private
    # repositories, so 404 still means "not public"; a token that could see it stops here, as a public one does.
    try:
        with github("/repos/" + name):
            raise ValueError("public destination / 目标仓库公开可见")
    except HTTPError as exc:
        if exc.code != 404:
            raise
    with github("/meta") as response:
        hosts = json.load(response)["ssh_keys"]
    identity, known = tmp / "key", tmp / "known_hosts"
    identity.touch(mode=0o600)
    identity.write_text(key.strip() + "\n", encoding="ascii")
    known.write_text("".join(f"github.com {k}\n" for k in hosts), encoding="ascii")
    command = shlex.join(
        [
            "ssh",
            "-F",
            "/dev/null",
            "-i",
            str(identity),
            "-oBatchMode=yes",
            "-oIdentitiesOnly=yes",
            "-oStrictHostKeyChecking=yes",
            f"-oUserKnownHostsFile={known}",
        ]
    )
    return f"git@github.com:{name}.git", dict(os.environ, GIT_SSH_COMMAND=command)


def fetch(tmp, remote, env, *, empty=False):
    repo = tmp / "repo"
    repo.mkdir()
    git(repo, "init", "--bare", "-q")
    if not empty or git(repo, "ls-remote", "--heads", remote, BRANCH, env=env):
        git(repo, "fetch", "-q", "--no-tags", remote, f"{BRANCH}:{BRANCH}", env=env)
    return repo


def save(public, tmp, remote, env, revision):
    # Only the private repository imports objects. Public pushes never see private refs.
    repo = fetch(tmp, remote, env, empty=True)
    git(repo, "fetch", "-q", "--no-tags", str(public.resolve()), "HEAD")
    if git(repo, "rev-parse", "FETCH_HEAD") != revision:
        raise ValueError("source changed / 来源版本已变化")
    previous = git(repo, "for-each-ref", "--format=%(objectname)", BRANCH)
    parents = ["-p", previous] if previous else []
    new = git(repo, "commit-tree", revision + "^{tree}", *parents, "-p", revision, "-m", "Daily originals")
    return push_checked(repo, tmp, remote, env, new, revision)


def push_checked(repo, tmp, remote, env, new, revision=None):
    git(repo, "push", "-q", remote, f"{new}:{BRANCH}", env=env)
    # A fresh object database, with no local alternates or shared objects.
    check = tmp / "readback"
    check.mkdir()
    copy = fetch(check, remote, env)
    if git(copy, "rev-parse", BRANCH) != new:
        raise ValueError("backup tip changed / 私有副本版本有变")
    if revision:
        git(copy, "merge-base", "--is-ancestor", revision, BRANCH)
    git(copy, "fsck", "--full", "--no-dangling", BRANCH)
    return copy


def save_backfill(work, name, lower, before, key):
    """Save the disjoint segment without ever indexing its files in the public repository."""
    if not key.strip():
        raise ValueError(f"{name} backfill pending / 补录待私有保存")
    with tempfile.TemporaryDirectory() as root:
        tmp = Path(root)
        remote, env = connect(tmp, key)
        repo = fetch(tmp, remote, env, empty=True)
        previous = git(repo, "for-each-ref", "--format=%(objectname)", BRANCH)
        tree = tmp / "segment"
        segment = tree / name
        (segment / "snapshots").mkdir(parents=True)
        for path in (work / "snapshots").glob("*.json.gz"):
            if lower <= path.name[:-8] < before:
                shutil.copyfile(path, segment / "snapshots" / path.name)
        for filename in ("manifest.jsonl", "latest.json.gz"):
            shutil.copyfile(work / filename, segment / filename)
        copy_events(work, segment, lower, before)
        git(
            tree,
            f"--git-dir={repo.resolve()}",
            f"--work-tree={tree.resolve()}",
            "-c",
            "core.autocrlf=false",
            "add",
            "-f",
            "--",
            name,
        )
        parents = ["-p", previous] if previous else []
        revision = git(repo, "commit-tree", git(repo, "write-tree"), *parents, "-m", "Delayed daily records")
        copy = push_checked(repo, tmp, remote, env, revision)
        for path in segment.rglob("*"):
            if path.is_file() and V.original(copy, revision, path.relative_to(tree).as_posix()) != path.read_bytes():
                raise ValueError(f"{path.name} backfill differs / 补录回读不符")
        return revision


def checked(folder):
    problems = H.verify(folder)
    if problems:
        raise ValueError(f"{folder}: {problems[:3]}")


def cuts(folder):
    path = folder / "window.json"
    return V.window(path.read_bytes()) if path.exists() else []


def changes(folder, doc):
    (folder / "changes.json.gz").write_bytes(gzip.compress(H._canon(doc), compresslevel=6, mtime=0))


def slice_changes(folder, before):
    doc = H._read_gz(folder / "changes.json.gz")
    if doc:
        doc["events"] = {
            n: kept for n, rows in doc["events"].items() if (kept := [r for r in rows if r["date"] >= before])
        }
        doc["servers"] = {n: r for n, r in doc["servers"].items() if r.get("last_seen", doc["date"]) >= before}
        changes(folder, doc)


def moved_name(name, as_of, moves):
    for move in moves:
        if move["date"] > as_of and move["from"] == name:
            name = move["to"]
    return name


def restore(public, private, name, dest):
    """Rejoin disjoint prefixes in a disposable directory outside the public checkout."""
    source = public / name
    if not source.exists():
        dest.mkdir(parents=True)
        return
    shutil.copytree(source, dest)
    checkpoints = cuts(source)
    if not checkpoints or not private:
        return
    rows = H._manifest_lines((source / "manifest.jsonl").read_bytes())
    pending = iter(rows)
    row = next(pending, None)
    doc = H._read_gz(source / "changes.json.gz")
    with (dest / "events.jsonl").open("wb") as events:
        for cut in checkpoints:
            rev, before = cut["revision"], cut["before"]

            def read(path):
                return V.original(private, rev, name + "/" + path)

            while row and row["date"] < before:
                path = f"snapshots/{row['date']}.json.gz"
                (dest / "snapshots").mkdir(exist_ok=True)
                (dest / path).write_bytes(read(path))
                row = next(pending, None)
            for line in read("events.jsonl").splitlines(keepends=True):
                if json.loads(line)["date"] < before:
                    events.write(line)
            if doc and git(private, "ls-tree", rev, "--", name + "/changes.json.gz"):
                old = json.loads(gzip.decompress(read("changes.json.gz")))
                moves = doc.get("moves", [])
                for n, records in old["events"].items():
                    n = moved_name(n, old["date"], moves)
                    older = [r for r in records if r["date"] < before]
                    if older:
                        doc["events"][n] = older + doc["events"].get(n, [])
                for n, r in old["servers"].items():
                    n = moved_name(n, old["date"], moves)
                    seen = r.get("last_seen", old["date"])
                    if seen < before and seen > doc["servers"].get(n, {}).get("last_seen", ""):
                        doc["servers"][n] = dict(r, last_seen=seen)
        events.write((source / "events.jsonl").read_bytes())
    if doc:
        doc["events"] = H.CH.recent(doc, doc["date"], H.CH.RETENTION_DAYS)
        expiry = (V.valid_day(doc["date"]) - timedelta(days=H.CH.RETENTION_DAYS)).isoformat()
        doc["servers"] = {n: r for n, r in doc["servers"].items() if r.get("last_seen", doc["date"]) > expiry}
        for rows_for_name in doc["events"].values():
            rows_for_name.sort(key=lambda r: r["date"], reverse=True)
        changes(dest, doc)
    if not (dest / "latest.json.gz").exists():
        (dest / "latest.json.gz").write_bytes(read("latest.json.gz"))
    (dest / "window.json").unlink()
    (dest / "removed.json").unlink(missing_ok=True)
    checked(dest)


def view(public, dest, names, key):
    """An unavailable private clone leaves the public input unchanged."""
    dest.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as root:
        private = None
        needs_private = any(cuts(public / name) for name in names)
        if key and needs_private:
            try:
                private = fetch(Path(root), *connect(Path(root), key))
            except Exception as exc:
                print(f"Using public records / 使用公开记录 ({type(exc).__name__})")
        for name in names:
            if name not in HISTORIES:
                raise ValueError("unknown history / 记录目录无效")
            try:
                restore(public, private, name, dest / name)
            except Exception:
                if not private:
                    raise
                print(f"{name} using public records / 使用公开记录")
                if (dest / name).exists():
                    shutil.rmtree(dest / name)
                restore(public, None, name, dest / name)
            if not key or cuts(dest / name) or (private is None and needs_private):
                (dest / name / ".public-only").touch()


def for_build(public, dest, day=None):
    """Limit only temporary build inputs, even if a backup was missed for several days."""
    if public.resolve() == dest.resolve() or (dest / ".git").exists():
        raise ValueError("expected a separate build directory / 需要独立的构建目录")
    head = H._last_line(public / "history/manifest.jsonl")
    if not head and not day:
        return
    before = (V.valid_day(day or head["date"]) - timedelta(days=2)).isoformat()
    for name in HISTORIES:
        folder = dest / name
        if (folder / ".public-only").exists() and (folder / "manifest.jsonl").exists():
            trim(folder, before, git(public, "rev-parse", "HEAD"))


def copy_events(work, public, lower, upper=None):
    with (work / "events.jsonl").open("rb") as src, (public / "events.jsonl").open("wb") as dst:
        for line in src:
            day = json.loads(line)["date"]
            if day >= lower and (not upper or day < upper):
                dst.write(line)


def keep_removals(work, dest, before):
    state = H.removal_state(work, before)
    for e in state.values():
        last = e["last"]
        e["last"] = {"acknowledged": bool(last.get("acknowledged") or last.get("domain_claim") is True)}
    (dest / "removed.json").write_bytes(V.encode(state))


def project(work, public, day=None, key=""):
    """A delayed append must be recoverable privately before its public manifest advances."""
    checked(work)
    checkpoints = cuts(public)
    before = checkpoints[-1]["before"] if checkpoints else ""
    name = public.parent.name + "/history"
    if name in HISTORIES:
        head = H._last_line(public.parent.parent / "history/manifest.jsonl")
        day = max(day or "", head["date"] if head else "")
        last = H._last_line(public / "manifest.jsonl")
        rows = H._manifest_lines((work / "manifest.jsonl").read_bytes())
        limit = (V.valid_day(day or rows[-1]["date"]) - timedelta(days=2)).isoformat()
        if any((not last or r["date"] > last["date"]) and r["date"] < limit for r in rows):
            limit = min(limit, (V.valid_day(rows[-1]["date"]) + timedelta(days=1)).isoformat())
            revision = save_backfill(work, name, before, limit, key)
            checkpoints.append({"before": limit, "revision": revision})
            before = limit
    (public / "snapshots").mkdir(parents=True, exist_ok=True)
    if before:
        (public / "window.json").write_bytes(V.encode(checkpoints))
        for snap in (public / "snapshots").glob("*.json.gz"):
            if snap.name[:-8] < before:
                snap.unlink()
        if name == "agents/history":
            keep_removals(work, public, before)
    for snap in (work / "snapshots").glob("*.json.gz"):
        if snap.name[:-8] >= before and not (public / "snapshots" / snap.name).exists():
            shutil.copyfile(snap, public / "snapshots" / snap.name)
    for filename in ("manifest.jsonl", "latest.json.gz", "acknowledged.json", "changes.json.gz"):
        if filename == "latest.json.gz" and H._last_line(work / "manifest.jsonl")["date"] < before:
            (public / filename).unlink(missing_ok=True)
        elif (work / filename).exists():
            shutil.copyfile(work / filename, public / filename)
    copy_events(work, public, before)
    if before:
        slice_changes(public, before)
    checked(public)


def trim(folder, before, revision):
    checkpoints = cuts(folder)
    if checkpoints and checkpoints[-1]["before"] >= before:
        return
    rows = H._manifest_lines((folder / "manifest.jsonl").read_bytes())
    if rows[0]["date"] >= before:
        return
    if rows[-1]["date"] < before:
        if not (folder / "latest.json.gz").exists():
            return
        # A delayed writer may still fill every following day.
        before = (V.valid_day(rows[-1]["date"]) + timedelta(days=1)).isoformat()
        (folder / "latest.json.gz").unlink()
    for path in (folder / "snapshots").glob("*.json.gz"):
        if path.name[:-8] < before:
            path.unlink()
    events = folder / "events.jsonl"
    if folder.parent.name == "agents":
        keep_removals(folder, folder, before)
    events.write_bytes(
        b"".join(line for line in events.read_bytes().splitlines(keepends=True) if json.loads(line)["date"] >= before)
    )
    slice_changes(folder, before)
    checkpoints.append({"before": before, "revision": revision})
    (folder / "window.json").write_bytes(V.encode(checkpoints))
    checked(folder)


def validate(public, private, revision, tmp, cleanup=False):
    archive = public / "archive"
    records = V.chain((archive / "chain.jsonl").read_bytes())
    head = next(reversed(records))
    before = (V.valid_day(head) - timedelta(days=2)).isoformat()
    V.check_history(records, (public / "history/manifest.jsonl").read_bytes())

    def read(name, optional=False):
        path = archive / name
        return None if optional and not path.exists() else path.read_bytes()

    for day, record in records.items():
        if read(day + ".json") != V.encode(record):
            raise ValueError(f"{day} manifest differs / 清单不符")
        V.signature(record, read)
        V.check_original(private, record)
    for name in HISTORIES:
        folder = public / name
        if not folder.exists():
            continue
        checked(folder)
        for path in folder.rglob("*"):
            if path.is_file():
                relative = path.relative_to(public).as_posix()
                if V.original(private, revision, relative) != path.read_bytes():
                    raise ValueError(f"{relative} backup differs / 私有副本不符")
        full = folder
        if cuts(folder):
            restore(public, private, name, tmp / name)
            full = tmp / name
        if name == "history":
            events = V.original(private, records[head]["revision"], "history/events.jsonl")
            if cuts(folder):
                cutoff = V.window((folder / "window.json").read_bytes(), head)[-1]["before"]
                events = b"".join(
                    line for line in events.splitlines(keepends=True) if json.loads(line)["date"] >= cutoff
                )
            if events != (folder / "events.jsonl").read_bytes():
                raise ValueError("events.jsonl differs / 公开事件与清单原件不符")
            for day, record in records.items():
                path = f"snapshots/{day}.json.gz"
                if V.file_digest((full / path).open("rb")) != record["files"][path]:
                    raise ValueError(f"{day} snapshot differs / 快照不符")
            if V.file_digest((full / "latest.json.gz").open("rb")) != records[head]["files"]["latest.json.gz"]:
                raise ValueError("latest.json.gz differs / 最新记录不符")
        if cleanup and any(p.name[:-8] < before for p in (folder / "snapshots").glob("*.json.gz")):
            raise ValueError("run daily retention first / 请先运行每日保存")
    return before


def migrate(public, tmp, key, cleanup=False):
    revision = git(public, "rev-parse", "HEAD")
    if git(public, "status", "--porcelain") or git(public, "rev-parse", "--is-shallow-repository") == "true":
        raise ValueError("need clean full checkout / 需要完整且无改动的分支")
    remote, env = connect(tmp, key)
    private = save(public, tmp, remote, env, revision)
    before = validate(public, private, revision, tmp / "full", cleanup)
    if cleanup:
        if not cuts(public / "history"):
            raise ValueError("no private prefix / 尚未迁移旧记录")
        tree = git(public, "rev-parse", revision + "^{tree}")
        root = git(public, "commit-tree", tree, "-m", "Public daily records and permanent fingerprints")
        git(
            public,
            "push",
            f"--force-with-lease=refs/heads/mcp-data:{revision}",
            "origin",
            f"{root}:refs/heads/mcp-data",
        )
        return
    # Stage the entire change away from the public checkout. Nothing is pushed until every history verifies.
    for name in HISTORIES:
        folder = public / name
        if folder.exists():
            staged = tmp / "staged" / name
            shutil.copytree(folder, staged)
            trim(staged, before, revision)
            if cuts(staged):
                restore(tmp / "staged", private, name, tmp / "roundtrip" / name)
    for name in HISTORIES:
        staged = tmp / "staged" / name
        if staged.exists():
            folder = public / name
            for path in [folder / "latest.json.gz", *(folder / "snapshots").glob("*.json.gz")]:
                if path.exists() and not (staged / path.relative_to(folder)).exists():
                    path.unlink()
            shutil.copytree(staged, folder, dirs_exist_ok=True)


def main(args):
    action, ledger, *rest = args
    key = os.environ.pop("LEDGER_PRIVATE_KEY", "")
    public = Path(ledger)
    if action == "view":
        view(public, Path(rest[0]), rest[1:], key)
    elif action == "for-build":
        for_build(public, Path(rest[0]), *rest[1:])
    elif action == "project":
        project(Path(rest[0]), public, *rest[1:], key=key)
    elif action in ("move", "cleanup"):
        if not key.strip():
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
                print("LEDGER_PRIVATE_KEY missing, all files kept / 未配置 LEDGER_PRIVATE_KEY，所有文件保留", file=out)
            return
        with tempfile.TemporaryDirectory() as tmp:
            migrate(public, Path(tmp), key, action == "cleanup")
        if action == "move" and os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as out:
                print("verified=true", file=out)
    else:
        raise ValueError("unknown action / 操作无效")


if __name__ == "__main__":
    main(sys.argv[1:])
