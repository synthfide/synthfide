"""Build both home pages. Pass --agents PATH to use a specific agents/api/index.json.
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

# The spaces open with this binding on id.synthfide.com, and the home page tells of them from then on. / 空间开放后首页才介绍。
SPACE = bool(re.search(r'^service = "synthfide-rooms"', (ROOT / "mcp-server/owner/wrangler.toml").read_text(encoding="utf-8"), re.M))


def footer(r, tr):
    links = {path: tr(en, zh) for path, en, zh in TOOLS}

    def link(path, label=None, old=''):
        href = path if path.startswith('https://') else r + path
        attr = f' id="{old}"' if old else ''
        return f'<a href="{href}"{attr}>{label or links[path]}</a>'

    groups = [
        (tr("Look up", "查询"), [link("mcp/"), link("agents/"), link("mcp/report/"), link("mcp/improved/")]),
        (tr("Help", "使用帮助"), [link("mcp/use/"), link("mcp/use/#install", tr("Install Synthfide", "安装 Synthfide"), "add"),
                              link("mcp/#how", tr("Scoring rules", "评分规则") + " v" + RULES_VERSION, "score"),
                              link("mcp/#tiers", tr("Six tiers", "六个等级"), "tiers"), link("agents/#how", tr("Agent checks", "智能体检查规则"))]),
        (tr("For owners", "项目方"), [link("mcp/early/"), link("mcp/#claim", tr("Claim a tool", "认领工具")),
                                  link("agents/verify/"), link("mcp/#developers", tr("Get started", "开始使用"), "developers"),
                                  link("mcp/#prepare", tr("Prepare your tool", "工具准备指令"), "agent")]),
        (tr("About", "关于"), [link("https://github.com/synthfide/synthfide", "GitHub"),
                             link("https://x.com/synthfide", "X (@synthfide)"),
                             link("https://glama.ai/mcp/connectors/io.github.synthfide/synthfide-mcp", "Glama"),
                             link("mcp/archive/", tr("Signed daily records", "每日签名记录")),
                             link(tr("privacy/", "privacy/?lang=zh-CN"), tr("Privacy", "隐私")),
                             link(tr("terms/", "terms/?lang=zh-CN"), tr("Terms", "条款")),
                             f'<button type="button" class="fblink" data-fb-open>{tr("Feedback", "反馈")}</button>']),
    ]
    return ''.join(f'<div><b>{title}</b>{"".join(items)}</div>' for title, items in groups)


HOW_CARDS = (
    (("Public evidence only", "只看公开证据"),
     ("Every check links to the public record behind it: the MCP Registry, the source repository, the package registry or the service's own site.",
      "每一项检查都链接到背后的公开记录：MCP Registry、源码仓库、包管理平台或服务自己的网站。")),
    (("Fair to every project", "对每个项目都公平"),
     ("Stars, downloads and brand size never add points. Closed-source hosted servers have their own checks and can earn full marks.",
      "stars、下载量和品牌大小一律不加分。闭源托管服务有自己的一套检查，同样可以拿满分。")),
    (("A number only with enough evidence", "证据够了才出分"),
     ("A score is published once the completed checks cover 80% of the applicable points. Checks that do not apply are left out of the total.",
      "已完成的检查覆盖适用总分的 80% 后才公布分数。不适用的检查不计入总分。")),
    (("A clear path to improve", "清楚的提升路径"),
     ("Each page lists the missing items and the points each one adds, with the tier medal once the server is scored, and a score card to share where one has been made.",
      "每个页面列出缺少的项目和每项能加多少分，已出分的服务器还附上等级奖章，已生成分数卡的可直接分享。")),
)


def how_cards(r, tr):
    """How the score works, in four plain points, with the full rules and the ecosystem report one tap away."""
    cards = "".join(f'<div><h3>{tr(*h)}</h3><p>{tr(*b)}</p></div>' for h, b in HOW_CARDS)
    stats = "".join(f'<span><b>{n}</b>{tr(*t)}</span>' for n, t in ((tr("Public", "公开"), ("evidence only", "证据")), ("12", ("checks", "项检查")), ("6", ("tiers", "个等级"))))
    return (f'<section id="how"><h2>{tr("Trust starts with openness", "信任从公开开始")}</h2>'
            f'<div class="stats">{stats}</div><div class="howcards">{cards}</div>'
            f'<p class="howlinks"><a href="{r}mcp/#how">{tr("See the full scoring rules", "查看完整评分规则")} v{RULES_VERSION} ›</a>'
            f'<a href="{r}mcp/report/">{tr("Read the MCP Ecosystem Transparency Report", "阅读 MCP 生态透明度报告")} →</a></p></section>')


TIER_RANGES = (("diamond", ("100 for 30 days", "连续 30 天满分")), ("platinum", "98–100"), ("gold", "90–97"),
               ("silver", "80–89"), ("bronze", "60–79"), ("starter", "0–59"))


def tier_row(r, tr):
    """The six medals on the home page, each linked to the full tier rules."""
    tiles = "".join(f'<a href="{r}mcp/#tiers"><img src="{r}mcp/medals/{k}.webp" alt="" width="84" height="60" loading="lazy">'
                    f'<b>{tr(*TIER_NAME[k])}</b><span>{tr(*span) if isinstance(span, tuple) else span}</span></a>'
                    for k, span in TIER_RANGES)
    return (f'<section id="medals"><h2>{tr("Six tiers", "六个等级")}</h2>'
            f'<p>{tr("Every scored MCP server gets a tier and a medal.", "每个已出分的 MCP 工具都有等级和勋章。")}</p>'
            f'<div class="tierrow">{tiles}</div></section>')


SAME_AS = ['https://github.com/synthfide/synthfide', 'https://x.com/synthfide', 'https://www.npmjs.com/package/synthfide-mcp']


def ld_json(t, canon, lang):
    """Who the site is, for search engines: the organization (one id on both languages, with its other official
    profiles) and this language's site. '<' is escaped so no text can close the script element."""
    org = 'https://synthfide.com/#org'
    data = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'Organization', '@id': org, 'name': 'Synthfide', 'url': 'https://synthfide.com/',
         'logo': 'https://synthfide.com/assets/apple-touch-icon.png', 'sameAs': SAME_AS},
        {'@type': 'WebSite', '@id': canon + '#site', 'name': 'Synthfide', 'url': canon, 'inLanguage': lang,
         'description': html.unescape(t['desc']), 'publisher': {'@id': org}}]}
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')


