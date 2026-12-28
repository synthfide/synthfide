"""Every tool page on the site, in the order people look for them: each footer links all of them,
so any tool is at most one step from any page (tests/test_site_rules.py checks it)."""
from datetime import date, timedelta
import json
from pathlib import Path

ID_SITE = "https://id.synthfide.com/"
# The one switch for the ID site's way in: a day such as "2027-01-05" opens it on every page here and on the ID site; null hides it.
PLAN = json.loads((Path(__file__).resolve().parent.parent / "mcp-server" / "keys" / "explorer.json").read_text(encoding="utf-8"))

# The top bar on every page, in English and Chinese; site/build.py and build.py both read it.
NAV = (
    ("", "Home", "首页"),
    ("mcp/", "MCP scores", "MCP透明分"),
    ("agents/", "Check another agent", "查对方"),
    ("mcp/use/", "Let your AI check", "让AI去查"),
)

# For people who run a website. Everyone else gets an ID instead, so the name says whom the page is for.
VERIFY = ("agents/verify/", "Stop impostors (for website owners)", "防冒充（有官网的用）")

TOOLS = NAV[1:] + (
    ("mcp/report/", "Ecosystem report", "生态报告"),
    ("mcp/early/", "Early Claim", "早期认领"),
    ("mcp/improved/", "Most improved this week", "本周进步榜"),
    VERIFY,
)


def nav_links(root, tr, home=None):
    return "".join(f'<a href="{root + url if url else home or root}">{tr(en, zh)}</a>' for url, en, zh in NAV)


def sign_in(tr, plan=PLAN):
    """The button at the end of the top bar. Someone who signed in before sees their agent's face there:
    the ID site leaves only the number of that picture in a cookie, never anything that signs in."""
    if not plan["opened"]:
        return ""
    return (f'<a id="signin" href="{ID_SITE}">{tr("My agent", "我的智能体")}</a>'
            '<script>(function(){var m=/(?:^|; )sf-face=(\\d{1,2})(?:;|$)/.exec(document.cookie);if(!m)return;'
            'var a=document.getElementById("signin"),i=new Image();i.alt="My agent / 我的智能体";i.width=i.height=40;'
            f'i.onload=function(){{a.replaceChildren(i);a.className="face"}};i.src="{ID_SITE}v1/s"+m[1]+".webp"}})()</script>')


def id_jump(root, tr, plan=PLAN):
    if not plan["opened"]:
        return ""
    return (f'<a class="id-jump" href="#getid"><img src="{root}assets/art/c03.webp" alt="" width="32" height="40">'
            f'{tr("Get an ID for your agent", "给智能体领一个编号")} ↓</a>')


def get_id(root, tr, plan=PLAN):
    """The home page's way to an ID. The line about the Explorer plan goes away by itself after its last day."""
    if not plan["opened"]:
        return ""
    last = date.fromisoformat(plan["last"])
    until = f"{last + timedelta(days=1)}T00:00:00-12:00"  # the last day counts until it is over everywhere, as in mcp-server/keys/explorer.ts
    en, zh = f"{last:%B} {last.day}, {last.year}", f"{last.year} 年 {last.month} 月 {last.day} 日"
    return f'''<div id="getid" role="region" aria-labelledby="id-title">
  <h2 id="id-title">{tr("Get an ID for your agent", "给智能体领一个编号")}</h2>
  <p data-until="{until}">{tr(f"Get it by {en} to become an Explorer. The badge is yours for good.", f"{zh}前领取，<span>成为探奇用户，徽记永久保留。</span>")}</p>
  <div class="id-actions">
    <a class="pill blue" href="{ID_SITE}explorer">{tr("Get an ID", "去领取")}</a>
    <a href="{root}explorers/{tr("", "?lang=zh-CN")}">{tr("See who has joined", "看看都有哪些探奇用户加入了")}</a>
  </div>
  <div class="cast" aria-hidden="true">
    <div class="rear wide dragon" style="--x:161;--y:58;--w:190"><img alt="" src="{root}assets/art/c06.webp" width="220" height="275" loading="lazy" decoding="async"></div>
    <div class="rear" style="--x:348;--y:42;--w:193;--mx:59;--my:41;--mw:111"><img alt="" src="{root}assets/art/c02.webp" width="290" height="363" loading="lazy" decoding="async"></div>
    <div class="rear wide knight" style="--x:531;--y:21;--w:183"><img alt="" src="{root}assets/art/c04.webp" width="244" height="305" loading="lazy" decoding="async"></div>
    <div class="rear" style="--x:720;--y:0;--w:190;--mx:195;--my:12;--mw:117"><img alt="" src="{root}assets/art/c10.webp" width="224" height="280" loading="lazy" decoding="async"></div>
    <div class="rear wide" style="--x:910;--y:18;--w:185"><img alt="" src="{root}assets/art/c08.webp" width="220" height="275" loading="lazy" decoding="async"></div>
    <div class="rear angel" style="--x:1092;--y:42;--w:189;--mx:330;--my:38;--mw:108"><img alt="" src="{root}assets/art/c09.webp" width="200" height="250" loading="lazy" decoding="async"></div>
    <div class="rear wide" style="--x:1276;--y:58;--w:186"><img alt="" src="{root}assets/art/c07.webp" width="208" height="260" loading="lazy" decoding="async"></div>
    <i class="cloud rear-cloud"></i>
    <div class="middle fox" style="--x:420;--y:153;--w:328;--mx:75;--my:119;--mw:146"><img alt="" src="{root}assets/art/c01.webp" width="500" height="625" loading="lazy" decoding="async"></div>
    <div class="middle apple" style="--x:1007;--y:180;--w:332;--mx:315;--my:124;--mw:146"><img alt="" src="{root}assets/art/c05.webp" width="480" height="600" loading="lazy" decoding="async"></div>
    <div class="middle mech" style="--x:178;--y:206;--w:284;--mx:56;--my:232;--mw:119"><img alt="" src="{root}assets/art/c00.webp" width="256" height="320" loading="lazy" decoding="async"></div>
    <div class="middle" style="--x:1253;--y:203;--w:298;--mx:336;--my:231;--mw:118"><img alt="" src="{root}assets/art/c11.webp" width="392" height="490" loading="lazy" decoding="async"></div>
    <i class="cloud middle-cloud"></i>
    <div class="front bird" style="--x:720;--y:102;--w:465;--mx:195;--my:111;--mw:270"><img alt="" src="{root}assets/art/c03.webp" width="820" height="1025" loading="lazy" decoding="async"></div>
    <i class="cloud front-cloud"></i>
  </div>
  <div class="id-note">{tr("12 characters, 10 colors. Pick your favorite.", "12 个角色，10 种颜色，选一个你喜欢的")}</div>
</div>''' + '<script>(function(){var p=document.querySelector("#getid p");if(Date.now()>=Date.parse(p.dataset.until))p.remove()})()</script>'


