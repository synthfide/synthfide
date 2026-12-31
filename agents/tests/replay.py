"""Gate 3 proof: every bug in regressions.json is caught by its tests. For each entry the code as it was
before the fix (`before`: a commit, whose source files replace today's entirely; or `mutate`/`add`: the bug
put back into today's code, where no commit without the fix exists) runs today's tests. On that code at
least one of them must fail (an assertion), or crash with the exception named in `crash` inside the code
under test; on today's code every one must run and pass. A skipped test, or one that cannot even start on
the old code, proves nothing either way.

  python agents/tests/replay.py [--write] [-v] [ID ...]    # needs the full git history (fetch-depth: 0)

Python tests run one by one under a structured unittest result; "ts:" tests run with vitest against the old
mcp-server/src. --write stores the evidence in agents/tests/replay.json; without it the results are checked."""

import json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SOURCE = ("agents", "mcp-score", "mcp-server/src", ".github/workflows")  # replaced as a whole by an old version
COPY = ("agents", "mcp-score", "mcp-server", ".github", "assets", "site")
RUNNER = r"""
import json, os, sys, traceback, unittest
sys.path[:0] = [os.getcwd()]
name, code_dirs = sys.argv[1], sys.argv[2:]
out = {"run": 0, "failures": 0, "errors": [], "skipped": 0, "expected_failures": 0, "unexpected_successes": 0, "summary": ""}
UNITTEST = os.path.dirname(os.path.realpath(unittest.__file__)) + os.sep
def method(test):
    return getattr(getattr(test, "test_case", test), "_testMethodName", None)
class R(unittest.TestResult):
    def addError(self, test, err):
        super().addError(test, err)
        tb = traceback.extract_tb(err[2])
        mine = [f for f in tb if any(os.path.realpath(f.filename).startswith(d + os.sep) for d in code_dirs)]
        tests = os.path.realpath(os.getcwd()) + os.sep  # the innermost frame of ours must be code under test, not a test
        inner = mine[-1] if mine else None
        out["errors"].append({"type": err[0].__name__, "function": inner.name if inner else None,
                              "in_code": bool(inner) and not os.path.realpath(inner.filename).startswith(tests),
                              "in_test": any(f.name == method(test) for f in tb), "test": type(test).__name__})
        out["summary"] = out["summary"] or f"{err[0].__name__}: {str(err[1])[:160]}"
    def addFailure(self, test, err):
        super().addFailure(test, err)
        tb = [f for f in traceback.extract_tb(err[2]) if not os.path.realpath(f.filename).startswith(UNITTEST)]
        own = [f for f in tb if f.name == method(test)]
        inner = tb[-1] if tb else None
        if not own or not inner or os.path.realpath(inner.filename) != os.path.realpath(own[0].filename) or \
                not (inner.name == method(test) or inner.name.startswith("assert_")):
            # counted only when the test method ran and the assertion was raised in it or in an assert_ helper
            # of the same test file; setUp, a fixture, or any assert in the code under test says nothing
            out["errors"].append({"type": "FailureOutsideTest", "function": None, "in_code": False, "in_test": False, "test": "setup"})
            return
        out["failures"] += 1
        out["summary"] = out["summary"] or f"{err[0].__name__}: {str(err[1]).splitlines()[0][:160] if str(err[1]) else ''}"
    def addSubTest(self, test, sub, err):
        if err is not None:
            (self.addFailure if issubclass(err[0], test.failureException) else self.addError)(sub, err)
r = R()
try:
    suite = unittest.defaultTestLoader.loadTestsFromName(name)
except Exception as e:
    out["errors"].append({"type": type(e).__name__, "in_code": False, "test": "load"})
    suite = unittest.TestSuite()
suite.run(r)
out.update(run=r.testsRun, skipped=len(r.skipped), expected_failures=len(r.expectedFailures), unexpected_successes=len(r.unexpectedSuccesses))
if any(type(t).__name__ == "_FailedTest" for t, _ in r.errors):
    out["errors"] = [dict(e, in_code=False, test="load") for e in out["errors"]]
print("REPLAY-RESULT " + json.dumps(out))
"""


def sh(*a, cwd=ROOT):
    r = subprocess.run(a, cwd=cwd, capture_output=True)
    if r.returncode:
        raise SystemExit(f"{' '.join(a)}: {r.stderr.decode(errors='replace')[-500:]}")
    return r.stdout


