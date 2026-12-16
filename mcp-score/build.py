"""Build the static MCP Transparency Score site.

  python build.py REGISTRY.json SIGNALS.json OUT_DIR [--only-scanned]

Writes OUT_DIR/mcp/{index.html, s/<name>/index.html, badge/<name>.svg,
badge/<name>/checks.svg, api/<name>.json, api/index.json, mcp.css, mcp.js}.
"""
import json, os, sys, shutil
from html import escape
from datetime import datetime, timezone
from urllib.parse import quote
import score as S
import badge as B
import claims as C

SITE = "https://synthfide.com"
HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ISSUES = "https://github.com/synthfide/synthfide/issues/new"


def T(en, zh):
    return f'<span lang="en">{en}</span><span lang="zh-CN">{zh}</span>'


LOGO = ('<svg class="mark" viewBox="0 0 100 100" aria-hidden="true"><defs><linearGradient id="g{0}" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#2563EB"/><stop offset="1" stop-color="#38BDF8"/></linearGradient></defs>'
        + "".join(f'<path d="M50,44 C40,34 42,16 50,8 C58,16 60,34 50,44 Z" fill="url(#g{{0}})" transform="rotate({a} 50 50)"/>' for a in (0, 90, 180, 270))
        + "".join(f'<path d="M50,44 C43,37 44,26 50,20 C56,26 57,37 50,44 Z" fill="url(#g{{0}})" opacity=".55" transform="rotate({a} 50 50)"/>' for a in (45, 135, 225, 315))
        + '<circle cx="50" cy="50" r="4" fill="url(#g{0})"/></svg>')


def page(title, desc, body, root, canonical, og_image=None):
    return f'''<!DOCTYPE html>
<html lang="en" data-lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="{escape(desc)}">
<link rel="canonical" href="{canonical}">
<link rel="stylesheet" href="{root}assets/site.css">
<link rel="stylesheet" href="{root}mcp/mcp.css">
<link rel="icon" type="image/svg+xml" href="{root}assets/favicon.svg">
<meta name="theme-color" content="#F6F9FF">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(desc)}">
<meta property="og:image" content="{og_image or SITE + '/assets/og-image.png'}">
<meta property="og:url" content="{canonical}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@synthfide">
<script>(function(){{var q=new URLSearchParams(location.search).get("lang");var l=q||localStorage.getItem("sf-lang")||((navigator.language||"").toLowerCase().indexOf("zh")===0?"zh-CN":"en");if(l==="zh")l="zh-CN";document.documentElement.setAttribute("data-lang",l);document.documentElement.lang=l;}})();</script>
</head>
<body>
<div class="sky" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
<div class="wrap">
<header><a class="logo" href="{root}" aria-label="Synthfide home"><img class="mark" src="{root}assets/favicon.svg" alt="" width="30" height="30"><span class="word">synthfide</span></a><div class="right"><nav aria-label="Main"><a href="{root}mcp/">{T("MCP scores", "MCP 透明度分")}</a><a href="{root}mcp/#how">{T("How scoring works", "评分规则")}</a><a href="https://github.com/synthfide/synthfide/tree/main/mcp-score">GitHub</a></nav><div class="lang" role="group" aria-label="Language"><button type="button" data-set-lang="en">EN</button><button type="button" data-set-lang="zh-CN">中文</button></div></div></header>
<main id="main">
{body}
</main>
<footer class="mfoot">{T("Based on publicly verifiable project information from the official MCP Registry, GitHub, npm, PyPI and GHCR. This score is not a security audit, endorsement or guarantee of reliability.", "依据官方 MCP Registry、GitHub、npm、PyPI、GHCR 上可公开核验的项目信息。本分数不是安全审计、背书或可靠性保证。")} · <a href="{root}mcp/#how">{T("Rules", "规则")} v{S.RULES_VERSION}</a></footer>
</div>
<script src="{root}mcp/mcp.js"></script>
</body>
</html>
'''


def ring(score):
    if score is None:
        return f'<div class="ring0"><b>—</b><small>{T("pending", "待定")}</small></div>'
    c = B.color(score)
    return (f'<div class="ringw" style="--p:{score};--c:{c}"><svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="52" class="trk"/>'
            f'<circle cx="60" cy="60" r="52" class="val" pathLength="100" stroke-dasharray="{score} 100"/></svg>'
            f'<div class="num"><b>{score}</b><small>/ 100</small></div></div>')


