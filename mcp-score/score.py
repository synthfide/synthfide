"""Deterministic scoring rules for the Synthfide MCP Transparency Score (rules v1).

Each check returns one status:
  pass     verified, points earned
  miss     checked within the stated scope and not detected, no points
  na       not applicable to this kind of server, removed from the total
  unknown  could not be completed (timeout, rate limit, not checked yet), removed from
           the total and lowers evidence coverage

score    = earned / points of completed, applicable checks * 100. A check we could not complete
           is never counted against the project; it is shown as "pending". While anything is
           pending the score is at most 99, so 100 always means every applicable check verified.
coverage = points of completed, applicable checks / points of applicable checks
A number is published only when coverage >= 80%.
"""

import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
import os as _os, sys as _sys

_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "agents"))
import reach as R  # noqa: E402  an address that could carry a secret is never published

RULES_VERSION = "1.1"
# Words that never appear in anything we publish (pages, cards, badges, tips); tests and the audit check it.
BANNED = re.compile(
    r"\b(unsafe|insecure|untrusted|untrustworthy|abandoned|dead|scam|malicious|dangerous|risky|"
    r"bad|poor|failed|fails|failure|warning|suspicious|fake|broken)\b|不安全|不可信|已废弃|废弃|失败|危险|风险高|"
    r"可疑|虚假|骗|差劲|劣质",
    re.I,
)
U = "unknown"
LISTING = "com.synthfide/listing"  # _meta key of a server listed in another directory (sources.py)

# id, group, points, English label, Chinese label, English tip, Chinese tip
CHECKS = [
    (
        "namespace",
        "identity",
        10,
        "Publisher namespace verified by the MCP Registry",
        "发布命名空间已由 MCP Registry 验证",
        "Publish this server to the official MCP Registry",
        "把这个服务器发布到官方 MCP Registry",
    ),
    (
        "source_link",
        "identity",
        5,
        "Source or homepage link listed",
        "已提供源码或主页链接",
        "Add repository.url (or websiteUrl for hosted servers) to server.json",
        "在 server.json 中填写 repository.url（远程服务可填 websiteUrl）",
    ),
    (
        "ownership",
        "identity",
        15,
        "Source ownership cross-checked",
        "源码归属已交叉核对",
        "Keep the server.json you publish with (or package.json mcpName) in the repository, or publish under the namespace that owns the repository or domain",
        "把发布用的 server.json（或 package.json 的 mcpName）放在仓库里，或用拥有该仓库或域名的命名空间发布",
    ),
    (
        "docs",
        "transparency",
        10,
        "Usage documentation found",
        "找到使用文档",
        "Add a README (or, for hosted servers, a websiteUrl page about the MCP server) that explains how to use it",
        "补充 README（远程服务可在 websiteUrl 页面介绍这个 MCP 服务器），说明怎么使用",
    ),
    (
        "license",
        "transparency",
        5,
        "License declared",
        "已声明许可证",
        "Add a LICENSE file or a license field to the package",
        "添加 LICENSE 文件，或在包元数据中填写 license",
    ),
    (
        "versions",
        "transparency",
        5,
        "Version history published",
        "已公开版本记录",
        "Publish more than one release or add a CHANGELOG.md",
        "发布多个版本，或添加 CHANGELOG.md",
    ),
    (
        "security",
        "transparency",
        5,
        "Security reporting channel found",
        "找到安全问题报告渠道",
        "Add a SECURITY.md that says how to report a vulnerability",
        "添加 SECURITY.md，写明如何报告安全问题",
    ),
    (
        "distribution",
        "release",
        10,
        "Package found, or HTTPS endpoint declared",
        "包已找到，或已声明 HTTPS 地址",
        "Make sure the package or endpoint listed in server.json is published",
        "确认 server.json 中列出的包或端点已发布",
    ),
    (
        "version_match",
        "release",
        10,
        "Declared package version is published",
        "声明的包版本已发布",
        "List a package version in server.json that exists in the package registry",
        "在 server.json 中填写包仓库里确实存在的版本号",
    ),
    (
        "setup",
        "release",
        10,
        "Install or connection steps documented",
        "安装或连接步骤完整",
        "Show an install command or an mcpServers config example in the README",
        "在 README 中给出安装命令或 mcpServers 配置示例",
    ),
    (
        "active",
        "maintenance",
        5,
        "Listed as active, not archived",
        "状态为活跃、未归档",
        "Keep the Registry entry active and the repository unarchived",
        "保持 Registry 条目为 active、仓库未归档",
    ),
    (
        "recent",
        "maintenance",
        10,
        "Recent maintenance evidence",
        "近期有维护记录",
        "Publish an update to the Registry or the package",
        "在 Registry 或包仓库发布一次更新",
    ),
]
GROUPS = [
    ("identity", "Identity & source", "身份与来源"),
    ("transparency", "Transparency", "透明度"),
    ("release", "Release & availability", "发布与可用性"),
    ("maintenance", "Maintenance", "维护状态"),
]


