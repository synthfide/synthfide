"""MCP Ecosystem Transparency Report: synthfide.com/mcp/report/ (English and Chinese on one page).

Every number on the page is computed by stats() from the same records the build writes to mcp/api/<name>.json,
and is published with the page as mcp/report/data.json, so the page, the data and the per-server files always agree.

  python report.py verify [https://synthfide.com]          recompute the headline numbers from the live
                                                          mcp/api/index.json and compare with data.json
  python report.py verify [https://synthfide.com] --full   also fetch every server's JSON and recompute every number
"""

import json
import statistics
import sys
from datetime import datetime, timezone
from html import escape

import score as S
from card import TIER_NAME

SITE = "https://synthfide.com"
URL = SITE + "/mcp/report/"
CHECK_IDS = [c[0] for c in S.CHECKS]
LABEL = {c[0]: (c[3], c[4]) for c in S.CHECKS}
TIER_RANGE = {
    "diamond": "100 × 30d",
    "platinum": "98–100",
    "gold": "90–97",
    "silver": "80–89",
    "bronze": "60–79",
    "starter": "0–59",
}
KIND_NAME = {
    "remote": ("Hosted endpoint only", "仅远程端点"),
    "package": ("Package listed", "已声明软件包"),
    "other": ("Other", "其他"),
}


def T(en, zh):
    return f'<span lang="en">{en}</span><span lang="zh-CN">{zh}</span>'


def pct(n, d):
    """Percent with one decimal, as published (half away from zero, never banker's rounding)."""
    if not d:
        return 0.0
    return int(n * 1000 / d + 0.5) / 10


def median(xs):
    return statistics.median(xs) if xs else None


