"""Independent audit of the MCP Transparency Score.

  python audit.py REGISTRY.json SIGNALS.json OUT_DIR [--sample N] [--seed S]

1. Invariants over every evaluated server (score range, coverage rule, ownership cap).
2. Neutral wording over every label, tip and status text the site generates.
3. A stratified random sample (high, middle, low, hosted, capped, deprecated) re-checked with a
   second, independent method:
   - repository files: full file list from `git clone --filter=blob:none --no-checkout` + `git ls-tree`
     (the scanner itself uses raw.githubusercontent.com lookups of known file names)
   - npm: `npm view <pkg>@<version> version`; PyPI: the Simple API (PEP 691 JSON)
   - hosted servers: curl the documentation page and /.well-known/security.txt
Writes OUT_DIR/report.md and OUT_DIR/sample.json. Exits 1 on invariant or wording failures,
or when more than 5% of re-checked results disagree.
"""
import json, os, random, re, subprocess, sys, tempfile, urllib.request
from collections import Counter
import score as S
from scan import MCP_WORDS, security_txt_ok

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
from test_score import BANNED  # noqa: E402

U = "unknown"


def run(cmd, timeout=180):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout
    except Exception:
        return 1, ""


def tree(owner, repo):
    with tempfile.TemporaryDirectory() as d:
        rc, _ = run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout",
                     f"https://github.com/{owner}/{repo}.git", d], timeout=240)
        if rc:
            return None
        rc, out = run(["git", "-C", d, "ls-tree", "-r", "--name-only", "HEAD"])
        return out.splitlines() if rc == 0 else None


def has(files, sub, patterns, dirs=("",)):
    pre = [sub + "/" if sub else ""] + ([""] if sub else [])
    rx = re.compile(r"^(" + "|".join(patterns) + r")", re.I)
    for f in files:
        for p in pre:
            for d in dirs:
                base = p + d
                if f.lower().startswith(base.lower()) and "/" not in f[len(base):] and rx.match(f[len(base):]):
                    return f
    return None


def http_ok(url, want=None):
    """True/False/U. `want` is a substring or a callable on the body bytes."""
    rc, out = run(["curl", "-sL", "--max-time", "20", "-A", "synthfide-mcp-score-audit/1", "-o", "-", "-w", "\n%{http_code}", url])
    if rc:
        return U
    body, _, code = out.rpartition("\n")
    if code == "200":
        if callable(want):
            return bool(want(body.encode("utf-8", "replace")))
        return (want.lower() in body.lower()) if want else True
    return False if code in ("404", "410") else U


def recheck(entry, sig, r):
    """Return a list of (check, scanner_value, independent_value, agree)."""
    s = entry["server"]
    rows = []
    g = (sig or {}).get("github")
    if g:
        files = tree(g["owner"], g["repo"])
        if files is None:
            if g.get("public") != U:
                rows.append(("repo_public", g.get("public", True), False, g.get("public", True) is False))
        else:
            if g.get("public") != U:
                rows.append(("repo_public", g.get("public", True), True, g.get("public", True) is True))
            sub = (g.get("subfolder") or "").strip("/")
            ind = {
                "readme": has(files, sub, [r"readme(\.|$)"]),
                "license_file": has(files, sub, [r"licen[cs]e", r"copying"]),
                "security_file": has(files, sub, [r"security\.(md|txt|rst)"], dirs=("", ".github/", "docs/")),
                "changelog_file": has(files, sub, [r"changelog", r"changes\.", r"history\.", r"releases\.", r"news\."]),
            }
            for k, v in ind.items():
                mine = g.get(k)
                if mine == U:
                    continue
                rows.append((k, mine, v, bool(mine) == bool(v)))
    for p in (sig or {}).get("packages", []):
        if p.get("exists") == U:
            continue
        if p["type"] == "npm":
            rc, out = run(["npm", "view", f"{p['identifier']}@{p['version']}", "version", "--json"], timeout=60)
            ind = rc == 0 and bool(out.strip())
            rows.append((f"npm:{p['identifier']}@{p['version']}", bool(p.get("version_found")), ind, bool(p.get("version_found")) == ind))
        elif p["type"] == "pypi":
            try:
                req = urllib.request.Request(f"https://pypi.org/simple/{p['identifier']}/", headers={"Accept": "application/vnd.pypi.simple.v1+json"})
                vers = json.load(urllib.request.urlopen(req, timeout=30)).get("versions", [])
                ind = p["version"] in vers
            except urllib.error.HTTPError as e:
                ind = False if e.code == 404 else U
            except Exception:
                ind = U
            if ind != U:
                rows.append((f"pypi:{p['identifier']}=={p['version']}", bool(p.get("version_found")), ind, bool(p.get("version_found")) == ind))
    site = (sig or {}).get("site")
    if site:
        if s.get("websiteUrl") and site.get("docs_ok") != U:
            ind = http_ok(s["websiteUrl"], lambda b: MCP_WORDS.search(b))
            if ind != U:
                rows.append(("docs_page", site.get("docs_ok"), ind, bool(site.get("docs_ok")) == ind))
        if site.get("security_txt") not in (U,):
            hosts = {re.sub(r"^https?://([^/]+).*", r"\1", u) for u in [s.get("websiteUrl")] + [x.get("url") for x in s.get("remotes", [])] if u}
            found = any(http_ok(f"https://{h}/.well-known/security.txt", security_txt_ok) is True for h in hosts)
            rows.append(("security_txt", bool(site.get("security_txt")), found, bool(site.get("security_txt")) == found))
    return rows


