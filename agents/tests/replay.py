"""Gate 3 proof: every bug in regressions.json is caught by its tests. For each entry the code as it was
before the fix (`before`: a commit; or `mutate`: the bug put back by hand where the fix came before the
first commit) runs today's tests, which must fail there and pass on the current code.

  python agents/tests/replay.py [--write] [-v] [ID ...]    # needs the full git history (fetch-depth: 0)

Python tests run by name with unittest; a "ts:" test runs with vitest against the old mcp-server/src.
Writes agents/tests/replay.json with --write; without it, checks that the stored results still hold."""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
CODE = ("agents", "mcp-score", ".github")  # replaced by their old version; tests always come from today


def sh(*a, cwd=ROOT, ok=(0,)):
    r = subprocess.run(a, cwd=cwd, capture_output=True, text=True)
    if r.returncode not in ok:
        raise SystemExit(f"{' '.join(a)}: {r.stderr[-500:]}")
    return r


def tree(before=None, mutate=(), add=()):
    """A copy of the repository with old source code (or the bug put back) and today's tests."""
    d = tempfile.mkdtemp()
    for top in CODE + ("mcp-server",):
        if not os.path.exists(os.path.join(ROOT, top)):
            continue
        shutil.copytree(os.path.join(ROOT, top), os.path.join(d, top), symlinks=True,
                        ignore=shutil.ignore_patterns("node_modules", "__pycache__", "dist", "data"))
    os.symlink(os.path.join(ROOT, "mcp-server", "node_modules"), os.path.join(d, "mcp-server", "node_modules"))
    if before:
        for top in CODE:
            for f in sh("git", "ls-tree", "-r", "--name-only", before, top).stdout.split():
                if "/tests/" in f or not f.endswith((".py", ".css", ".yml", ".txt")):
                    continue
                os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
                open(os.path.join(d, f), "wb").write(sh("git", "show", f"{before}:{f}").stdout.encode())
        for f in sh("git", "ls-tree", "-r", "--name-only", before, "mcp-server/src").stdout.split():
            open(os.path.join(d, f), "w").write(sh("git", "show", f"{before}:{f}").stdout)
    for f, old, new in mutate:
        p = os.path.join(d, f)
        s = open(p, encoding="utf-8").read()
        if old not in s:
            raise SystemExit(f"mutation does not apply to today's {f}: {old[:60]}")
        open(p, "w", encoding="utf-8").write(s.replace(old, new))
    for f, body in add:
        open(os.path.join(d, f), "w").write(body)
    return d


def run(d, name):
    """'pass', 'fail' (an assertion failed) or 'error' (the test could not run on that code)."""
    if name.startswith("ts:"):
        r = subprocess.run(["npx", "vitest", "run", "test/agents.test.ts", "-t", name[3:], "--reporter=json"],
                           cwd=os.path.join(d, "mcp-server"), capture_output=True, text=True)
        try:
            rep = json.loads(r.stdout[r.stdout.index("{"):])
            res = [t for f in rep["testResults"] for t in f["assertionResults"] if t["title"] == name[3:]]
            if not res:
                return "error"
            return "pass" if all(t["status"] == "passed" for t in res) else "fail"
        except ValueError:
            return "error"
    cls, meth = name.split(".")
    mod = "test_agents"
    for m in ("test_agents", "test_invariants", "test_gates"):
        chk = subprocess.run([sys.executable, "-c", f"import sys; sys.path[:0]=['{d}/agents/tests']; import {m} as x; x.{cls}.{meth}"],
                             capture_output=True, cwd=d)
        if chk.returncode == 0:
            mod = m
            break
    r = subprocess.run([sys.executable, "-m", "unittest", f"{mod}.{cls}.{meth}"], cwd=os.path.join(d, "agents", "tests"),
                       capture_output=True, text=True, timeout=900)
    tail = r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ""
    if r.returncode == 0:
        return "pass"
    if "failures=" in tail:
        return "fail"
    # An exception raised inside the code under test is the bug showing (a crash); one raised in the test
    # itself (a function that did not exist yet) only means the test cannot run on that code.
    frames = [os.path.normpath(l.strip()[6:].split('"')[0]) for l in r.stderr.splitlines() if l.strip().startswith('File "')]
    frames = [f for f in frames if f.startswith(d)]  # frames of this copy of the repository, not the standard library
    last = frames[-1] if frames else ""
    inside = bool(last) and "/tests/" not in last
    if VERBOSE:
        print("   ", name, "|", last.strip()[:150], "|", tail[:120], "|", [l for l in r.stderr.splitlines() if "Error" in l][-1:])
    return "crash" if inside else "error"


def main(write):
    led = json.load(open(os.path.join(HERE, "regressions.json"), encoding="utf-8"))
    out, trees = {}, {}
    now = tree()
    try:
        for b in led:
            if ONLY and b["id"] not in ONLY:
                continue
            rp = b.get("replay") or {}
            key = json.dumps(rp, sort_keys=True)
            if key not in trees:
                trees[key] = tree(rp.get("before"), rp.get("mutate", ()), rp.get("add", ()))
            res = {"before": {t: run(trees[key], t) for t in b["tests"]}, "now": {t: run(now, t) for t in b["tests"]}}
            res["caught"] = all(v == "pass" for v in res["now"].values()) and any(v in ("fail", "crash") for v in res["before"].values())
            out[b["id"]] = res
            print(b["id"], "caught" if res["caught"] else "NOT CAUGHT", res["before"], flush=True)
    finally:
        for d in list(trees.values()) + [now]:
            shutil.rmtree(d, ignore_errors=True)
    path = os.path.join(HERE, "replay.json")
    if write:
        json.dump(out, open(path, "w"), indent=1, sort_keys=True)
    missed = [k for k, v in out.items() if not v["caught"]]
    print(f"{len(out) - len(missed)} of {len(out)} bugs caught by their tests on the code before the fix")
    return 1 if missed else 0


VERBOSE = "-v" in sys.argv
ONLY = [a for a in sys.argv[1:] if not a.startswith("-")]

if __name__ == "__main__":
    sys.exit(main("--write" in sys.argv))