def stats(results, registry_total, date):
    """The report's numbers. results: the build's per-server records (the content of mcp/api/<name>.json)."""
    scored = [r for r in results if r.get("score") is not None]
    sc = [r["score"] for r in scored]
    n = len(scored)
    tiers = {}
    for r in scored:
        t = r.get("tier") or S.tier(r["score"])
        tiers[t] = tiers.get(t, 0) + 1
    tiers = {t: tiers.get(t, 0) for t in ("diamond", "platinum", "gold", "silver", "bronze", "starter")}
    checks = {}
    for cid in CHECK_IDS:
        c = {"pass": 0, "partial": 0, "miss": 0, "na": 0, "pending": 0}
        for r in scored:
            st = (r.get("status") or {}).get(cid)
            if st == "pass":
                c["pass"] += 1
            elif isinstance(st, str) and st.startswith("partial"):
                c["partial"] += 1
            elif st == "miss":
                c["miss"] += 1
            elif st == "na":
                c["na"] += 1
            else:
                c["pending"] += 1
        done = c["pass"] + c["partial"] + c["miss"]
        c["applies"] = done + c["pending"]
        c["checked"] = done
        c["pass_rate"] = pct(c["pass"], done)
        checks[cid] = c
    kinds = {}
    for k in ("remote", "package", "other"):
        ks = [r["score"] for r in scored if r.get("kind") == k]
        kinds[k] = {
            "servers": len(ks),
            "share": pct(len(ks), n),
            "median": median(ks),
            "full_marks": sum(1 for s in ks if s == 100),
        }
    pkg = {}
    for r in scored:
        for t in sorted({(p or {}).get("type") for p in (r.get("packages") or []) if (p or {}).get("type")}):
            pkg[t] = pkg.get(t, 0) + 1
    hist = [0] * 10  # 0-9, 10-19, ..., 90-100
    for s in sc:
        hist[min(s // 10, 9)] += 1
    full = sum(1 for s in sc if s == 100)
    gold_plus = tiers["diamond"] + tiers["platinum"] + tiers["gold"]
    gaps = sorted((cid for cid in CHECK_IDS if checks[cid]["checked"]), key=lambda cid: (-checks[cid]["miss"], cid))[:3]
    return {
        "title": "MCP Ecosystem Transparency Report",
        "date": date,
        "rules": S.RULES_VERSION,
        "registry_servers": registry_total,
        "pages": len(results),
        "scored": n,
        "coverage_of_registry": pct(n, registry_total),
        "median": median(sc),
        "mean": round(sum(sc) / n, 1) if n else None,
        "full_marks": full,
        "full_marks_share": pct(full, n),
        "gold_or_above": gold_plus,
        "gold_or_above_share": pct(gold_plus, n),
        "silver_or_above_share": pct(gold_plus + tiers["silver"], n),
        "tiers": tiers,
        "histogram": hist,
        "checks": checks,
        "kinds": kinds,
        "package_types": dict(sorted(pkg.items(), key=lambda x: (-x[1], x[0]))),
        "top_gaps": gaps,
        "definitions": {
            "pass_rate": "servers that passed the check / servers where the check applies and was completed",
            "recent": "pass = an update within 6 months; partial = within 7 to 24 months or older",
            "kinds": "remote = hosted endpoint with no package; package = at least one npm, PyPI, OCI or other package",
            "source": "the same records as https://synthfide.com/mcp/api/<registry-name>.json, rules v"
            + S.RULES_VERSION,
        },
    }


def f(n):
    """Thousands separator; whole-number floats drop their .0."""
    if isinstance(n, float) and n.is_integer():
        n = int(n)
    return f"{n:,}" if isinstance(n, int) else f"{n}"


def bars(rows, aria, lw=None):
    """Horizontal bar chart in HTML and CSS (readable on phones, switches language with the page).
    rows: [(label_en, label_zh, value, max, right_text)]."""
    out = [f'<div class="rbars" role="img" aria-label="{escape(aria)}">']
    for en, zh, v, mx, right in rows:
        w = 0 if not mx else max(0.4, 100 * v / mx)
        out.append(
            f'<div class="rrow"><span class="rl">{T(escape(en), escape(zh))}</span>'
            f'<span class="rtrack"><i style="width:{w:.1f}%"></i></span><b class="rv">{escape(right)}</b></div>'
        )
    out.append("</div>")
    return "".join(out)


def histogram(hist, aria):
    mx = max(hist) or 1
    out = [f'<div class="rhist" role="img" aria-label="{escape(aria)}">']
    for i, v in enumerate(hist):
        out.append(
            f'<div class="rcol"><b class="rv">{f(v)}</b><span class="rbar" style="height:{100 * v / mx:.1f}%"></span>'
            f'<span class="rl">{i * 10}–{i * 10 + 9 if i < 9 else 100}</span></div>'
        )
    out.append("</div>")
    return "".join(out)


def share_text(d, lang):
    """A post that fits on X (280 weighted characters; see x_length)."""
    if lang == "en":
        return (
            f"The MCP Ecosystem Transparency Report: we scored {f(d['scored'])} servers in the official MCP "
            f"Registry ({d['coverage_of_registry']}%) on 12 public checks:\n"
            f"• median score {f(d['median'])}/100\n"
            f"• {d['gold_or_above_share']}% scored 90+; {f(d['full_marks'])} earned 100\n"
            f"• {d['checks']['recent']['pass_rate']}% had an update in the past 6 months\n"
            f"Data and verification: {URL}"
        )
    return (
        f"《MCP 生态透明度报告》发布：用 12 项公开检查为官方 MCP Registry 的 {f(d['scored'])} 个服务器评分。"
        f"透明度得分中位数 {f(d['median'])} 分；{d['gold_or_above_share']}% 得分达到 90 分及以上，{f(d['full_marks'])} 个获得满分；"
        f"{d['checks']['recent']['pass_rate']}% 近 6 个月内有更新记录。数据公开可核对：{URL}"
    )


ONE = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))  # X's weight-1 ranges (twitter-text config v3)


def x_length(text):
    """Length as X counts it: a link is 23, a character in ONE is 1, any other (CJK, •, emoji) 2."""
    import re

    n = 0
    for part in re.split(r"(https?://\S+)", text):
        if part.startswith("http"):
            n += 23
        else:
            n += sum(1 if any(lo <= ord(ch) <= hi for lo, hi in ONE) else 2 for ch in part)
    return n