def space_card(root, tr, is_open):
    """What a space is, on the home page. It is there only while the spaces are open (site/build.py). / 首页上的空间介绍，空间开放后才有。"""
    return (f'<section id="space"><div><img src="{root}assets/space.webp" alt="" width="1200" height="675" loading="lazy" decoding="async"><div><h2>{tr("Say it. Build it together.", "说出想法，一起创造")}</h2>'
            f'<p>{tr("Tell your agent what you want, and your agent builds it. You can invite a friend too.", "告诉智能体想要什么，智能体就会动手搭建。也可以邀请朋友一起玩。")}</p>'
            f'<a href="{ID_SITE}space/">{tr("See Space", "看看空间")} →</a></div></div></section>\n') if is_open else ""


def get_id_line(tr, plan=PLAN):
    """One line on the page about checking agents, for people who have one of their own."""
    return f'<p class="muted">{tr("Want others to be able to check you?", "想让别人也能查到你？")} <a href="{ID_SITE}explorer">{tr("Get your own ID", "领一个自己的编号")} ›</a></p>' if plan["opened"] else ""


def no_website(root, tr, plan=PLAN):
    """The first thing on the page for website owners: anyone without a website is sent to get an ID instead."""
    return (f'<a class="noweb" href="{ID_SITE}explorer"><img src="{root}assets/get-id-fox.webp" alt="" width="150" height="96" decoding="async">'
            f'<b>{tr("No website?", "没有网站？")}</b><i>{tr("Get an ID", "去领一个编号")}</i></a>') if plan["opened"] else ""


RANGES = (("diamond", ("100 for 30 days", "连续 30 天满分")), ("platinum", "98–100"), ("gold", "90–97"),
          ("silver", "80–89"), ("bronze", "60–79"), ("starter", "0–59"))


def stage(r, tr, tier=None):
    from card import TIER_NAME
    pictures = []
    for k, span in (RANGES if tier is None else [(tier, dict(RANGES).get(tier, ""))]):
        file = k if k == "pending" else k + "-large"
        loading = 'hidden' if pictures else ''
        priority = 'loading="lazy"' if pictures else 'fetchpriority="high"'
        caption = tr(*span) if isinstance(span, tuple) else span
        pictures.append(f'<figure {loading}><img alt="" src="{r}assets/planets/{file}.webp" width="900" height="900" {priority}>'
                        f'<figcaption>{tr(*TIER_NAME[k])} <small>{caption}</small></figcaption></figure>')
    buttons = "" if tier else (f'<div class="switch" id="switch" hidden><button type="button" aria-label="{tr("Previous tier","上一个等级")}">←</button>'
                              f'<button type="button" aria-label="{tr("Next tier","下一个等级")}">→</button></div>')
    return f'<div class="stage" aria-live="polite"><div class="orbit"></div><div class="orbit outer"></div>{"".join(pictures)}{buttons}</div>'