def server_page(r, root):
    """Small static shell: SEO/OG text is static, the detail panels render from the embedded JSON (mcp.js)."""
    name = r["name"]
    url = f"{SITE}/mcp/s/{name}/"
    links = []
    if r["repository"]:
        links.append(f'<a href="{escape(r["repository"])}" rel="nofollow noopener">{T("Source", "源码")}</a>')
    if r["websiteUrl"]:
        links.append(f'<a href="{escape(r["websiteUrl"])}" rel="nofollow noopener">{T("Website", "网站")}</a>')
    links.append(f'<a href="{root}mcp/api/{name}.json">JSON</a>')
    claimed = (f'<a class="pill ok" href="{escape(r.get("claim_evidence") or "")}" rel="nofollow noopener">{T("Claim verified through the listed source", "已在所列来源核实认领声明")}</a>' if r["claim"] else "") + \
        (f'<span class="muted early">{T("Early Claim", "早期认领")} · {T("first claimed", "首次认领于")} {r.get("claimed_since", "")}</span>' if r["early_claim"] else "")
    pend = (" · " + T(f"{r['pending']} more points still being checked", f"另有 {r['pending']} 分待检查")) if r.get("pending") else ""
    body = f'''
<section class="srv" data-root="{root}" data-api="{root}mcp/api/{escape(name)}.json">
  <div class="srvhead">
    <div>
      <div class="crumbs"><a href="{root}mcp/">{T("MCP Transparency Score", "MCP 透明度分")}</a> / <code>{escape(name)}</code></div>
      <h1>{escape(r["title"] or name.split("/")[-1])}</h1>
      <p class="sub">{escape(r["description"] or "")}</p>
      <p class="meta">{" · ".join(links)} {claimed}</p>
    </div>
    <div class="scorebox">{ring(r["score"])}<div class="lbl">{T("MCP Transparency Score", "MCP 透明度分")}</div><div class="muted">{T(f"{r['passed']} of {r['total']} checks passed", f"通过 {r['passed']}/{r['total']} 项检查")}{pend}</div><p class="muted what">{T("Measures how complete the publicly verifiable project information is. It does not audit code, install packages or call the server.", "衡量可公开核实的项目信息是否完整，不审计代码、不安装软件包、不调用服务。")}</p></div>
  </div>
  <div class="cols"><div class="checkcol" id="checks"></div><aside id="side"></aside></div>
  <p class="muted stamp">{T("Last checked", "最近检查")}: {escape((r["checked_at"] or "")[:10])} · {T("Rules", "规则")} v{r["rules"]} · {T("Registry version", "Registry 版本")} {escape(r["version"] or "")}</p>
</section>'''
    desc = f"{name}: Synthfide MCP Transparency Score {r['score'] if r['score'] is not None else 'pending'}/100. {r['passed']} of {r['total']} public checks passed."
    return page(f"{r['title'] or name} · MCP Transparency Score · Synthfide", desc, body, root, url)


def js_labels():
    return "window.SF_RULES=" + json.dumps({"checks": [[c[0], c[1], c[2], c[3], c[4]] for c in S.CHECKS],
                                             "groups": [list(g) for g in S.GROUPS], "site": SITE,
                                             "issues": REPO_ISSUES}, ensure_ascii=False) + ";\n"


AGENT_PROMPT_EN = """Check how transparent an MCP server is before I install it.

Use the Synthfide MCP Transparency Score. It is free and needs no sign-up.
1. Find the server's name in the official MCP Registry (for example io.github.github/github-mcp-server).
2. Fetch https://synthfide.com/mcp/api/<name>.json
3. Tell me the score (null means not enough evidence yet), which checks passed, and the top tips in "tips".
4. Link me to https://synthfide.com/mcp/s/<name>/ for the full page.
The score measures public, verifiable project information. It is not a security audit, so still review what the server can access."""
AGENT_PROMPT_ZH = """安装 MCP 服务器之前，先帮我查一下它的公开透明度。

使用 Synthfide MCP 透明度分，免费、无需注册。
1. 在官方 MCP Registry 中找到该服务器的名字（例如 io.github.github/github-mcp-server）。
2. 读取 https://synthfide.com/mcp/api/<名字>.json
3. 告诉我分数（null 表示证据还不够）、哪些检查已通过，以及 "tips" 里的改进建议。
4. 给我完整页面链接 https://synthfide.com/mcp/s/<名字>/
该分数衡量的是可公开核验的项目信息，不是安全审计，仍需留意服务器能访问哪些数据。"""