AGENT_EN = (
    "Help me check my MCP server against the Synthfide MCP Ecosystem Transparency Report "
    "(https://synthfide.com/mcp/report/). Look at this repository and tell me which of these are already in place: "
    "a SECURITY.md that says how to report a vulnerability, a CHANGELOG or more than one release, a license, a README "
    "with install or connection steps, and a server.json whose repository URL points to this repository. For each "
    "missing item, draft the smallest change using only facts from this repository or facts I confirm. Do not invent "
    "contacts, versions or license terms. Ask me before you edit, commit or publish anything."
)
AGENT_ZH = (
    "帮我对照 Synthfide《MCP 生态透明度报告》（https://synthfide.com/mcp/report/）检查我的 MCP 服务器。"
    "看看这个仓库里以下几项是否已经具备：写明如何报告安全问题的 SECURITY.md、CHANGELOG 或多个版本发布、许可证、"
    "包含安装或连接步骤的 README，以及 repository 地址指向本仓库的 server.json。对每个缺少的项目，只用本仓库里的事实"
    "或我确认过的信息，起草尽可能精简的修改方案。不要编造联系方式、版本号或许可证条款。修改、提交或发布之前先问我。"
)


def page_body(d, root):
    n = d["scored"]
    c = d["checks"]
    k = d["kinds"]
    sec, ver, own = c["security"], c["versions"], c["ownership"]
    tile = lambda big, en, zh: f'<div class="rtile"><b>{big}</b><span>{T(en, zh)}</span></div>'
    tiles = "".join(
        [
            tile(f(n), "MCP servers scored", "已评分 MCP 服务器"),
            tile(f"{d['coverage_of_registry']}%", "of the official MCP Registry covered", "官方 MCP Registry 覆盖率"),
            tile(f"{f(d['median'])}/100", "median transparency score", "透明度得分中位数"),
            tile(f"{d['gold_or_above_share']}%", "scored 90 or higher", "得分达到 90 分及以上"),
        ]
    )
    # one medal per tier, every tier shown (also at zero); each server counts in exactly one tier
    medals = "".join(
        f'<div class="rmedal" role="listitem"><img src="{root}mcp/medals/{t}.webp" alt="" width="98" height="70" loading="lazy">'
        f'<b>{T(*TIER_NAME[t])}</b><span class="rr">{TIER_RANGE[t]}</span><span class="rn">{f(v)}</span>'
        f'<span class="rp">{T(f"{f(pct(v, n))}% of {f(n)}", f"占 {f(n)} 个中的 {f(pct(v, n))}%")}</span></div>'
        for t, v in d["tiers"].items()
    )
    check_rows = [
        (
            LABEL[cid][0],
            LABEL[cid][1],
            c[cid]["pass_rate"],
            100,
            f"{c[cid]['pass_rate']}% · {f(c[cid]['pass'])}/{f(c[cid]['checked'])}",
        )
        for cid in sorted(CHECK_IDS, key=lambda x: (-c[x]["pass_rate"], CHECK_IDS.index(x)))
        if c[cid]["checked"]
    ]
    kind_rows = [
        (KIND_NAME[kd][0], KIND_NAME[kd][1], k[kd]["servers"], n, f"{f(k[kd]['servers'])} · {k[kd]['share']}%")
        for kd in ("remote", "package", "other")
        if k[kd]["servers"]
    ]
    pkg_rows = "".join(
        f"<tr><td><code>{escape(t)}</code></td><td>{f(v)}</td></tr>" for t, v in d["package_types"].items()
    )
    table = "".join(
        f"<tr><td>{T(LABEL[cid][0], LABEL[cid][1])}</td><td>{f(c[cid]['checked'])}</td><td>{f(c[cid]['pass'])}</td>"
        f"<td>{f(c[cid]['partial']) if cid == 'recent' else '—'}</td><td>{f(c[cid]['miss'])}</td><td>{c[cid]['pass_rate']}%</td></tr>"
        for cid in CHECK_IDS
    )
    gaps = "".join(
        "<li>"
        + T(
            LABEL[g][0] + ": " + f(c[g]["miss"]) + " servers: not detected",
            LABEL[g][1] + "：" + f(c[g]["miss"]) + " 个服务器未检测到",
        )
        + "</li>"
        for g in d["top_gaps"]
    )
    findings = [
        T(
            f"<b>More than half of scored servers reach Gold or above.</b> {d['gold_or_above_share']}% score 90 or higher, "
            f"and {d['silver_or_above_share']}% score 80 or higher. The median transparency score is {f(d['median'])} out of 100.",
            f"<b>超过半数的已评分服务器达到黄金级及以上。</b>{d['gold_or_above_share']}% 的服务器得分达到 90 分及以上，"
            f"{d['silver_or_above_share']}% 达到 80 分及以上。透明度得分中位数为 {f(d['median'])} 分（满分 100）。",
        ),
        T(
            f"<b>{f(d['full_marks'])} servers earn the maximum score of 100</b>, {d['full_marks_share']}% of all scored servers.",
            f"<b>{f(d['full_marks'])} 个服务器获得满分 100 分</b>，占全部已评分服务器的 {d['full_marks_share']}%。",
        ),
        T(
            f"<b>Most servers are hosted endpoints.</b> {k['remote']['share']}% of scored servers ({f(k['remote']['servers'])}) "
            f"declare a remote endpoint and no package, and {f(k['remote']['full_marks'])} of them earn 100. "
            f"{k['package']['share']}% ({f(k['package']['servers'])}) list at least one package.",
            f"<b>多数服务器以远程端点形式提供。</b>{k['remote']['share']}% 的已评分服务器（{f(k['remote']['servers'])} 个）"
            f"只声明了远程端点、没有软件包，其中 {f(k['remote']['full_marks'])} 个获得满分。"
            f"{k['package']['share']}% 的服务器（{f(k['package']['servers'])} 个）至少声明了一种软件包。",
        ),
        T(
            f"<b>{c['recent']['pass_rate']}% show an update within the past six months.</b> Among servers checked for active status, "
            f"{c['active']['pass_rate']}% are listed as active and not archived.",
            f"<b>{c['recent']['pass_rate']}% 的已评分服务器在近六个月内有更新记录。</b>在已完成活跃状态检查的服务器中，"
            f"{c['active']['pass_rate']}% 处于活跃状态、未归档。",
        ),
        T(
            f"<b>{own['pass_rate']}% link the publisher to the repository or domain.</b> For these servers checked, the repository "
            f"owner matches the Registry namespace, the repository declares the server's Registry name, or the endpoint domain "
            f"matches the namespace.",
            f"<b>{own['pass_rate']}% 的服务器通过了发布者与仓库或服务域名的关联核对。</b>即仓库所有者与 Registry 命名空间匹配、"
            f"仓库声明了该服务器的 Registry 名称，或服务域名与命名空间匹配。",
        ),
        T(
            f"<b>Security reporting is the most common opportunity to improve transparency.</b> We found a public reporting "
            f"channel for {sec['pass_rate']}% of the {f(sec['checked'])} servers checked. A SECURITY.md that explains how to report "
            f"a vulnerability makes this information easy to find. Version history ({ver['pass_rate']}% of servers checked) "
            f"is the next most common item.",
            f"<b>公开安全问题报告渠道，是最普遍的透明度改进方向。</b>在已完成检查的 {f(sec['checked'])} 个服务器中，"
            f"{sec['pass_rate']}% 检测到了公开报告渠道。项目方可以在 SECURITY.md 中说明如何报告安全漏洞，让相关信息更容易找到。"
            f"其次是版本记录（已检查服务器中通过率为 {ver['pass_rate']}%）。",
        ),
    ]
    scope = T(
        f"Score statistics cover all {f(n)} scored servers. Each check's rate includes only servers where that check "
        f"applies and was completed.",
        f"分数统计涵盖全部 {f(n)} 个已评分服务器。各单项通过率只统计该检查适用且已完成检查的服务器。",
    )
    data_url = f"{root}mcp/report/data.json"
    return f'''
<section class="rhero">
  <div class="tag">{
        T(
            f"Data as of {d['date']} · rules v{d['rules']} · updated daily",
            f"数据截至 {d['date']} · 规则 v{d['rules']} · 每日更新",
        )
    }</div>
  <h1>{T("MCP Ecosystem <em>Transparency Report</em>", "MCP 生态<em>透明度报告</em>")}</h1>
  <p class="sub">{
        T(
            f"We scored {f(n)} of the {f(d['registry_servers'])} servers in the official MCP Registry ({d['coverage_of_registry']}%). Our 12 public checks measure transparency across publisher information, source and homepage links, documentation, distribution and recent updates. The data and the verification tools are public.",
            f"我们对官方 MCP Registry 中 {f(d['registry_servers'])} 个服务器里的 {f(n)} 个进行了透明度评分，覆盖率 {d['coverage_of_registry']}%。12 项公开检查涵盖发布者信息、源码或主页链接、使用文档、交付方式和近期更新。报告数据和核对工具均公开提供。",
        )
    }</p>
  <div class="rtiles">{tiles}</div>
</section>
<section id="findings"><div class="eyebrow" aria-hidden="true">01</div><h2>{T("Key findings", "主要发现")}</h2>
<p class="lead">{scope}</p>
<ol class="rfind">{"".join(f"<li>{x}</li>" for x in findings)}</ol>
</section>
<section id="tiers"><div class="eyebrow" aria-hidden="true">02</div><h2>{T("Score tiers", "分数等级")}</h2>
<div class="rcard"><div class="rmedals" role="list" aria-label="Scored MCP servers by tier">{medals}</div>
<p class="muted">{
        T(
            "Each scored server is in exactly one tier. Diamond needs 100 on every daily record for 30 days in a row.",
            "每个已评分的服务器只属于一个等级。钻石级需要连续 30 天每日记录均为 100 分。",
        )
    }</p></div>
<div class="rcard"><h3>{T("Score distribution", "分数分布")}</h3>{
        histogram(d["histogram"], "Scored MCP servers by score range")
    }</div>
</section>
<section id="checks"><div class="eyebrow" aria-hidden="true">03</div><h2>{T("Check by check", "逐项检查")}</h2>
<p class="lead">{
        T(
            "Share of servers that passed each check, among servers where the check applies and was completed.",
            "各项检查的通过比例，分母为该检查适用且已完成检查的服务器。",
        )
    }</p>
<div class="rcard">{bars(check_rows, "Pass rate of each check")}</div>
<details class="fold"><summary>{
        T("See the full table", "查看完整统计表")
    }</summary><div class="rscroll"><table class="rules rtable"><thead><tr><th>{T("Check", "检查项")}</th><th>{
        T("Checked", "已检查")
    }</th><th>{T("Passed", "通过")}</th><th>{T("Partial credit", "部分得分")}</th><th>{
        T("Not passed", "未通过")
    }</th><th>{T("Pass rate", "通过率")}</th></tr></thead><tbody>{table}</tbody></table></div></details>
<h3 class="rh3">{T("Most common transparency gaps", "最常见的透明度改进方向")}</h3><ol class="fine">{gaps}</ol>
</section>
<section id="kinds"><div class="eyebrow" aria-hidden="true">04</div><h2>{
        T("How servers are delivered", "服务器的交付方式")
    }</h2>
<div class="rcard">{bars(kind_rows, "Scored MCP servers by delivery")}</div>
<div class="rscroll"><table class="rules rtable"><thead><tr><th>{T("Package type", "软件包类型")}</th><th>{
        T("Servers", "服务器数")
    }</th></tr></thead><tbody>{pkg_rows}</tbody></table></div>
<p class="muted">{
        T(
            "A server that lists more than one package type is counted once under each.",
            "声明了多种软件包类型的服务器，在每种类型下各计一次。",
        )
    }</p>
</section>
<section id="agent"><details class="fold"><summary>{
        T("Server owners: send this to your coding agent", "项目方：把这段话发给你的编程智能体")
    }</summary><p class="lead">{
        T(
            "Use this prompt to ask your coding agent to review your repository for the most common items in this report and suggest improvements.",
            "将这段提示词发给编程智能体，请它对照本报告中最常见的项目检查仓库并提出改进建议。",
        )
    }</p>
<div class="prompt"><div class="bar"><b>prompt</b><button class="copy" type="button" data-copy-lang="report-agent">{
        T("Copy", "复制")
    }</button></div><blockquote id="report-agent-en" lang="en">{
        escape(AGENT_EN)
    }</blockquote><blockquote id="report-agent-zh-CN" lang="zh-CN">{
        escape(AGENT_ZH)
    }</blockquote></div></details></section>
<section id="share"><div class="eyebrow" aria-hidden="true">05</div><h2>{T("Share and cite", "转发与引用")}</h2>
<div class="prompt"><div class="bar"><b>{
        T("post", "帖子")
    }</b><button class="copy" type="button" data-copy-lang="report-share">{
        T("Copy", "复制")
    }</button></div><pre class="rpre" id="report-share-en" lang="en">{
        escape(share_text(d, "en"))
    }</pre><pre class="rpre" id="report-share-zh-CN" lang="zh-CN">{escape(share_text(d, "zh"))}</pre></div>
<div class="prompt"><div class="bar"><b>{
        T("citation", "引用")
    }</b><button class="copy" type="button" data-copy-lang="report-cite">{
        T("Copy", "复制")
    }</button></div><pre class="rpre" id="report-cite-en" lang="en">Synthfide, "MCP Ecosystem Transparency Report", data as of {
        d["date"]
    }, rules v{d["rules"]}. {
        URL
    }</pre><pre class="rpre" id="report-cite-zh-CN" lang="zh-CN">Synthfide，《MCP 生态透明度报告》，数据截至 {
        d["date"]
    }，规则 v{d["rules"]}。{URL}</pre></div>
<p class="muted">{
        T(
            "The numbers on this page are free to quote with a link to this page.",
            "引用本页数字时请附上本页链接，无需另行授权。",
        )
    }</p>
</section>
<section id="method"><div class="eyebrow" aria-hidden="true">06</div><h2>{T("Method and data", "方法与数据")}</h2>
<ul class="fine">
<li>{
        T(
            f"Population: the latest version of every server in the official MCP Registry ({f(d['registry_servers'])} servers). {f(n)} have a published score; a score is published once at least 80% of the applicable points are checked.",
            f"范围：官方 MCP Registry 中每个服务器的最新版本（共 {f(d['registry_servers'])} 个）。其中 {f(n)} 个已公布分数；已检查的分值达到适用总分值的 80% 后才公布分数。",
        )
    }</li>
<li>{
        T(
            "The 12 checks, their points and the tiers are published on the scoring page. Checks that do not apply to a server (for example a package version for a hosted endpoint) are left out of its total.",
            "12 项检查、分值和等级标准见评分规则页。对某个服务器不适用的检查（例如远程服务的包版本）不计入其总分。",
        )
    } <a href="{root}mcp/#how">{T("Scoring rules", "评分规则")}</a></li>
<li>{
        T(
            "The scan reads public metadata from the MCP Registry, GitHub, npm, PyPI and GHCR. It never installs packages or calls remote MCP endpoints. Stars, downloads and brand recognition never add points.",
            "扫描只读取 MCP Registry、GitHub、npm、PyPI、GHCR 上的公开元数据，不安装任何包，也不调用远程 MCP 端点。Stars、下载量、品牌知名度都不加分。",
        )
    }</li>
<li>{
        T(
            "The score measures public, verifiable project information. It is not a security audit, endorsement or guarantee of reliability.",
            "透明度分衡量可公开核实的项目信息，不是安全审计、背书或可靠性保证。",
        )
    }</li>
</ul>
<h3 class="rh3">{T("Data and verification", "数据与核对方法")}</h3>
<p class="lead">{
        T(
            "This page is rebuilt every day from the same records as each server's JSON file. Download the report data and independently verify this edition's statistics against the score files published the same day:",
            "本页每天由与每个服务器 JSON 文件相同的记录重新生成。可以下载报告数据，对照同一天发布的评分文件独立核对本期统计结果：",
        )
    }</p>
<p class="rlinks"><a class="btn s" href="{data_url}">{
        T("Report data (JSON)", "报告数据（JSON）")
    }</a><a class="btn s" href="{root}mcp/api/index.json">{
        T("Every score (JSON)", "全部分数（JSON）")
    }</a><a class="btn s" href="https://github.com/synthfide/synthfide/blob/main/mcp-score/report.py">{
        T("Source code", "源代码")
    }</a></p>
<pre class="codeblk">git clone https://github.com/synthfide/synthfide && cd synthfide/mcp-score
python3 report.py verify          # {
        T("headline numbers, from the public score index", "核对主要数字（读取公开分数索引）")
    }
python3 report.py verify --full   # {
        T("every number, from every server's JSON", "核对全部数字（读取每个服务器的 JSON）")
    }</pre>
</section>'''


