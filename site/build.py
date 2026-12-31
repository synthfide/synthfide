"""Build both home pages and /check-first/. Pass --agents PATH to use a specific agents/api/index.json.
Use --save-examples with it to refresh the small offline input for standalone builds.
"""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "mcp-score"))
from tools_nav import TOOLS, get_id, nav_links, sign_in, space_card
from daily import daily_card
from score import RULES_VERSION
from card import TIER_NAME
from site_search import agent_example, search_box

# The home page tells of the spaces once this says they are open. / 空间开放后首页才介绍。
SPACE = json.loads((HERE / "space.json").read_text(encoding="utf-8"))["open"]


from tools_nav import stage, RANGES, planet
from build import footer, browse_link, T, instant
from check_first import check_first_page
from build import group_summary, status_line
from daily import DAILY

SNAPSHOT = HERE / "notion.json"


def notion(out, source=None, save=False):
    path = Path(out) / "mcp/api/com.notion/mcp.json"
    data = json.loads((source or (path if path.is_file() else SNAPSHOT)).read_text(encoding="utf8"))
    if data["name"] != "com.notion/mcp":
        raise ValueError("Expected com.notion/mcp")
    row = {k: data[k] for k in ("name", "score", "tier", "passed", "status", "checked_at", "pending")}
    if save:
        SNAPSHOT.write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")
    return row


def example_image(r, file):
    # Native lazy loading can reach the example before window.load.
    src = planet(r, file)
    return (
        f'<img class="deferred" data-src="{src}" data-small="{planet(r, file, True)}" alt="" width="900" height="900">'
        f'<noscript><img src="{src}" alt="" width="900" height="900" loading="lazy"></noscript>'
    )


def tier_row(r, tr):
    tiles = "".join(
        f'<a href="{r}mcp/#tiers">{example_image(r, k + "-large")}'
        f"<b>{tr(*TIER_NAME[k])}</b><span>{tr(*span) if isinstance(span, tuple) else span}</span></a>"
        for k, span in RANGES
    )
    return (
        f'<section id="medals" class="night"><div class="inner"><div class="line"><h2>{tr("Six planetary tiers", "六个星球等级")}</h2>'
        f'<a href="{r}mcp/#how">{tr("Scoring rules", "评分规则")} v{RULES_VERSION} ↗</a></div>'
        f'<p>{tr("<b>12</b> public checks measure completeness across <b>6</b> tiers.", "<b>12</b> 项公开检查，按资料完整度划分 <b>6</b> 个等级。")} <a href="{r}mcp/report/">{tr("Ecosystem report", "生态报告")} ↗</a></p>'
        f'<div class="tierrow">{tiles}</div></div></section>'
    )


SAME_AS = [
    "https://github.com/synthfide/synthfide",
    "https://x.com/synthfide",
    "https://www.npmjs.com/package/synthfide-mcp",
]


def ld_json(t, canon, lang):
    """Who the site is, for search engines: the organization (one id on both languages, with its other official
    profiles) and this language's site. '<' is escaped so no text can close the script element."""
    org = "https://synthfide.com/#org"
    data = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Organization",
                "@id": org,
                "name": "Synthfide",
                "url": "https://synthfide.com/",
                "logo": "https://synthfide.com/assets/apple-touch-icon.png",
                "sameAs": SAME_AS,
            },
            {
                "@type": "WebSite",
                "@id": canon + "#site",
                "name": "Synthfide",
                "url": canon,
                "inLanguage": lang,
                "description": html.unescape(t["desc"]),
                "publisher": {"@id": org},
            },
        ],
    }
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


HOME_SEARCH_CSS = """
#lookup .mission{margin:0}
#lookup .tag{margin-bottom:16px}
@media(max-width:640px){#lookup .tag{margin-bottom:12px}}
.home .query input:focus-visible{outline:0} /* .query:focus-within draws the ring around the search box. */
.home .owner{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 16px;align-items:center;margin-top:16px;padding:16px 0 0;border:0;border-top:1px solid #aec8e8;font-size:14px;line-height:1.5}
.home .owner h3{font-size:19px;margin:0 0 3px}
.home .owner .pill{grid-column:2;grid-row:1 / 3;white-space:nowrap}
.home #early{margin:0;max-width:none;font-size:14px;text-align:left;gap:5px}
@media(max-width:520px){
 .home .owner{gap:6px 10px}
 .home .owner>div{grid-column:1 / -1}
 .home .owner .pill{grid-row:2;padding:0 14px;font-size:14px}
 .home #early{font-size:13px}
}
"""


