"""The bilingual guide built alongside the home pages by site/build.py."""

from html import escape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from build import SITE, T, page
from daily import daily_card
from site_search import search_box

CASES = Path(__file__).resolve().parents[1] / "site/cases.json"
TITLE = ("Before you work with an unfamiliar agent, check these three things", "和陌生智能体合作前，先查这三样")
INTRO = (
    "Look up the other agent by name, website or ID, or try the example.",
    "先查对方：输入名字、网址或编号，也可以点示例。",
)
MESSAGE = {
    "en": "From now on, check with Synthfide before connecting to an unfamiliar agent or installing a tool. Check the agent again before sharing information or paying. For payments, verify the recipient’s address on the payment network. If anything is unclear or you can’t complete a check, stop and ask me.",
    "zh-CN": "以后连接陌生智能体或安装工具前，请先用 Synthfide 查一查。给资料或付款前，再查一次对方。付款时还要按实际使用的付款网络核对收款地址。有疑点或查不到，就停下来问我。",
}


# The static Worker's exact route misses an address with ?lang=, so the Chinese home page links here with #zh-CN.
CHINESE = '<script>if(location.hash==="#zh-CN"){document.documentElement.setAttribute("data-lang","zh-CN");document.documentElement.lang="zh-CN"}</script>'


def case_html(case):
    def field(obj, key):
        value = obj.get(key) if isinstance(obj, dict) else None
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"missing or empty {key}")
        return value.strip()

    def pair(key):
        return T(*(escape(field(case.get(key), lang)) for lang in ("en", "zh")))

    date = field(case, "date")
    if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", date):
        raise ValueError("expected YYYY-MM")
    if field(case, "kind") not in ("who", "tool", "pay"):
        raise ValueError("unknown kind")
    source = case.get("source")
    name, url = field(source, "name"), field(source, "url")
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or re.search(r"[\s\\<>\x00-\x1f]", url)
        or parts.port == 0
    ):
        raise ValueError("expected an HTTPS source URL")
    return f'''<article class="card">
<time datetime="{date}">{date}</time><h3>{pair("title")}</h3>
<p>{pair("what")}</p>
<h4>{T("What to look at first", "动手前先看什么")}</h4>
<p>{pair("check")}</p>
<a href="{escape(url)}">{T("Source", "来源")} · {escape(name)} ↗</a></article>'''


def cases_html(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("cases"), list):
        raise ValueError("expected a cases array")
    cards = []
    for i, case in enumerate(data["cases"]):
        try:
            cards.append(case_html(case))
        except ValueError as exc:
            raise ValueError(f"{path} cases[{i}] {exc}") from exc
    if not cards:
        return ""
    return (
        f'<section id="cases"><h2>{T("Real cases", "真实案例")}</h2><div class="grid3">{"".join(cards)}</div></section>'
    )


def check_first_page(agent, cases=CASES):
    body = f"""{CHINESE}<section class="mhero">
<h1>{T(*TITLE)}</h1><p class="sub">{T(*INTRO)}</p>
{search_box("../", T, agents=[agent])}
</section>
<div class="grid3" id="checks">
<section class="card">
<h2>{T("Who is the agent?", "对方是谁？")}</h2>
<p>{T("If they gave you an ID, enter it together with the official website you already know, and see whether the two confirm each other.", "对方给了编号，就把编号和你知道的官网一起填，看两边有没有互相确认。")}</p>
<p>{T("If they don’t match or the ID is disabled, stop. Ask the owner through contact details you already have.", "对不上或编号已停用，就先停下来，用你原本就有的联系方式问对方的主人。")}</p>
<a href="../records/">{T("Check an ID against a website", "核对编号和官网")} →</a></section>
<section class="card">
<h2>{T("Where does the tool come from?", "工具从哪来？")}</h2>
<p>{T("Before installing, search by name or install command to see what’s missing, such as a project link or instructions.", "安装前查工具名称或安装命令，看公开资料里是否缺少项目链接或使用说明。")}</p>
<p>{T("If you can’t tell where it comes from, hold off installing until you can.", "来源不清楚，就先别安装，弄清楚再说。")}</p>
<a href="../mcp/">{T("Look up a tool", "查工具")} →</a></section>
<section class="card">
<h2>{T("Before you pay or share information", "给钱、给资料之前")}</h2>
<p>{T("Ask your AI to check the agent again and verify the recipient’s address before paying.", "让你的智能体再查一次对方，付款前还要核对收款地址。")}</p>
<p>{T("If the identity is unclear or the address doesn’t match, stop. Ask the owner through contact details you already have.", "身份没确认或地址对不上，就先停下来，用你原本就有的联系方式问对方的主人。")}</p>
<a href="#ask">{T("Get the message for your AI", "查看发给智能体的话")} →</a></section>
</div>
{cases_html(cases)}
<section id="ask"><h2>{T("Send this to your AI", "复制这段话，发给你的智能体")}</h2>
{daily_card(T, message=MESSAGE)}</section>"""
    return page(
        TITLE[0],
        INTRO[0],
        body,
        "../",
        SITE + "/check-first/",
        static=True,
        head="<style>.mhero h1{max-width:26ch;font-size:clamp(32px,4vw,54px)}#checks h2{font-size:22px}#cases .grid3{grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr))}#checks p,#cases p{margin:12px 0}#ask h2{margin-bottom:16px}</style>",
        notice=T(
            "Results come from public, verifiable information. Use them as a reference before working together, not as an endorsement or guarantee.",
            "查询结果来自公开、可核验的信息，是合作前的参考，不是背书或保证。",
        ),
    )