def _norm_repo(u):
    m = re.search(r"github\.com[/:]([^/\s]+)/([^/\s#?]+)", u or "", re.I)
    return (m.group(1).lower(), re.sub(r"\.git$", "", m.group(2)).lower()) if m else None


def scoring_time(value):
    """UTC instant shared by the daily history and the site built from the same scan."""
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _date(s):
    """Timezone-aware datetime (naive values are taken as UTC), or None."""
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _host(u):
    try:
        return (urlparse(u).hostname or "").lower()
    except Exception:
        return ""


def entry_fingerprint(entry):
    """The parts of a Registry entry the evidence was collected for (version, repository, packages,
    endpoints, website). Evidence collected for an older fingerprint is not used for a newer entry."""
    import hashlib
    import json

    s = entry["server"]
    key = [
        s.get("version"),
        (s.get("repository") or {}).get("url"),
        (s.get("repository") or {}).get("subfolder"),
        sorted([p.get("registryType"), p.get("identifier"), p.get("version")] for p in s.get("packages") or []),
        sorted(r.get("url") or "" for r in s.get("remotes") or []),
        s.get("websiteUrl"),
    ]
    return hashlib.sha256(json.dumps(key, default=str).encode()).hexdigest()[:16]


def score_of(st, override=None):
    """The score formula below for a set of check statuses, with some replaced (override): earned / points of
    completed, applicable checks, at most 99 while anything is pending. None when nothing is complete."""
    earned = done = applicable = 0
    for cid, _, pts, *_ in CHECKS:
        v = (override or {}).get(cid, st.get(cid, U))
        if v == "na":
            continue
        applicable += pts
        if v == U:
            continue
        done += pts
        earned += pts if v == "pass" else (int(v.split(":")[1]) if v.startswith("partial:") else 0)
    if not done:
        return None
    s = round(100 * earned / done)
    return min(s, 99) if done < applicable else s