def page(k, agent, demo=None):
    en = k == "en"

    def tr(e, z):
        return e if en else z

    lang = k
    r = tr("./", "../")
    t = dict(
        lang=tr("en", "zh-CN"),
        locale=tr("en_US", "zh_CN"),
        home=tr("Synthfide home", "Synthfide 首页"),
        title=tr("Synthfide · Trust between AI agents", "Synthfide · 让智能体放心合作"),
        desc=tr(
            "Synthfide helps AI agents tell, fast, if they can work together: who the other side is, who stands behind it, and how open it is, from public, verifiable information only. Free to check.",
            "Synthfide 让智能体之间快速分清能不能合作：对方是谁、谁站在它背后、有多透明，全部基于公开、可核验的信息，免费查询。",
        ),
        menu=tr("Menu", "菜单"),
    )
    mission = tr("Agent trust network", "智能体信任网络")
    title = tr(
        "Let every AI agent work together with confidence.",
        '<span class="nw">让全球的智能体</span><span class="nw">都能够放心合作</span>',
    )
    sub = tr(
        "Before working together, see who the other side is, who stands behind it, and how open it is. All from public, verifiable information. Free.",
        "合作之前，先看清对方是谁、谁站在它背后、有多透明。全部来自公开、可核验的信息，免费。",
    )
    labels = tr("Tools", "工具"), tr("AI agents", "智能体")
    who = tr("Use a card address to check who sent an agent", "用名片地址查谁派它来的")
    columns = [
        (
            labels[0],
            "mcp/",
            tr("Browse all tools", "浏览所有工具"),
            [
                tr("Transparency Score and supporting evidence", "透明度分及评分依据"),
                tr("Who maintains it and what it makes public", "谁在维护，公开了哪些信息"),
                tr(
                    "What it reads and writes, and which account details it asks for",
                    "会读写哪些内容，需要你提供哪些账号信息",
                ),
                tr("Public issue records for listed versions", "已知版本的公开问题记录"),
            ],
        ),
        (
            labels[1],
            "agents/",
            tr("Browse all agents", "浏览所有智能体"),
            [
                tr("Operator named on the agent card", "名片上写明的运营方"),
                tr("Evidence linking the card to its domain", "名片与域名的关联证据"),
                tr("Websites that publicly name it as their agent", "哪些网站公开声明派了它"),
                tr("Recent changes", "最近有哪些变化"),
            ],
        ),
    ]
    demo = demo or notion(ROOT, SNAPSHOT)
    url = r + "mcp/s/com.notion/mcp/"
    tier = demo["tier"] or "pending"
    file = tier if tier == "pending" else tier + "-large"
    span = dict(RANGES).get(tier, "")
    bars = group_summary(demo, tr, url)
    intro = html.escape(DAILY[t["lang"]].splitlines()[0])
    prompt = (
        daily_card(tr, t["lang"])
        .replace(
            "</button></div>", f"</button></div><details><summary>{tr('Full instructions', '展开完整指令')}</summary>"
        )
        .replace("</details></div>", "</details></details></div>")
    )
    nav = nav_links(r, tr, home="./")
    fbph, fbsend, fbno, fberr, fblead = (
        json.dumps(tr(e, z), ensure_ascii=False)
        for e, z in [
            ("What could be better?", "哪里不好用？还想要什么？"),
            ("Send", "发送"),
            ("Cancel", "取消"),
            ("Not sent. Please try again in a minute.", "没有发出，请过一分钟再试。"),
            (
                "We'd genuinely love to hear from you. One sentence is enough, and we read feedback every day.",
                "我们真心想听听你的想法。一句话就够，我们每天都会看。",
            ),
        ]
    )
    langsw = (
        f'<a href="./" hreflang="en" lang="en" aria-current="true">EN</a><a href="./zh/" hreflang="zh-CN" lang="zh-CN">中文</a>'
        if en
        else f'<a href="../" hreflang="en" lang="en">EN</a><a href="./" hreflang="zh-CN" lang="zh-CN" aria-current="true">中文</a>'
    )
    canon = "https://synthfide.com/" + ("" if en else "zh/")
    return f'''<!DOCTYPE html>
<html lang="{t["lang"]}">
<head>
<meta charset="utf-8">
<script data-flag="js">document.documentElement.classList.add("js")</script>
<script data-part="home-language">
(function(){{
  // A direct visit to / or /zh/ chooses the language just as the language switch does.
  function remember(){{try{{localStorage.setItem('sf-lang',document.documentElement.lang)}}catch(e){{}}}}
  remember();
  window.addEventListener('pageshow',function(e){{if(e.persisted)remember()}});
  // Another tab may have changed the preference while this home page was open.
  function leaving(e){{if(e.target.closest('a[href]'))remember()}}
  document.addEventListener('click',leaving,true);
  document.addEventListener('auxclick',leaving,true);
}})();
</script>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t["title"]}</title>
<meta name="description" content="{t["desc"]}">
<link rel="canonical" href="{canon}">
<link rel="alternate" hreflang="en" href="https://synthfide.com/">
<link rel="alternate" hreflang="zh-CN" href="https://synthfide.com/zh/">
<link rel="alternate" hreflang="x-default" href="https://synthfide.com/">
<link rel="alternate" type="text/plain" href="{r}llms.txt" title="llms.txt">
<link rel="preload" href="{r}assets/fonts/Geist-Variable.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{r}assets/dawn.css">
<style>{HOME_SEARCH_CSS}</style>
<link rel="preload" as="image" media="(max-width: 600px)" href="{planet(r, "diamond-large", True)}" fetchpriority="high">
<link rel="preload" as="image" media="(width > 600px)" href="{planet(r, "diamond-large")}" fetchpriority="high">
<meta name="theme-color" content="#F6F9FF">
<link rel="icon" sizes="16x16 24x24 32x32 48x48" href="{r}assets/favicon.ico">
<link rel="apple-touch-icon" href="{r}assets/apple-touch-icon.png">
<meta property="og:title" content="{t["title"]}">
<meta property="og:description" content="{t["desc"]}">
<meta property="og:image" content="https://synthfide.com/assets/og-image.png">
<meta property="og:url" content="{canon}">
<meta property="og:locale" content="{t["locale"]}">
<meta name="twitter:site" content="@synthfide">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="https://synthfide.com/assets/og-image.png">
<script type="application/ld+json">{ld_json(t, canon, t["lang"])}</script>
</head>
<body>
<div class="sky" aria-hidden="true"><div class="sun"></div><div class="horizon"></div></div>
<div class="wrap">
<header><a class="logo" href="./" aria-label="{t["home"]}"><img class="mark" src="{r}assets/logo.webp" alt="" width="36" height="36"><span class="word">synthfide</span></a><div class="right"><button class="menu" type="button" aria-expanded="false" aria-controls="mainnav">{t["menu"]}</button><nav id="mainnav" aria-label="{tr("Main", "主导航")}">{nav}</nav><div class="lang" role="group" aria-label="{tr("Language", "语言")}">{langsw}</div>{sign_in(tr)}</div></header>
<script>{(HERE / "gallery.js").read_text(encoding="utf-8")}</script>
<main id="main" class="home">
<section id="lookup" class="hero">
<div class="intro"><div class="tag"><span class="mission">{mission}</span></div><h1>{title}</h1><p class="sub">{sub}</p>
{search_box(r, tr, agent, home=True)}<div class="free">{tr("Free to check · No sign-up · See the evidence", "免费查询 · 无需注册 · 证据可查")}</div>
<div class="owner" id="claim"><div><h3>{tr("Run a tool?", "你是工具的项目方？")}</h3>{tr("Claims take effect immediately and leave scores and rankings unchanged.", "认领后当场生效，不影响分数和排名。")}</div>
  <a id="early" href="{r}mcp/early/" data-live="{tr("Early Claim is limited to {limit} places. {left} left →", "早期认领限 {limit} 席，还剩 {left} 席 →")}" data-full="{tr("Early Claim is full. You can still claim your tool →", "早期认领已满，仍可认领你的工具 →")}">{tr("See Early Claim eligibility and list →", "查看早期认领资格与名单 →")}</a><a class="pill" href="{r}mcp/#claim">{tr("Claim a tool", "认领工具")} ↗</a></div>
</div>{stage(r, tr)}</section>
{get_id(r, tr)}
<section id="how"><section id="coverage"><div class="line"><h2>{tr("What does a check show?", "一次查询，能看清什么？")}</h2>
{browse_link(r, tr)}</div>
<div class="case"><a class="planet" href="{url}"><span>Notion<code>com.notion/mcp</code></span>
{example_image(r, file)}
<strong>{tr(*TIER_NAME[tier])}　{tr(*span) if isinstance(span, tuple) else span}</strong></a>
<div class="facts"><div class="total"><b>{demo["score"] if demo["score"] is not None else "—"}</b> / 100 <strong>{tr("MCP Transparency Score", "MCP 透明度分")}</strong></div>
<p>{status_line(demo, tr)}</p>{bars}
<p>{tr("Evidence checked", "证据核验于")} {html.escape((demo["checked_at"] or "")[:10])}<br>{tr("See who maintains the tool, what it can access and which issues are public.", "查看谁在维护、会读写哪些内容，以及已知版本的公开问题。")}</p>
<a class="pill" href="{url}#checks">{tr("See all 12 checks", "查看 12 项检查依据")} →</a></div></div>
<details class="more"><summary>{tr("What else can you check?", "还能查到什么？")}</summary>
<ul>{"".join(f"<li>{line}</li>" for line in columns[0][3])}</ul><a href="{r}mcp/">{tr("MCP scores", "MCP透明分")} →</a></details>
<div class="agent"><div><h3>{tr("Who sent this agent?", "查智能体，看看谁派了它")}</h3>
<a href="{r}agents/#who">{who} ↗</a><a href="{r}agents/">{columns[1][2]} ↗</a></div>
<ul>{"".join(f"<li>{line}</li>" for line in columns[1][3])}</ul></div></section></section>
{tier_row(r, tr)}
{space_card(r, tr, SPACE)}
<div class="duo"><section id="daily" class="ask"><h2>{tr("Let your AI check", "让AI去查")}</h2>
<p>{tr("Send this to an AI with internet access before installing a tool.", "复制指令，发给能上网的 AI，让它先查再装。")}
<a href="{r}check-first/{tr("", "#zh-CN")}">{tr("Three things to check first", "合作前，先查这三样")} →</a></p>
<blockquote>{intro}</blockquote>{prompt}
<a href="{r}mcp/use/#install">{tr("Add Synthfide to your AI", "把 Synthfide 装进你的 AI")} →</a></section></div>
</main>
<footer class="homefoot">{footer(r, tr, True)}<p>{tr("Results come from public, verifiable information: a reference before you work together, not an endorsement or guarantee.", "结果来自公开、可核验的信息，是合作前的参考，不是背书或保证。")}</p><small>© 2026 Synthfide</small></footer>
</div>
<script data-part="planets">
{(HERE / "planets.js").read_text(encoding="utf-8")}
</script>
<script>
(function(){{var b=document.querySelector('header .menu');if(!b)return;var h=b.closest('header');b.addEventListener('click',function(){{b.setAttribute('aria-expanded',h.classList.toggle('open'))}});
document.addEventListener('keydown',function(e){{if(e.key==='Escape'&&h.classList.contains('open')){{h.classList.remove('open');b.setAttribute('aria-expanded','false');b.focus()}}}})}})();
document.querySelectorAll('.copy').forEach(function(b){{b.addEventListener('click',function(){{
  var id=b.getAttribute('aria-controls'),steps=document.getElementById(id+'-steps');
  var t=document.getElementById(id).textContent+'\\n\\n'+steps.textContent,d=b.dataset.label||(b.dataset.label=b.textContent);
  (navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(function(){{b.textContent=b.dataset.done;setTimeout(function(){{b.textContent=d}},1800)}},function(){{
    var m=b.closest('.prompt').querySelector('textarea')||b.closest('.prompt').appendChild(document.createElement('textarea'));
    m.readOnly=true;m.value=t;m.focus();m.select();
  }});
}});}});
(function(){{
  var banner=document.getElementById('early');
  if(!banner||!window.fetch)return;
  var fallback=banner.textContent;
  function load(){{
    fetch('https://mcp.synthfide.com/early',{{cache:'no-store'}}).then(function(r){{
      if(!r.ok)throw Error();return r.json()
    }}).then(function(d){{
      if(!Number.isSafeInteger(d.limit)||d.limit<=0||!Number.isSafeInteger(d.remaining)||d.remaining<0||d.remaining>d.limit)throw Error();
      banner.textContent=d.remaining===0?banner.dataset.full:banner.dataset.live.replace('{{left}}',d.remaining).replace('{{limit}}',d.limit);
      return d.remaining===0
    }}).catch(function(){{banner.textContent=fallback}}).then(function(full){{if(!full)setTimeout(load,60000)}})
  }}
  load()
}})();
// footer "Feedback": a one-line box in place; Enter sends (never while an input method is composing).
// Cancel, Esc or the link again closes it; words already typed stay when the link is pressed
(function(){{var a=document.querySelector('[data-fb-open]');if(!a||!window.fetch)return;
a.addEventListener('click',function(){{var n=a.nextElementSibling;if(n&&n.classList.contains('fbline')){{var w=n.querySelector('input');if(w.value.trim())w.focus();else n.querySelector('.fbno').click();return}}
  var s=document.createElement('span');s.className='fbline';s.innerHTML='<span class="fblead"></span><input type="text" maxlength="2000"><button type="button"></button><button type="button" class="fbno"></button>';a.after(s);s.querySelector('.fblead').textContent={fblead};
  var i=s.querySelector('input'),b=s.querySelector('button'),no=s.querySelector('.fbno');no.textContent={fbno};no.addEventListener('click',function(){{s.remove();a.focus()}});i.placeholder={fbph};i.setAttribute('aria-label',{fbph});b.textContent={fbsend};
  function go(){{var m=i.value.trim();if(m.length<3||b.disabled)return;b.disabled=no.disabled=true;
    fetch('https://mcp.synthfide.com/feedback',{{method:'POST',keepalive:true,headers:{{'content-type':'application/json'}},body:JSON.stringify({{message:m,kind:'other',source:'web',lang:'{lang}',page:location.origin+location.pathname}})}})
    .then(function(r){{return r.json().then(function(d){{if(!r.ok)throw 0;return d}})}})
    .then(function(d){{try{{var k='sf-fb',l=JSON.parse(localStorage.getItem(k)||'[]');l.push({{ref:d.ref,kind:'other',server:null,t:Date.now()}});localStorage.setItem(k,JSON.stringify(l.slice(-20)))}}catch(e){{}}
      var o=document.createElement('span');o.className='fbok';o.textContent='✓ '+d.receipt['{lang}'];s.replaceWith(o)}},
      function(){{b.disabled=no.disabled=false;var e=s.querySelector('.fberr')||s.appendChild(document.createElement('span'));e.className='fberr';e.textContent={fberr}}})}}
  b.addEventListener('click',go);i.addEventListener('keydown',function(e){{if(e.key==='Enter'&&!e.isComposing&&e.keyCode!==229){{e.preventDefault();go()}}if(e.key==='Escape'&&!e.isComposing)no.click()}});i.focus()}})}})();
</script>
<script data-part="anchors">
(function(){{
  function redirect(){{
    if(!/^#(add|score|tiers|developers|agent)$/.test(location.hash))return;
    var link=document.getElementById(location.hash.slice(1));
    if(link)location.replace(link.href)
  }}
  window.addEventListener('hashchange',redirect);redirect()
}})();
</script>
{instant(r, home=True)}
</body>
</html>
'''


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--notion", type=Path)
    parser.add_argument("--agents", type=Path)
    parser.add_argument("--save-examples", action="store_true")
    args = parser.parse_args()
    (args.out / "assets").mkdir(exist_ok=True, parents=True)
    (args.out / "assets/query-fields.js").write_bytes((ROOT / "mcp-server/src/query-fields.js").read_bytes())
    agent = agent_example(args.out, args.agents, args.save_examples)
    guide = check_first_page(agent)
    demo = notion(args.out, args.notion, args.save_examples)
    for path, content in [
        (args.out / "index.html", page("en", agent, demo)),
        (args.out / "zh/index.html", page("zh", agent, demo)),
        (args.out / "check-first/index.html", guide),
    ]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")

    if args.out.resolve() == ROOT:
        # These two standalone documents share only the footer with generated pages.
        for path in (ROOT / "records/index.html", ROOT / "mcp-score/archive.html"):
            before, rest = path.read_text(encoding="utf-8").split('<footer class="mfoot">')
            after = rest[rest.index("<p>") :]
            after = re.sub(r'<script [^>]*src="/assets/instant\.[^>]*></script>\n', "", after)
            after = after.replace("</body>", instant("/") + "\n</body>")
            path.write_text(before + '<footer class="mfoot">' + footer("/", T) + after, encoding="utf-8", newline="\n")