def tree(before=None, mutate=(), add=()):
    """A copy of the repository: old source code (or the bug put back) with today's tests."""
    d = tempfile.mkdtemp()
    for top in COPY:
        if os.path.exists(os.path.join(ROOT, top)):
            shutil.copytree(
                os.path.join(ROOT, top),
                os.path.join(d, top),
                symlinks=True,
                ignore=shutil.ignore_patterns("node_modules", "__pycache__", "dist", "data"),
            )
    if before:
        for top in SOURCE:
            for root, dirs, fs in os.walk(os.path.join(d, top)):
                dirs[:] = [x for x in dirs if x not in ("tests", "test", "static", "audit")]
                for f in fs:
                    if f.endswith((".py", ".ts", ".yml", ".css")):
                        os.remove(os.path.join(root, f))  # nothing of today's code is left to mix with the old
            for f in sh("git", "ls-tree", "-r", "--name-only", before, top).decode().split("\n"):
                if not f or "/tests/" in f or "/test/" in f or not f.endswith((".py", ".ts", ".yml", ".css")):
                    continue
                os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
                open(os.path.join(d, f), "wb").write(sh("git", "show", f"{before}:{f}"))
    for f, old, new in mutate:
        p = os.path.join(d, f)
        s = open(p, encoding="utf-8").read()
        if old not in s:
            raise SystemExit(f"mutation does not apply to today's {f}: {old[:60]}")
        open(p, "w", encoding="utf-8").write(s.replace(old, new))
    for f, body in add:
        open(os.path.join(d, f), "w").write(body)
    open(os.path.join(d, "agents", "tests", "_replay_runner.py"), "w").write(RUNNER)
    return d


SPAN_JS = r"""
const ts = require(process.argv[1]);
const fs = require("fs");
const src = fs.readFileSync(process.argv[2], "utf8");
const title = process.argv[3];
const sf = ts.createSourceFile("t.ts", src, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
const found = [];
(function visit(n) {
  if (ts.isCallExpression(n) && ts.isIdentifier(n.expression) && n.expression.text === "it" &&
      n.arguments.length && ts.isStringLiteralLike(n.arguments[0]) && n.arguments[0].text === title) {
    const fn = n.arguments[1];  // only the test's own callback body counts, never anything else in the call
    const body = fn && (ts.isArrowFunction(fn) || ts.isFunctionExpression(fn)) ? fn.body : null;
    found.push(body ? [body.getStart(sf), body.getEnd()].map(p => { const q = sf.getLineAndCharacterOfPosition(p); return [q.line + 1, q.character + 1]; }) : null);
  }
  ts.forEachChild(n, visit);
})(sf);
const ok = found.length === 1 && found[0] && !sf.parseDiagnostics.length;
process.stdout.write(JSON.stringify(ok ? found[0] : null));
"""


def it_span(src, title):
    """Start and end (line, column), 1-based, of the it("title", ...) call in a vitest file, from the TypeScript
    syntax tree (so strings, comments and regular expressions are read as the compiler reads them).
    None when the file does not parse, the title is not found or is found twice: never a fail then."""
    ts = os.path.join(ROOT, "mcp-server", "node_modules", "typescript")
    with tempfile.NamedTemporaryFile("w", suffix=".ts", delete=False, encoding="utf-8") as f:
        f.write(src)
    try:
        r = subprocess.run(["node", "-e", SPAN_JS, ts, f.name, title], capture_output=True, text=True, timeout=120)
        span = json.loads(r.stdout) if r.returncode == 0 and r.stdout else None
        return tuple(tuple(x) for x in span) if span else None
    finally:
        os.remove(f.name)


def vitest_result(statuses, msgs, span=None, file="agents.test.ts"):
    """A vitest failure counts only when every failure is an assertion (expect) raised inside the test's own
    it(...) block (`span`, from the first line of the stack in the test file); anything else (a timeout, a
    RangeError, an expect in a hook, a missing function) means the test did not run as written."""
    msg = " ".join(m[:160] for m in msgs)[:200]
    if statuses == {"passed"}:
        return "pass", ""

    def inside(m):  # the failing line and column lie within the test's own call
        at = re.search(re.escape(file) + r":(\d+):(\d+)", m)
        if not span or not at:
            return False
        a, b = ((x, 1) if isinstance(x, int) else x for x in span)  # a span of whole lines covers every column
        b = (b[0], 10**9) if isinstance(span[1], int) else b
        return a <= (int(at.group(1)), int(at.group(2))) <= b

    if "failed" in statuses:
        return ("fail" if msgs and all(m.startswith("AssertionError") and inside(m) for m in msgs) else "error"), msg
    return "skipped", msg


def caught(before, now):
    """The rule for one bug: every test passes today and at least one failed or crashed on the old code."""
    return bool(now) and all(v == "pass" for v in now.values()) and any(v in ("fail", "crash") for v in before.values())