def invariants(results):
    bad = []
    for r in results:
        sc = r["score"]
        if sc is not None and not (0 <= sc <= 100):
            bad.append((r["name"], "score out of range"))
        if (sc is None) != (r["coverage"] < 0.8) and r["raw_score"] is not None:
            bad.append((r["name"], "coverage rule"))
        if r["raw_score"] is not None and r["raw_score"] > 80 and r["status"]["ownership"] == "miss":
            bad.append((r["name"], "ownership cap"))
        if r["passed"] > r["total"]:
            bad.append((r["name"], "passed > total"))
        for t in r["tips"]:
            if BANNED.search(t["en"]) or BANNED.search(t["zh"]):
                bad.append((r["name"], "tip wording"))
        for v in r["evidence"].values():
            if isinstance(v, dict) and (BANNED.search(v["en"]) or BANNED.search(v["zh"])):
                bad.append((r["name"], "evidence wording"))
    return bad


def pool(reg_path, n, seed, out):
    """Random pool of Registry names for a fresh scan before the audit."""
    names = [e["server"]["name"] for e in json.load(open(reg_path))]
    open(out, "w").write("\n".join(random.Random(seed).sample(names, min(n, len(names)))))


def pick(results, n, seed):
    rnd = random.Random(seed)
    strata = {
        "score >= 90": [r for r in results if r["score"] is not None and r["score"] >= 90],
        "score 60-89": [r for r in results if r["score"] is not None and 60 <= r["score"] < 90],
        "score < 60": [r for r in results if r["score"] is not None and r["score"] < 60],
        "hosted (remote only)": [r for r in results if r["kind"] == "remote"],
        "capped at 80": [r for r in results if r["capped"]],
        "deprecated": [r for r in results if r["registry_status"] != "active"],
        "pending (no score)": [r for r in results if r["score"] is None],
    }
    per = max(1, n // len(strata))
    out, seen = [], set()
    for k, rs in strata.items():
        rs = [r for r in rs if r["name"] not in seen]
        for r in rnd.sample(rs, min(per, len(rs))):
            out.append((k, r))
            seen.add(r["name"])
    return out


def main(reg_path, sig_path, out_dir, n, seed):
    reg = {e["server"]["name"]: e for e in json.load(open(reg_path))}
    sig = json.load(open(sig_path))
    results = [S.evaluate(reg[k], v) for k, v in sig.items() if k in reg]
    bad = invariants(results)
    sample = pick(results, n, seed)
    audit, agree, disagree = [], 0, 0
    for stratum, r in sample:
        rows = recheck(reg[r["name"]], sig[r["name"]], r)
        for row in rows:
            if row[3] is True:
                agree += 1
            elif row[3] is False:
                disagree += 1
        audit.append({"stratum": stratum, "name": r["name"], "score": r["score"], "coverage": r["coverage"],
                      "status": r["status"], "evidence": r["evidence"], "recheck": rows,
                      "page": f"https://synthfide.com/mcp/s/{r['name']}/"})
    os.makedirs(out_dir, exist_ok=True)
    json.dump(audit, open(os.path.join(out_dir, "sample.json"), "w"), ensure_ascii=False, indent=1)
    sc = [r["score"] for r in results if r["score"] is not None]
    dist = Counter(min(x // 10 * 10, 90) for x in sc)
    lines = ["# MCP Transparency Score audit", "",
             f"- Servers evaluated: {len(results)}; scored: {len(sc)}; pending: {len(results) - len(sc)}",
             f"- Score distribution (bucket: count): " + ", ".join(f"{k}: {dist[k]}" for k in sorted(dist)),
             f"- Status counts per check:"]
    for c in S.CHECKS:
        cnt = Counter(r["status"][c[0]].split(":")[0] for r in results)
        lines.append(f"  - {c[0]}: " + ", ".join(f"{k} {v}" for k, v in cnt.most_common()))
    lines += ["", f"## Invariants: {'all hold' if not bad else str(len(bad)) + ' violations'}"]
    lines += [f"- {n}: {why}" for n, why in bad[:50]]
    total = agree + disagree
    rate = disagree / total if total else 0
    lines += ["", f"## Independent re-check of {len(audit)} sampled servers",
              f"- Results compared: {total}; agree: {agree}; disagree: {disagree} ({rate:.1%})", ""]
    for a in audit:
        dis = [x for x in a["recheck"] if x[3] is False]
        lines.append(f"### [{a['stratum']}] {a['name']}: score {a['score']} (coverage {a['coverage']:.0%})")
        lines.append("- " + ", ".join(f"{k}={v}" for k, v in a["status"].items()))
        for x in a["recheck"]:
            mark = "OK" if x[3] else ("DIFF" if x[3] is False else "n/a")
            lines.append(f"  - {mark} {x[0]}: scanner={x[1]!r} independent={x[2]!r}")
        if dis:
            lines.append(f"  - **{len(dis)} disagreement(s)**")
        lines.append("")
    open(os.path.join(out_dir, "report.md"), "w").write("\n".join(lines))
    print("\n".join(lines[:12 + len(S.CHECKS)]))
    print(f"re-check: {agree} agree, {disagree} disagree ({rate:.1%}); invariant violations: {len(bad)}")
    if bad or rate > 0.05:
        sys.exit(1)


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "pool":
        pool(a[2], int(a[3]), int(a[4]), a[5])
        sys.exit(0)
    n = int(a[a.index("--sample") + 1]) if "--sample" in a else 140
    seed = int(a[a.index("--seed") + 1]) if "--seed" in a else 20261216
    main(a[1], a[2], a[3], n, seed)