def write_report(results, registry_total, out_dir, page_fn, date=None):
    """Writes OUT/mcp/report/{index.html,data.json}. page_fn is build.page (the site frame)."""
    import os

    date = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    d = stats(results, registry_total, date)
    m = os.path.join(out_dir, "mcp", "report")
    os.makedirs(m, exist_ok=True)
    with open(os.path.join(m, "data.json"), "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
    desc = (
        f"{d['scored']:,} MCP servers scored on 12 public checks: median {f(d['median'])}/100, "
        f"{d['gold_or_above_share']}% at Gold or above, {d['full_marks']:,} with a perfect 100."
    )
    html = page_fn(
        f"MCP Ecosystem Transparency Report · {d['date']} · Synthfide", desc, page_body(d, "../../"), "../../", URL
    )
    with open(os.path.join(m, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html)
    return d


# ---- verify: recompute from the live, public files ----


def _get(url):
    import urllib.request

    req = urllib.request.Request(url, headers={"user-agent": "synthfide-report-verify"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def headline(index_rows):
    """The numbers that mcp/api/index.json alone settles: [name, title, score, passed, total, registry] rows. The
    report counts servers in the official MCP Registry only, so rows marked registry: false are left out."""
    index_rows = [row for row in index_rows if len(row) < 6 or row[5] is not False]
    sc = [row[2] for row in index_rows if row[2] is not None]
    n = len(sc)
    full = sum(1 for s in sc if s == 100)
    hist = [0] * 10
    for s in sc:
        hist[min(s // 10, 9)] += 1
    by_tier = {}
    for s in sc:
        t = S.tier(s)
        by_tier[t] = by_tier.get(t, 0) + 1
    return {
        "pages": len(index_rows),
        "scored": n,
        "median": median(sc),
        "mean": round(sum(sc) / n, 1) if n else None,
        "full_marks": full,
        "histogram": hist,
        "gold_or_above": by_tier.get("platinum", 0) + by_tier.get("gold", 0),
        "platinum_incl_diamond": by_tier.get("platinum", 0),
        "gold": by_tier.get("gold", 0),
        "silver": by_tier.get("silver", 0),
        "bronze": by_tier.get("bronze", 0),
        "starter": by_tier.get("starter", 0),
    }


def compare(pub, idx_head):
    """Differences between the published report data and the numbers recomputed from the index."""
    want = dict(pub)
    t = want.get("tiers", {})
    want.update(
        {
            "platinum_incl_diamond": t.get("platinum", 0) + t.get("diamond", 0),
            "gold": t.get("gold", 0),
            "silver": t.get("silver", 0),
            "bronze": t.get("bronze", 0),
            "starter": t.get("starter", 0),
        }
    )
    return [f"{k}: report {want.get(k)!r}, recomputed {v!r}" for k, v in idx_head.items() if want.get(k) != v]


def verify(site=SITE, full=False):
    pub = _get(site + "/mcp/report/data.json")
    idx = _get(site + "/mcp/api/index.json")["servers"]
    diffs = compare(pub, headline(idx))
    if full:
        import urllib.parse
        from concurrent.futures import ThreadPoolExecutor

        names = [row[0] for row in idx]
        get = lambda n: _get(site + "/mcp/api/" + urllib.parse.quote(n, safe="/@.-_~") + ".json")
        with ThreadPoolExecutor(32) as ex:
            recs = list(ex.map(get, names))
        again = stats([r for r in recs if not r.get("listed_in")], pub["registry_servers"], pub["date"])
        diffs += [
            f"{k}: report {pub.get(k)!r}, recomputed {again[k]!r}"
            for k in again
            if k != "definitions" and pub.get(k) != json.loads(json.dumps(again[k]))
        ]
    print(f"report data as of {pub['date']}: {pub['scored']:,} scored servers")
    if diffs:
        print("\n".join(diffs))
        print("The published data and the public files differ. If the site was rebuilt during the check, run it again.")
        return 1
    print(
        "every number checked matches"
        + (" (all server files read)" if full else " (score index; add --full for every number)")
    )
    return 0


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if a and a[0] == "verify":
        sys.exit(verify(a[1].rstrip("/") if len(a) > 1 else SITE, "--full" in sys.argv))
    print(__doc__)