def run(d, name, crash=None):
    """(result, summary): pass, fail, crash (the named exception inside the code under test), skipped or error."""
    if name.startswith("ts:"):
        modules = os.path.join(d, "mcp-server", "node_modules")
        if not os.path.isdir(modules):
            source = os.path.join(ROOT, "mcp-server", "node_modules")
            if os.name == "nt":  # standard Windows accounts cannot create symbolic links
                shutil.copytree(source, modules)
            else:
                os.symlink(source, modules)
        r = subprocess.run(
            [
                "node",
                os.path.join(modules, "vitest", "vitest.mjs"),
                "run",
                "test/agents.test.ts",
                "-t",
                name[3:],
                "--reporter=json",
            ],
            cwd=os.path.join(d, "mcp-server"),
            capture_output=True,
            text=True,
        )
        try:
            rep = json.loads(r.stdout[r.stdout.index("{") :])
        except ValueError:
            return "error", "vitest gave no report"
        res = [t for f in rep["testResults"] for t in f["assertionResults"] if t["title"] == name[3:]]
        if not res:
            return "error", "test did not run: " + " ".join(f.get("message", "")[:160] for f in rep["testResults"])
        span = it_span(open(os.path.join(d, "mcp-server", "test", "agents.test.ts"), encoding="utf-8").read(), name[3:])
        return vitest_result({t["status"] for t in res}, [m for t in res for m in t.get("failureMessages", [])], span)
    cls, meth = name.split(".")
    code = [os.path.realpath(os.path.join(d, x)) for x in ("agents", "mcp-score")]
    for mod in ("test_agents", "test_invariants", "test_gates"):
        r = subprocess.run(
            [sys.executable, "_replay_runner.py", f"{mod}.{cls}.{meth}", *code],
            cwd=os.path.join(d, "agents", "tests"),
            capture_output=True,
            text=True,
            timeout=900,
        )
        line = [l for l in r.stdout.splitlines() if l.startswith("REPLAY-RESULT ")]
        if not line:
            return "error", r.stderr[-200:]
        o = json.loads(line[-1][14:])
        if any(e["test"] == "load" for e in o["errors"]):
            continue  # not in this module (or it cannot be imported): try the next one
        break
    else:
        return "error", "test not found or cannot be imported"
    pairs = [tuple(c) for c in (crash if crash and isinstance(crash[0], list) else [crash] if crash else [])]
    declared = lambda e: (e["type"], e["function"]) in pairs and e["in_code"] and e["in_test"]  # noqa: E731  the named crash, in the named function
    other = [e for e in o["errors"] if not declared(e)]
    if other:
        return "error", o["summary"]  # anything that kept a test from running as written: no evidence either way
    if o["failures"]:
        return "fail", o["summary"]
    if o["errors"]:
        return "crash", o["summary"]
    if o["run"] == 0 or o["skipped"] or o["expected_failures"] or o["unexpected_successes"]:
        return "skipped", ""
    return "pass", ""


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
            before = {t: run(trees[key], t, rp.get("crash")) for t in b["tests"]}
            today = {t: run(now, t) for t in b["tests"]}
            res = {
                "replay": {k: v for k, v in rp.items() if k == "before"} or {"bug put back": True},
                "before": {t: r for t, (r, _) in before.items()},
                "why": {t: m for t, (r, m) in before.items() if r in ("fail", "crash")},
                "now": {t: r for t, (r, _) in today.items()},
            }
            res["caught"] = caught(res["before"], res["now"])
            out[b["id"]] = res
            print(
                b["id"],
                "caught" if res["caught"] else "NOT CAUGHT",
                res["before"],
                "" if res["caught"] else res["now"],
                flush=True,
            )
            if VERBOSE:
                for t, (r, m) in before.items():
                    print("   ", t, r, m[:200])
    finally:
        for d in list(trees.values()) + [now]:
            shutil.rmtree(d, ignore_errors=True)
    path = os.path.join(HERE, "replay.json")
    if write:
        if ONLY:
            out = dict(json.load(open(path, encoding="utf-8")), **out)
        json.dump(out, open(path, "w"), indent=1, sort_keys=True, ensure_ascii=False)
    missed = [k for k, v in out.items() if not v["caught"]]
    print(f"{len(out) - len(missed)} of {len(out)} bugs caught by their tests on the code before the fix")
    return 1 if missed else 0


VERBOSE = "-v" in sys.argv
ONLY = [a for a in sys.argv[1:] if not a.startswith("-")]

if __name__ == "__main__":
    sys.exit(main("--write" in sys.argv))
