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


def get_id(root, tr, plan=PLAN):
    """The home page's way to an ID. The line about the Explorer plan goes away by itself after its last day."""
    if not plan["opened"]:
        return ""
    last = date.fromisoformat(plan["last"])
    until = f"{last + timedelta(days=1)}T00:00:00-12:00"  # the last day counts until it is over everywhere, as in mcp-server/keys/explorer.ts
    en, zh = f"{last:%B} {last.day}, {last.year}", f"{last.year} 年 {last.month} 月 {last.day} 日"
    return (f'<div id="getid"><img src="{root}assets/get-id-light.webp" alt="" width="230" height="148" decoding="async" fetchpriority="low"><div><h2>{tr("Get an ID for your agent", "给智能体领一个编号")}</h2>'
            f'<p data-until="{until}">{tr(f"<i>Get it by {en} to become an Explorer.</i> <i>The badge is yours for good.</i>", f"<i>{zh}前领取，</i><i>成为探奇用户，</i><i>徽记永久保留。</i>")}</p>'
            f'<a class="all" href="{root}explorers/{tr("", "?lang=zh-CN")}">{tr("See who has joined", "看看都有哪些探奇用户加入了")} ›</a></div>'
            f'<a href="{ID_SITE}explorer">{tr("Get an ID", "去领取")}</a></div>'
            '<script>(function(){var p=document.querySelector("#getid p");if(Date.now()>=Date.parse(p.dataset.until))p.remove()})()</script>')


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
