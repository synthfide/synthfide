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
or when more than 5% of re-checked results disagree, or when any source-ownership result disagrees
(zero tolerance: a wrong ownership result would wrongly link a project to someone).
"""

import json, os, random, re, subprocess, sys, tempfile, urllib.request
from collections import Counter
import score as S
from scan import MCP_WORDS, security_txt_ok

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
BANNED = S.BANNED


def _ours(text):
    """Text without quoted names, domains and paths (any word that holds a dot or a slash)."""
    return re.sub(r"\S*[./]\S*", " ", text)


U = "unknown"


def run(cmd, timeout=180):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout
    except Exception:
        return None, ""  # could not run (timeout): no result, not a "no"


def tree(owner, repo, read=()):
    """File list of the default branch, plus the text of the files in `read` that exist."""
    with tempfile.TemporaryDirectory() as d:
        rc, _ = run(
            [
                "git",
                "clone",
                "-q",
                "--depth",
                "1",
                "--filter=blob:none",
                "--no-checkout",
                f"https://github.com/{owner}/{repo}.git",
                d,
            ],
            timeout=240,
        )
        if rc:
            return None
        rc, out = run(["git", "-C", d, "ls-tree", "-r", "--name-only", "HEAD"])
        if rc:
            return None
        files = out.splitlines()
        texts = {}
        for p in read:
            if p in files:
                rc, body = run(["git", "-C", d, "show", f"HEAD:{p}"], timeout=120)
                if rc == 0:
                    texts[p] = body
        tree.texts = texts
        return files


def owns(entry, g, texts):
    """Independent re-derivation of the ownership rule from a fresh clone."""
    name = entry["server"]["name"]
    ns = name.split("/")[0]
    if ns.lower().startswith("io.github.") and ns[10:].lower() == g["owner"].lower():
        return True
    for p, body in texts.items():
        if p.endswith(".json"):
            try:
                d = json.loads(body)
            except Exception:
                continue  # ignore: a file that is not JSON cannot name the server
            if isinstance(d, dict) and d.get("server.json" in p and "name" or "mcpName") == name:
                return True
        elif re.search(r"mcp-name:\s*" + re.escape(name) + r"(?![\w./-])", body):
            return True
    return False


def has(files, sub, patterns, dirs=("",)):
    pre = [sub + "/" if sub else ""] + ([""] if sub else [])
    rx = re.compile(r"^(" + "|".join(patterns) + r")", re.I)
    for f in files:
        for p in pre:
            for d in dirs:
                base = p + d
                if f.lower().startswith(base.lower()) and "/" not in f[len(base) :] and rx.match(f[len(base) :]):
                    return f
    return None


def http_ok(url, want=None):
    """True/False/U. `want` is a substring or a callable on the body bytes."""
    rc, out = run(
        ["curl", "-sL", "--max-time", "20", "-A", "synthfide-mcp-score-audit/1", "-o", "-", "-w", "\n%{http_code}", url]
    )
    if rc:
        return U
    body, _, code = out.rpartition("\n")
    if code == "200":
        if callable(want):
            return bool(want(body.encode("utf-8", "replace")))
        return (want.lower() in body.lower()) if want else True
    return False if code in ("404", "410") else U


def _under(url, name):
    ns = name.split("/")[0]
    if ns.startswith("io.github.") or not url:
        return False
    dom = ".".join(reversed(ns.split(".")))
    host = re.sub(r"^https?://([^/:]+).*", r"\1", url).lower()
    return host == dom or host.endswith("." + dom)


def recheck(entry, sig, r):
    """Return a list of (check, scanner_value, independent_value, agree)."""
    s = entry["server"]
    rows = []
    g = (sig or {}).get("github")
    if g:
        sub0 = (g.get("subfolder") or "").strip("/")
        pre = sub0 + "/" if sub0 else ""
        cand = {pre + "server.json", "server.json", pre + "package.json", "package.json"}
        cand |= {pre + n for n in ("README.md", "readme.md", "Readme.md", "README.rst", "README")}
        tree.texts = {}
        files = tree(g["owner"], g["repo"], sorted(cand))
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
            mine_sec = g.get("security_file")
            if isinstance(mine_sec, str) and mine_sec.startswith(f"{g['owner']}/.github/"):
                # Organisation-wide policy from the owner's .github repository (GitHub's default for all repos).
                keep = tree.texts
                org = tree(g["owner"], ".github", [])
                tree.texts = keep
                ind["security_file"] = bool(org) and has(
                    org, "", [r"security\.(md|txt|rst)"], dirs=("", ".github/", "docs/")
                )
            for k, v in ind.items():
                mine = g.get(k)
                if mine == U:
                    continue
                rows.append((k, mine, v, bool(mine) == bool(v)))
            own = r["status"].get("ownership")
            remote_ok = any(_under(x.get("url"), s["name"]) for x in s.get("remotes", []))
            if own in ("pass", "miss") and not remote_ok:
                ind_own = owns(entry, g, tree.texts)
                rows.append(("ownership", own == "pass", ind_own, (own == "pass") == ind_own))
    for p in (sig or {}).get("packages", []):
        if (
            p.get("exists") == U or p.get("version") is None
        ):  # a package found through the repository declares no version
            continue
        if p["type"] == "npm":
            rc, out = run(["npm", "view", f"{p['identifier']}@{p['version']}", "version", "--json"], timeout=60)
            if rc is None:
                continue
            ind = rc == 0 and bool(out.strip())
            rows.append(
                (
                    f"npm:{p['identifier']}@{p['version']}",
                    bool(p.get("version_found")),
                    ind,
                    bool(p.get("version_found")) == ind,
                )
            )
        elif p["type"] == "pypi":
            try:
                req = urllib.request.Request(
                    f"https://pypi.org/simple/{p['identifier']}/",
                    headers={"Accept": "application/vnd.pypi.simple.v1+json"},
                )
                vers = json.load(urllib.request.urlopen(req, timeout=30)).get("versions", [])
                ind = p["version"] in vers
            except urllib.error.HTTPError as e:
                ind = False if e.code == 404 else U
            except Exception:
                ind = U
            if ind != U:
                rows.append(
                    (
                        f"pypi:{p['identifier']}=={p['version']}",
                        bool(p.get("version_found")),
                        ind,
                        bool(p.get("version_found")) == ind,
                    )
                )
    site = (sig or {}).get("site")
    if site:
        if s.get("websiteUrl") and site.get("docs_ok") != U:
            ind = http_ok(s["websiteUrl"], lambda b: MCP_WORDS.search(b))
            if ind != U:
                rows.append(("docs_page", site.get("docs_ok"), ind, bool(site.get("docs_ok")) == ind))
        if site.get("security_txt") not in (U,):
            hosts = {
                re.sub(r"^https?://([^/]+).*", r"\1", u)
                for u in [s.get("websiteUrl")] + [x.get("url") for x in s.get("remotes", [])]
                if u
            }
            found = any(http_ok(f"https://{h}/.well-known/security.txt", security_txt_ok) is True for h in hosts)
            rows.append(
                ("security_txt", bool(site.get("security_txt")), found, bool(site.get("security_txt")) == found)
            )
    return rows


def invariants(results):
    bad = []
    for r in results:
        sc = r["score"]
        if sc is not None and not (0 <= sc <= 100):
            bad.append((r["name"], "score out of range"))
        if (sc is None) != (r["coverage"] < 0.8) and r["raw_score"] is not None:
            bad.append((r["name"], "coverage rule"))
        if sc == 100 and r.get("pending"):
            bad.append((r["name"], "100 with checks pending"))
        if r["passed"] > r["total"]:
            bad.append((r["name"], "passed > total"))
        for t in r["tips"]:
            if BANNED.search(t["en"]) or BANNED.search(t["zh"]):
                bad.append((r["name"], "tip wording"))
        for v in r["evidence"].values():
            # our wording only: names, domains and file paths quoted from the project are left out
            if isinstance(v, dict) and (BANNED.search(_ours(v["en"])) or BANNED.search(_ours(v["zh"]))):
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


MIN_COMPARED = 100  # an audit that compared almost nothing must not pass


def main(reg_path, sig_path, out_dir, n, seed):
    reg = {e["server"]["name"]: e for e in json.load(open(reg_path))}
    sig = json.load(open(sig_path))
    results = [S.evaluate(reg[k], v) for k, v in sig.items() if k in reg]
    bad = invariants(results)
    sample = pick(results, n, seed)
    audit, agree, disagree, critical = [], 0, 0, []
    for stratum, r in sample:
        rows = recheck(reg[r["name"]], sig[r["name"]], r)
        for row in rows:
            if row[3] is True:
                agree += 1
            elif row[3] is False:
                disagree += 1
                if row[0] == "ownership":
                    critical.append(r["name"])
        audit.append(
            {
                "stratum": stratum,
                "name": r["name"],
                "score": r["score"],
                "coverage": r["coverage"],
                "status": r["status"],
                "evidence": r["evidence"],
                "recheck": rows,
                "page": f"https://synthfide.com/mcp/s/{r['name']}/",
            }
        )
    os.makedirs(out_dir, exist_ok=True)
    json.dump(audit, open(os.path.join(out_dir, "sample.json"), "w"), ensure_ascii=False, indent=1)
    sc = [r["score"] for r in results if r["score"] is not None]
    dist = Counter(min(x // 10 * 10, 90) for x in sc)
    lines = [
        "# MCP Transparency Score audit",
        "",
        f"- Servers evaluated: {len(results)}; scored: {len(sc)}; pending: {len(results) - len(sc)}",
        f"- Score distribution (bucket: count): " + ", ".join(f"{k}: {dist[k]}" for k in sorted(dist)),
        f"- Status counts per check:",
    ]
    for c in S.CHECKS:
        cnt = Counter(r["status"][c[0]].split(":")[0] for r in results)
        lines.append(f"  - {c[0]}: " + ", ".join(f"{k} {v}" for k, v in cnt.most_common()))
    lines += ["", f"## Invariants: {'all hold' if not bad else str(len(bad)) + ' violations'}"]
    lines += [f"- {n}: {why}" for n, why in bad[:50]]
    total = agree + disagree
    rate = disagree / total if total else 0
    lines += [
        "",
        f"## Independent re-check of {len(audit)} sampled servers",
        f"- Results compared: {total}; agree: {agree}; disagree: {disagree} ({rate:.1%})",
        f"- Source-ownership disagreements (zero tolerance): {len(critical)}"
        + (": " + ", ".join(critical) if critical else ""),
        "",
    ]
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
    print("\n".join(lines[: 12 + len(S.CHECKS)]))
    print(f"re-check: {agree} agree, {disagree} disagree ({rate:.1%}); invariant violations: {len(bad)}")
    print(f"ownership disagreements (zero tolerance): {len(critical)}")
    if total < MIN_COMPARED:
        print(f"too few results compared ({total} < {MIN_COMPARED}): the audit proves nothing", flush=True)
    if bad or rate > 0.05 or critical or total < MIN_COMPARED:
        sys.exit(1)


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "pool":
        pool(a[2], int(a[3]), int(a[4]), a[5])
        sys.exit(0)
    n = int(a[a.index("--sample") + 1]) if "--sample" in a else 140
    seed = int(a[a.index("--seed") + 1]) if "--seed" in a else 20261216
    main(a[1], a[2], a[3], n, seed)