def page(k, agent):
    en = k == 'en'
    def tr(e, z):
        return e if en else z

    lang = k
    r = tr('./', '../')
    t = dict(lang=tr('en', 'zh-CN'), locale=tr('en_US', 'zh_CN'), home=tr('Synthfide home', 'Synthfide 首页'),
             title=tr("Synthfide · Trust between AI agents", "Synthfide · 让智能体放心合作"),
             desc=tr("Synthfide helps AI agents tell, fast, if they can work together: who the other side is, who stands behind it, and how open it is, from public, verifiable information only. Free to check.",
                     "Synthfide 让智能体之间快速分清能不能合作：对方是谁、谁站在它背后、有多透明，全部基于公开、可核验的信息，免费查询。"),
             menu=tr("Menu", "菜单"))
    mission = tr("Agent trust network", "智能体信任网络")
    title = tr("Let every AI agent work together with confidence.", '<span class="nw">让全球的智能体</span><span class="nw">都能够放心合作</span>')
    sub = tr("Before working together, see who the other side is, who stands behind it, and how open it is. All from public, verifiable information. Free.",
             "合作之前，先看清对方是谁、谁站在它背后、有多透明。全部来自公开、可核验的信息，免费。")
    labels = tr("Tools", "工具"), tr("AI agents", "智能体")
    who = tr("Use a card address to check who sent an agent", "用名片地址查谁派它来的")
    columns = [
        (labels[0], "mcp/", tr("Browse all tools", "浏览所有工具"), [
            tr("Transparency Score and supporting evidence", "透明度分及评分依据"),
            tr("Who maintains it and what it makes public", "谁在维护，公开了哪些信息"),
            tr("What it reads and writes, and which account details it asks for", "会读写哪些内容，需要你提供哪些账号信息"),
            tr("Public issue records for listed versions", "已知版本的公开问题记录")]),
        (labels[1], "agents/", tr("Browse all agents", "浏览所有智能体"), [
            tr("Operator named on the agent card", "名片上写明的运营方"),
            tr("Evidence linking the card to its domain", "名片与域名的关联证据"),
            tr("Websites that publicly name it as their agent", "哪些网站公开声明派了它"),
            tr("Recent changes", "最近有哪些变化")]),
    ]
    info = ''.join(f'<div><h3>{label}</h3><ul>{"".join(f"<li>{line}</li>" for line in lines)}</ul>'
                   f'<a href="{r}{url}">{link} →</a></div>' for label, url, link, lines in columns)
    nav = nav_links(r, tr, home="./")
    fbph, fbsend, fbno, fberr, fblead = (json.dumps(tr(e, z), ensure_ascii=False) for e, z in [
        ("What could be better?", "哪里不好用？还想要什么？"), ("Send", "发送"), ("Cancel", "取消"),
        ("Not sent. Please try again in a minute.", "没有发出，请过一分钟再试。"),
        ("We'd genuinely love to hear from you. One sentence is enough, and we read feedback every day.", "我们真心想听听你的想法。一句话就够，我们每天都会看。")])
    langsw = (f'<a href="./" hreflang="en" lang="en" aria-current="true">EN</a><a href="./zh/" hreflang="zh-CN" lang="zh-CN">中文</a>' if en
              else f'<a href="../" hreflang="en" lang="en">EN</a><a href="./" hreflang="zh-CN" lang="zh-CN" aria-current="true">中文</a>')
    canon = 'https://synthfide.com/' + ('' if en else 'zh/')
    return f'''<!DOCTYPE html>
<html lang="{t['lang']}">
<head>
<meta charset="utf-8">
<script data-flag="js">document.documentElement.classList.add("js")</script>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t['title']}</title>
<meta name="description" content="{t['desc']}">
<link rel="canonical" href="{canon}">
<link rel="alternate" hreflang="en" href="https://synthfide.com/">
<link rel="alternate" hreflang="zh-CN" href="https://synthfide.com/zh/">
<link rel="alternate" hreflang="x-default" href="https://synthfide.com/">
<link rel="alternate" type="text/plain" href="{r}llms.txt" title="llms.txt">
<link rel="preload" href="{r}assets/fonts/Geist-Variable.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{r}assets/site.css">
<meta name="theme-color" content="#F6F9FF">
<link rel="icon" sizes="16x16 24x24 32x32 48x48" href="{r}assets/favicon.ico">
<link rel="apple-touch-icon" href="{r}assets/apple-touch-icon.png">
<meta property="og:title" content="{t['title']}">
<meta property="og:description" content="{t['desc']}">
<meta property="og:image" content="https://synthfide.com/assets/og-image.png">
<meta property="og:url" content="{canon}">
<meta property="og:locale" content="{t['locale']}">
<meta name="twitter:site" content="@synthfide">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="https://synthfide.com/assets/og-image.png">
<script type="application/ld+json">{ld_json(t, canon, t['lang'])}</script>
</head>
<body>
<div class="sky" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
<div class="wrap">
<header><a class="logo" href="./" aria-label="{t['home']}"><img class="mark" src="{r}assets/logo.webp" alt="" width="36" height="36"><span class="word">synthfide</span></a><div class="right"><button class="menu" type="button" aria-expanded="false" aria-controls="mainnav">{t['menu']}</button><nav id="mainnav" aria-label="{tr("Main", "主导航")}">{nav}</nav><div class="lang" role="group" aria-label="{tr("Language", "语言")}">{langsw}</div>{sign_in(tr)}</div></header>
<main id="main" class="home">
<section id="lookup">
  <p class="mission">{mission}</p>
  <h1>{title}</h1>
  <p class="sub">{sub}</p>
  {search_box(r, tr, agent)}
  <p class="free">{tr("Free to check · No sign-up · See the evidence", "免费查询 · 无需注册 · 证据可查")}</p>
  <a id="early" href="{r}mcp/early/" data-live="{tr('Run a tool? Early Claim is limited to {limit} places. {left} left →', '你是工具的项目方？早期认领限 {limit} 席，还剩 {left} 席 →')}" data-full="{tr('Early Claim is full. You can still claim your tool →', '早期认领已满，仍可认领你的工具 →')}">{tr("See Early Claim eligibility and list →", "查看早期认领资格与名单 →")}</a>{get_id(r, tr)}
</section>
{space_card(r, tr, SPACE)}<section id="daily">
  <h2>{tr("Let your AI check", "让AI去查")}</h2>
  {daily_card(tr, t['lang'])}
  <a href="{r}mcp/use/#install">{tr("Add Synthfide to your AI", "把 Synthfide 装进你的 AI")} →</a>
</section>
{how_cards(r, tr)}
{tier_row(r, tr)}
<section id="coverage">
  <h2>{tr("What you can see before working together", "合作前能看清什么")}</h2>
  <div class="coverage">{info}</div>
  <p>{tr("Results come from public, verifiable information: a reference before you work together, not an endorsement or guarantee.", "结果来自公开、可核验的信息，是合作前的参考，不是背书或保证。")}</p>
  <a href="{r}agents/#who">{who} →</a>
</section>
</main>
<footer class="homefoot">{footer(r, tr)}<small>© 2026 Synthfide</small></footer>
</div>
<script>
document.querySelectorAll('.lang a[hreflang]').forEach(function(a){{a.addEventListener('click',function(){{try{{localStorage.setItem('sf-lang',a.getAttribute('hreflang'))}}catch(e){{}}}})}});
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
</body>
</html>
'''

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--agents", type=Path)
    parser.add_argument("--save-examples", action="store_true")
    args = parser.parse_args()
    (args.out / "assets").mkdir(exist_ok=True, parents=True)
    (args.out / "assets/query-fields.js").write_bytes((ROOT / "mcp-server/src/query-fields.js").read_bytes())
    agent = agent_example(args.out, args.agents, args.save_examples)
    for k, path in [('en', args.out / 'index.html'), ('zh', args.out / 'zh/index.html')]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page(k, agent), encoding='utf-8', newline='\n')