def index_page(results, root, total_registry):
    scored = [r for r in results if r["score"] is not None]
    n_scored = len(scored)
    rules = "".join(
        f'<tr><td>{T(gen, gzh)}</td><td>{T(en, zh)}</td><td>{pts}</td></tr>'
        for gid, gen, gzh in S.GROUPS for cid, grp, pts, en, zh, *_ in S.CHECKS if grp == gid)
    examples = [r for r in scored if r["name"] in (
        "io.github.github/github-mcp-server", "com.stripe/mcp", "com.notion/mcp", "io.github.synthfide/synthfide-mcp")]
    ex = "".join(f'<a class="excard" href="{root}mcp/s/{r["name"]}/"><b>{escape(r["title"] or r["name"])}</b><code>{escape(r["name"])}</code><span style="color:{B.color(r["score"])}">{r["score"]}</span></a>' for r in examples)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    body = f'''
<section class="mhero">
  <div class="tag">{T(f"{total_registry:,} servers in the official MCP Registry · {n_scored:,} scored so far · updated {now}", f"官方 MCP Registry 共 {total_registry:,} 个服务器 · 已评分 {n_scored:,} 个 · 更新于 {now}")}</div>
  <h1>{T("How transparent is your <em>MCP server</em>?", "你的 <em>MCP 服务器</em>有多透明？")}</h1>
  <p class="sub">{T("A free score for every server in the official MCP Registry, built from 12 public checks anyone can verify. See what passed, what to fix, and add the badge to your README.", "为官方 MCP Registry 中的每个服务器免费评分，依据 12 项任何人都能核验的公开检查。看看哪些已通过、还能改进什么，再把徽章贴到 README。")}</p>
  <form class="search" role="search" onsubmit="return false"><input id="q" type="search" autocomplete="off" placeholder="io.github.you/your-server" aria-label="Search MCP servers"><span id="qs" class="muted"></span></form>
  <ul id="results" class="results"></ul>
  <div class="examples">{ex}</div>
</section>
<section id="agent" class="agent"><div><div class="eyebrow" aria-hidden="true">Agent</div><h2>{T("Send this to your agent", "发给你的智能体")}</h2><p class="lead">{T("Paste it into your agent's chat. It will check any MCP server before installing it.", "粘贴到智能体的对话框，它会在安装 MCP 服务器前先查一查。")}</p></div>
<div class="prompt"><div class="bar"><b>prompt</b><button class="copy" type="button" data-copy-lang="agent-prompt">{T("Copy", "复制")}</button></div><blockquote id="agent-prompt-en" lang="en">{escape(AGENT_PROMPT_EN)}</blockquote><blockquote id="agent-prompt-zh-CN" lang="zh-CN">{escape(AGENT_PROMPT_ZH)}</blockquote></div></section>
<section id="how"><div class="eyebrow" aria-hidden="true">01</div><h2>{T("How scoring works", "评分规则")}</h2>
<div class="grid3">
<div class="card"><h3>{T("Public and verifiable", "公开、可核验")}</h3><p>{T("Every point comes from a check anyone can repeat: the MCP Registry entry, the repository, and the npm, PyPI or GHCR package. Each check links to its evidence.", "每一分都来自任何人都能复核的检查：MCP Registry 条目、源码仓库、npm/PyPI/GHCR 包。每项检查都附证据链接。")}</p></div>
<div class="card"><h3>{T("Fair to every kind of server", "对各类服务器一视同仁")}</h3><p>{T("Hosted and closed-source servers can reach 100. Checks that do not apply are removed from the total. Stars, downloads and brand size do not add points.", "远程服务和闭源服务同样可以拿到 100 分。不适用的检查从总分中剔除。Stars、下载量、品牌大小都不加分。")}</p></div>
<div class="card"><h3>{T("Easy to improve", "容易提高")}</h3><p>{T("Each page lists what to add and how many points it is worth. The fastest way to raise the score is to make the project clearer for its users.", "每个页面都列出该补什么、能加几分。提高分数最快的办法，就是让项目对用户更清楚。")}</p></div>
</div>
<table class="rules"><thead><tr><th>{T("Group", "维度")}</th><th>{T("Check", "检查项")}</th><th>{T("Points", "分值")}</th></tr></thead><tbody>{rules}</tbody></table>
<ul class="fine">
<li>{T("Score = points verified ÷ points of applicable checks × 100. Checks still running earn nothing yet and are shown as pending.", "分数 = 已核实的分值 ÷ 适用检查的总分值 × 100。尚未完成的检查暂不计分，并标为待检查。")}</li>
<li>{T("A number is published once at least 80% of the applicable points have been checked.", "已完成检查的分值达到适用总分值的 80% 后才公布分数。")}</li>
<li>{T("Ownership counts only evidence tied to this exact Registry entry: the GitHub namespace owns the repository, the repository declares the Registry name (server.json, package.json mcpName or mcp-name), or a hosted endpoint is served from the namespace domain.", "归属只认与该 Registry 条目直接对应的证据：GitHub 命名空间拥有该仓库；仓库中声明了该 Registry 名称（server.json、package.json 的 mcpName 或 mcp-name）；或远程服务地址位于命名空间域名下。")}</li>
<li>{T("Maintenance: an update within 6 months earns 10 points, 12 months 7, 24 months 4, older 2.", "维护：6 个月内有更新得 10 分，12 个月内 7 分，24 个月内 4 分，更早 2 分。")}</li>
<li>{T("The scan reads public metadata only. It never installs packages or calls remote MCP endpoints.", "扫描只读取公开元数据，不安装任何包，也不调用远程 MCP 端点。")}</li>
<li>{T("Claiming a page and paying for any Synthfide service never change a score, an order or exposure.", "认领页面、购买任何 Synthfide 服务都不会改变分数、排序或曝光。")}</li>
</ul>
</section>
<section id="claim"><div class="eyebrow" aria-hidden="true">02</div><h2>{T("Claim your server", "认领你的服务器")}</h2>
<p class="lead">{T("Add one file to the repository listed in your Registry entry, or ask your coding agent to do it with the prompt on your server's page. The next daily scan verifies it.", "在 Registry 条目所列的仓库里添加一个文件，或用服务器页面上的提示让你的编程智能体来做。下一次每日扫描会自动核验。")}</p>
<pre class="codeblk" id="claimfile">// .github/synthfide.json
{{ "servers": ["io.github.you/your-server"] }}</pre>
<ul class="fine">
<li>{T("Only the repository in the official Registry entry counts. Forks and repositories found only in package metadata cannot claim. Hosted servers under a domain namespace can use https://your-domain/.well-known/synthfide.json.", "只认官方 Registry 条目中的仓库，fork 和只在包信息里出现的仓库不能认领。域名命名空间下的远程服务可以用 https://你的域名/.well-known/synthfide.json。")}</li>
<li>{T("A claim is bound to the repository and owner ids: a rename keeps it, a transfer pauses it. It is re-checked daily and ends after the file has been missing in two scans.", "认领绑定仓库和所有者的固定 ID：改名不受影响，转移给别人会暂停。每天复查，文件连续两次扫描缺失后认领结束。")}</li>
<li>{T("Early Claim: the first 500 owners to claim get a small label on one of their servers. Claiming more servers adds nothing.", "早期认领：前 500 个完成认领的所有者，在其中一个服务器页面上获得一个小标识。认领更多服务器不会增加任何东西。")}</li>
</ul>
</section>'''
    return page("MCP Transparency Score · Synthfide", "A free, public score for every MCP server in the official MCP Registry, built from 12 verifiable checks. Add the badge to your README.", body, root, SITE + "/mcp/")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main(reg_path, sig_path, out, only_scanned, ledger_path=None):
    ledger = json.load(open(ledger_path)) if ledger_path and os.path.exists(ledger_path) else {}
    reg = json.load(open(reg_path))
    sig = json.load(open(sig_path)) if os.path.exists(sig_path) else {}
    results = []
    for e in reg:
        n = e["server"]["name"]
        if only_scanned and n not in sig:
            continue
        r = S.evaluate(e, sig.get(n))
        c = ledger.get(n)
        if C.shown(c):
            r["claim"], r["claim_evidence"], r["claimed_since"] = True, c.get("evidence"), c["first_verified"][:10]
        r["early_claim"] = bool(C.shown(c) and c.get("early"))
        results.append(r)
    m = os.path.join(out, "mcp")
    for r in results:
        n = r["name"]
        depth = 3 + n.count("/")  # mcp/s/<name...>/index.html
        root = "../" * depth
        write(os.path.join(m, "s", n, "index.html"), server_page(r, root))
        write(os.path.join(m, "api", n + ".json"), json.dumps(r, ensure_ascii=False, separators=(",", ":")))
        write(os.path.join(m, "badge", n + ".svg"), B.score_badge(r))
    idx = [[r["name"], r["title"] or "", r["score"], r["passed"], r["total"]] for r in results]
    write(os.path.join(m, "api", "index.json"), json.dumps({"fields": ["name", "title", "score", "passed", "total"], "servers": idx}, ensure_ascii=False, separators=(",", ":")))
    write(os.path.join(m, "index.html"), index_page(results, "../", len(reg)))
    shutil.copy(os.path.join(HERE, "static", "mcp.css"), os.path.join(m, "mcp.css"))
    write(os.path.join(m, "mcp.js"), js_labels() + open(os.path.join(HERE, "static", "mcp.js"), encoding="utf-8").read())
    print("built", len(results), "servers")


if __name__ == "__main__":
    a = sys.argv
    main(a[1], a[2], a[3], "--only-scanned" in a, a[a.index("--claims") + 1] if "--claims" in a else None)