def evaluate(entry, sig, now=None):
    now = now or datetime.now(timezone.utc)
    if sig and sig.get("entry_fp") and sig["entry_fp"] != entry_fingerprint(entry):
        sig = None  # the entry changed since the last scan: every check is pending until it is re-checked
    s, meta = entry["server"], (entry.get("_meta") or {}).get("io.modelcontextprotocol.registry/official", {})
    listed = (entry.get("_meta") or {}).get(LISTING)  # listed in another directory, not in the Registry
    name = s["name"]
    ns = name.split("/")[0]
    gh = (sig or {}).get("github")
    pkgs = (sig or {}).get("packages", [])
    checked_pkgs = [p for p in pkgs if p.get("exists") not in (U, None)]
    remotes = s.get("remotes") or []
    remote_urls = {r.get("url") for r in remotes}
    link = lambda u: R.hide(u) if u in remote_urls else R.hide_link(u)  # noqa: E731  a server's own endpoint: the endpoint rule
    remote_only = not s.get("packages") and bool(remotes)
    repo_url = (s.get("repository") or {}).get("url")
    cand = (sig or {}).get("github_candidate")
    via = gh.get("via") if gh else None
    if via and not repo_url:
        repo_url = f"https://github.com/{gh['owner']}/{gh['repo']}"
    st, ev = {}, {}

    if listed:
        st["namespace"] = "miss"  # no Registry entry: the namespace has not been verified by anyone
        ev["namespace"] = {"en": "Not yet published to the official MCP Registry", "zh": "尚未发布到官方 MCP Registry"}
    else:
        st["namespace"] = "pass"
        ev["namespace"] = ns

    public = gh.get("public", True) if gh else None
    if repo_url and gh and public is False:
        if s.get("websiteUrl"):
            st["source_link"], ev["source_link"] = "pass", s.get("websiteUrl")
        else:
            st["source_link"] = "miss"
            ev["source_link"] = {
                "en": f"The listed repository {link(repo_url)} is not publicly readable",
                "zh": f"所列仓库 {link(repo_url)} 目前无法公开访问",
            }
    elif repo_url and gh and public == U:
        st["source_link"] = U
    else:
        st["source_link"] = "pass" if (repo_url or s.get("websiteUrl")) else "miss"
        ev["source_link"] = repo_url or s.get("websiteUrl")
        if st["source_link"] == "miss" and cand:
            cu = f"https://github.com/{cand['owner']}/{cand['repo']}"
            ev["source_link"] = {
                "en": f"The {cand['via']} package lists {link(cu)}, which does not yet declare this Registry name",
                "zh": f"{cand['via']} 包信息里写了 {link(cu)} ，但该仓库尚未声明这个 Registry 名称",
            }
        if via and st["source_link"] == "pass" and ev["source_link"] == repo_url:
            ev["source_link"] = {
                "en": f"{link(repo_url)} (from the {via} package metadata)",
                "zh": f"{link(repo_url)} （来自 {via} 包元数据）",
            }

    # ownership cross-check (v1.1: only evidence that ties this exact Registry entry to the source)
    own = None
    repo = _norm_repo(repo_url)
    readable = gh is not None and public is True  # only a repository confirmed public and readable is evidence
    if ns.startswith("io.github.") and repo and readable and ns[len("io.github.") :].lower() == repo[0]:
        own = {"en": "GitHub namespace owner matches repository owner", "zh": "GitHub 命名空间与仓库所有者一致"}
    if not own and readable and gh.get("declares") not in (None, U):
        d = gh["declares"]
        own = {
            "en": f"The repository declares this Registry name ({d})",
            "zh": f"仓库中声明了这个 Registry 名称（{d}）",
        }
    if not own and not ns.startswith("io.github."):
        domain = ".".join(reversed(ns.split(".")))
        hosts = [
            _host(r.get("url")) for r in remotes
        ]  # the endpoint itself, as the published rule says; a website is not the endpoint
        if any(h == domain or h.endswith("." + domain) for h in hosts if h):
            own = {
                "en": f"The endpoint is served from the namespace domain {domain}",
                "zh": f"服务地址位于命名空间域名 {domain} 下",
            }
    pending_own = readable and gh.get("declares") == U
    if listed:
        # the name was made from the repository itself, so there is no second identity to cross-check
        own = None
        st["ownership"] = "na"
    elif own:
        st["ownership"] = "pass"
    elif not repo and not remotes and not s.get("websiteUrl"):
        st["ownership"] = "miss"
    elif sig is None or pending_own or (gh is not None and public == U):
        st["ownership"] = U
    else:
        st["ownership"] = "miss"
    ev["ownership"] = own

    # docs / setup
    if gh:
        r = gh.get("readme")
        size = gh.get("readme_bytes") or 0
        if r not in (None, U) and gh.get("readme_has_setup") == U and not gh.get("readme_bytes"):
            r = U  # the README exists but its text could not be downloaded: pending, not "too short"
        st["docs"] = (
            U
            if r == U
            else ("pass" if r and (size >= 300 or (size >= 120 and gh.get("readme_has_setup") is True)) else "miss")
        )
        ev["docs"] = r if st["docs"] == "pass" else None
        if r not in (None, U) and st["docs"] == "miss":
            ev["docs"] = {"en": f"{r} is shorter than 300 bytes", "zh": f"{r} 少于 300 字节"}
        hs = gh.get("readme_has_setup")
        st["setup"] = U if (r == U or hs == U) else ("pass" if hs else "miss")
    elif remote_only:
        site = (sig or {}).get("site") or {}
        d = site.get("docs_ok")
        if not s.get("websiteUrl"):
            st["docs"] = "miss"
        else:
            st["docs"] = "pass" if d is True else ("miss" if d is False else U)
        ev["docs"] = s.get("websiteUrl")
        ok = all(r.get("url", "").startswith("https://") and r.get("type") for r in remotes)
        hdr = [h for r in remotes for h in (r.get("headers") or [])]
        ok = ok and all(h.get("description") for h in hdr)
        st["setup"] = "pass" if ok else "miss"
        ev["setup"] = (
            {
                "en": "Transport, URL and required headers declared in the Registry entry",
                "zh": "Registry 条目已声明传输方式、地址和所需请求头",
            }
            if ok
            else None
        )
    else:  # packages without a source repository: the website must be a page that documents MCP use
        d = ((sig or {}).get("site") or {}).get("docs_ok")
        st["docs"] = "pass" if d is True else (U if sig is None or (s.get("websiteUrl") and d in (None, U)) else "miss")
        ev["docs"] = s.get("websiteUrl") if d is True else None
        st["setup"] = U if sig is None else "miss"

    # license
    lic_pkg = next((p.get("license") for p in checked_pkgs if p.get("license")), None)
    lf = gh.get("license_file") if gh else None
    if lf not in (None, U) or lic_pkg:
        st["license"] = "pass"
        ev["license"] = lic_pkg or lf
    elif remote_only and not gh:
        st["license"] = "na"
    elif sig is None or lf == U or any(p.get("exists") == U for p in pkgs):
        st["license"] = U  # a package not read yet may still declare it
    else:
        st["license"] = "miss"

    # version history
    multi = any((p.get("versions") or 0) >= 2 for p in checked_pkgs) or (
        gh and isinstance(gh.get("releases"), int) and gh["releases"] >= 2
    )
    cl = gh.get("changelog_file") if gh else None
    if multi or cl not in (None, U):
        st["versions"] = "pass"
        if cl not in (None, U):
            ev["versions"] = cl
        elif any((p.get("versions") or 0) >= 2 for p in checked_pkgs):
            n = max(p.get("versions") or 0 for p in checked_pkgs)
            ev["versions"] = {"en": f"{n} releases", "zh": f"{n} 个版本"}
        else:
            ev["versions"] = {
                "en": f"{gh.get('releases')} GitHub releases",
                "zh": f"{gh.get('releases')} 个 GitHub Release",
            }
    elif remote_only and not gh:
        st["versions"] = "na"
    elif sig is None or cl == U or (gh and gh.get("releases") == U) or any(p.get("exists") == U for p in pkgs):
        st["versions"] = U  # not yet known (changelog check or GitHub release count did not complete)
    else:
        st["versions"] = "miss"

    # security channel
    sf = gh.get("security_file") if gh else None
    if sf not in (None, U):
        st["security"] = "pass"
        ev["security"] = sf
    elif remote_only and not gh:
        site = (sig or {}).get("site") or {}
        stx = site.get("security_txt")
        if stx not in (None, U) and (site.get("security_txt_expires") or "9999") <= now.strftime("%Y-%m-%dT%H:%M:%SZ"):
            stx = None  # the file has expired since it was read: RFC 9116 says not to use it
        st["security"] = "pass" if stx not in (None, U) else ("miss" if stx is None and sig and "site" in sig else U)
        ev["security"] = stx if stx not in (None, U) else None
    elif gh and sf is None:
        st["security"] = "miss"
    else:
        st["security"] = U

    # distribution and version match
    if listed:  # packages found through the repository (scan.detect_packages): each points back to it
        ok = [p for p in checked_pkgs if p.get("exists")]
        st["distribution"] = "pass" if ok else (U if sig is None or any(p.get("exists") == U for p in pkgs) else "miss")
        ev["distribution"] = ", ".join(f"{p['type']}:{p['identifier']}" for p in ok) or None
        st["version_match"] = "na"  # nothing declares a version
    elif s.get("packages"):
        if not pkgs:
            st["distribution"] = st["version_match"] = U
        elif checked_pkgs and (any(p.get("exists") for p in checked_pkgs) or len(checked_pkgs) == len(pkgs)):
            ok = [p for p in checked_pkgs if p.get("exists")]
            st["distribution"] = "pass" if ok else "miss"
            ev["distribution"] = ", ".join(f"{p['type']}:{p['identifier']}" for p in ok) or None
            vm = [p for p in ok if p.get("version_found")]
            st["version_match"] = "pass" if vm else ("miss" if len(checked_pkgs) == len(pkgs) else U)
            ev["version_match"] = (vm[0].get("version") or s.get("version")) if vm else None
        else:  # some package checks did not complete and none found the package yet: pending
            st["distribution"] = st["version_match"] = U
    elif remotes:
        ok = all(r.get("url", "").startswith("https://") for r in remotes)
        st["distribution"] = "pass" if ok else "miss"
        ev["distribution"] = remotes[0].get("url")
        st["version_match"] = "na"
    else:
        st["distribution"] = "miss"
        st["version_match"] = "na"

    # maintenance
    status = meta.get("status", "active")
    archived = gh.get("archived") if gh else None
    if status != "active" or archived is True:
        st["active"] = "miss"
    elif archived == U and public is True:
        st["active"] = U  # listed as active, but whether the repository is archived is not known yet
    else:
        st["active"] = "pass"
    ev["active"] = (
        status
        if not listed
        else ({"en": "Repository not archived", "zh": "仓库未归档"} if st["active"] == "pass" else None)
    )
    dates = [_date(meta.get("updatedAt") or meta.get("publishedAt") or "")]
    dates += [_date(p.get("last_release") or "") for p in checked_pkgs]
    if gh and gh.get("pushed_at") not in (None, U):
        dates.append(_date(gh["pushed_at"]))
    dates = [d for d in dates if d and d <= now + timedelta(hours=1)]  # a date in the future is not evidence
    if dates:
        last = max(dates)
        days = (now - last).days
        ev["recent"] = last.date().isoformat()
        pts = 10 if days <= 183 else 7 if days <= 365 else 4 if days <= 730 else 2
        st["recent"] = "pass" if pts == 10 else ("partial:%d" % pts)
        if pts < 10 and any(p.get("exists") == U for p in pkgs):
            st["recent"] = U  # a package not read yet may carry a newer release
    else:
        st["recent"] = U

    # totals
    earned = done = applicable = 0
    for cid, grp, pts, *_ in CHECKS:
        v = st[cid]
        if v == "na":
            continue
        applicable += pts
        if v == U:
            continue
        done += pts
        if v == "pass":
            earned += pts
        elif v.startswith("partial:"):
            earned += int(v.split(":")[1])
    coverage = done / applicable if applicable else 0
    score = round(100 * earned / done) if done else None
    if score is not None and done < applicable:
        score = min(score, 99)
    capped = False
    published = coverage >= 0.8
    passed = sum(1 for v in st.values() if v == "pass")
    total = sum(1 for v in st.values() if v not in ("na", U))
    tips = []
    for cid, grp, pts, en, zh, tip_en, tip_zh in CHECKS:
        v = st[cid]
        gain = pts if v == "miss" else (pts - int(v.split(":")[1]) if v.startswith("partial:") else 0)
        if listed and cid in LISTED_TIPS:
            tip_en, tip_zh = LISTED_TIPS[cid]
        if gain and tip_en and applicable:  # how far the score itself rises once this check is met
            up = score_of(st, {cid: "pass"}) - score if score is not None else round(100 * gain / applicable)
            tips.append({"id": cid, "gain": up, "en": tip_en, "zh": tip_zh})
    tips.sort(key=lambda t: -t["gain"])
    # the score once every tip is followed, by the same formula (adding rounded steps would drift)
    reachable = score_of(st, {t["id"]: "pass" for t in tips}) if tips and score is not None else score
    return {
        "name": name,
        "title": s.get("title")
        or (name if name.split("/")[-1].lower() in ("mcp", "server", "mcp-server", "remote") else None),
        "description": s.get("description"),
        "version": s.get("version"),
        "websiteUrl": link(s.get("websiteUrl")),
        "repository": link(repo_url),
        "subfolder": (s.get("repository") or {}).get("subfolder"),
        "kind": "remote"
        if remote_only
        else ("package" if s.get("packages") or (listed and any(p.get("exists") is True for p in pkgs)) else "other"),
        "packages": [{"type": p.get("registryType"), "id": p.get("identifier")} for p in s.get("packages") or []]
        or [
            {"type": p.get("type"), "id": p.get("identifier")}
            for p in (pkgs if listed else [])
            if p.get("exists") is True
        ],
        "listed_in": [dict(x) for x in listed.get("sources") or []] if listed else None,
        "remotes": [R.hide_all(r.get("url")) for r in remotes],
        "status": st,
        "evidence": {k: R.hide_all(v, link) for k, v in ev.items()},
        "score": score if published else None,
        "raw_score": score,
        "coverage": round(coverage, 3),
        "pending": round(100 * (applicable - done) / applicable) if applicable else 0,
        "capped": capped,
        "passed": passed,
        "total": total,
        "tips": tips,
        "reachable": reachable,
        "claim": False,
        "early_claim": False,
        "stars": gh.get("stars") if gh else None,
        "registry_status": None if listed else status,
        "published_at": meta.get("publishedAt"),
        "updated_at": meta.get("updatedAt"),
        "checked_at": (sig or {}).get("checked_at"),
        "rules": RULES_VERSION,
        "pending_checks": [c[0] for c in CHECKS if st.get(c[0]) == U],
        "pending_note": None if published else PENDING_NOTE,
    }


