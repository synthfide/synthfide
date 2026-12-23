"""Every tool page on the site, in the order people look for them: each footer links all of them,
so any tool is at most one step from any page (tests/test_site_rules.py checks it)."""
from datetime import datetime, timedelta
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
VERIFY = ("agents/verify/", "Verify an agent with your website (for developers)", "用网站证明智能体（开发者用）")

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
    """The home page's way to an ID. The line about the Explorer plan goes away by itself on its last day."""
    if not plan["opened"]:
        return ""
    until = (datetime.fromisoformat(plan["opened"] + "T00:00:00+08:00") + timedelta(days=plan["days"])).isoformat()
    return (f'<div id="getid"><img src="{root}assets/get-id.webp" alt="" width="230" height="148" decoding="async" fetchpriority="low"><div><h2>{tr("Get an ID for your agent", "给你的智能体领一个编号")}</h2>'
            f'<p data-until="{until}">{tr(f"Get it within {plan['days']} days of opening and you are an Explorer. The badge is yours for good.", f"开放后 {plan['days']} 天内领取，就是探奇用户，徽记永久保留。")}</p></div>'
            f'<a href="{ID_SITE}explorer">{tr("Take a look", "去看看")}</a></div>'
            '<script>(function(){var p=document.querySelector("#getid p");if(Date.now()>=Date.parse(p.dataset.until))p.remove()})()</script>')


def get_id_line(tr, plan=PLAN):
    """One line on the page about checking agents, for people who have one of their own."""
    return f'<p class="muted">{tr("Want others to be able to check you?", "想让别人也能查到你？")} <a href="{ID_SITE}explorer">{tr("Get your own ID", "领一个自己的编号")} ›</a></p>' if plan["opened"] else ""


def no_website(root, tr, plan=PLAN):
    """The first thing on the page for website owners: anyone without a website is sent to get an ID instead."""
    return (f'<a class="noweb" href="{ID_SITE}explorer"><img src="{root}assets/get-id-fox.webp" alt="" width="150" height="96" decoding="async">'
            f'<b>{tr("No website?", "没有网站？")}</b><i>{tr("Get an ID", "去领一个编号")}</i></a>') if plan["opened"] else ""