# Tips that read differently for a server listed in another directory, which has no server.json yet.
LISTED_TIPS = {
    "distribution": (
        "Publish the package to npm or PyPI with its repository field set to this repository",
        "把包发布到 npm 或 PyPI，并在包信息的 repository 字段填写这个仓库",
    ),
    "source_link": ("Keep the repository public", "保持仓库公开"),
}


# Shown (pages, JSON, MCP tools) while a score is not published yet.
PENDING_NOTE = {
    "en": "Score coming soon: a score is published once checks worth at least 80% of the applicable points are complete. "
    "The checks in pending_checks run again automatically in the next daily scan, and the score appears as soon as they "
    "finish. Nothing is needed from the project; keeping the repository and website listed in the Registry entry public "
    "and reachable helps them finish.",
    "zh": "分数即将公布：适用检查完成的分值达到 80% 后公布分数。pending_checks 里的检查会在下一次每日扫描时自动重新进行，"
    "完成后立即显示分数。项目方无需任何操作；保持 Registry 条目里登记的仓库和网址公开、可访问，有助于更快完成。",
}


# Public tier standard. Diamond needs 100 held for DIAMOND_DAYS consecutive daily records under the
# same rules version (history.py); without that history a 100 is Platinum.
TIERS = (("platinum", 98), ("gold", 90), ("silver", 80), ("bronze", 60), ("starter", 0))
DIAMOND_DAYS = 30


def tier(score, streak=None):
    if score is None:
        return None
    if score == 100 and streak is not None and streak >= DIAMOND_DAYS:
        return "diamond"
    return next(k for k, lo in TIERS if score >= lo)
