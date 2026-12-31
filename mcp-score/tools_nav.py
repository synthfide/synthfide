"""Every tool page on the site, in the order people look for them: each footer links all of them,
so any tool is at most one step from any page (tests/test_site_rules.py checks it)."""
from datetime import date, timedelta
import hashlib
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


# Keep the original nodes so the button still follows language changes after expiry.
# Only a visible picture needs the fallback timer. Hidden tabs refresh when restored.
FACE_SCRIPT = "".join(line.strip() for line in r"""
(function(){
  var a=document.getElementById("signin");
  if(!a)return;
  var label=Array.from(a.childNodes),current=null,timer;
  function read(){
    try{var m=/(?:^|;\s*)sf-face-now=(\d{1,2})(?:;|$)/.exec(document.cookie);return m?m[1]:null;}
    catch(e){return null;}
  }
  function refresh(){
    clearTimeout(timer);
    var n=read();
    if(n!==null&&!document.hidden)timer=setTimeout(refresh,1000);
    if(n===current)return;
    current=n;
    a.classList.remove("face");
    a.replaceChildren.apply(a,label);
    if(n===null)return;
    var i=new Image();
    i.alt="My agent / 我的智能体";i.width=i.height=40;
    i.onload=function(){
      if(n!==current||n!==read())return;
      a.replaceChildren(i);a.classList.add("face");
    };
    i.src="https://id.synthfide.com/v1/s"+n+".webp";
  }
  document.addEventListener("visibilitychange",refresh);
  window.addEventListener("pageshow",refresh);
  window.addEventListener("focus",refresh);
  try{if(window.cookieStore)window.cookieStore.addEventListener("change",refresh);}catch(e){}
  refresh();
})();
""".splitlines())


def sign_in(tr, plan=PLAN):
    """Show the agent only while the short-lived display cookie exists."""
    if not plan["opened"]:
        return ""
    return (f'<a id="signin" href="{ID_SITE}">{tr("My agent", "我的智能体")}</a>'
            f'<script>{FACE_SCRIPT}</script>')


def id_jump(root, tr, plan=PLAN):
    if not plan["opened"]:
        return ""
    return (f'<a class="id-jump" href="#getid">'
            f'{tr("Get an ID for your agent", "给智能体领一个编号")} ↓</a>')


def image_url(path):
    data = (Path(__file__).resolve().parents[1] / "assets" / path).read_bytes()
    return f"assets/{path}?v={hashlib.sha256(data).hexdigest()[:10]}"


def planet(r, file, small=False):
    suffix = "-sm" if small and file != "pending" else ""
    return r + image_url(f"planets/{file}{suffix}.webp")


def get_id(root, tr, plan=PLAN):
    """The home page's way to an ID. The line about the Explorer plan goes away by itself after its last day."""
    if not plan["opened"]:
        return ""
    last = date.fromisoformat(plan["last"])
    until = f"{last + timedelta(days=1)}T00:00:00-12:00"  # the last day counts until it is over everywhere, as in mcp-server/keys/explorer.ts
    en, zh = f"{last:%B} {last.day}, {last.year}", f"{last.year} 年 {last.month} 月 {last.day} 日"
    scenes = (
        (0, "#ffcf75", 49), (1, "#ffc690", 50), (6, "#ffaedb", 47), (5, "#69ffec", 38),
        (2, "#72efff", 27), (3, "#cbff72", 51), (4, "#dab0ff", 57), (0, "#ffe396", 55),
        (7, "#ffc8eb", 45), (4, "#ffe778", 35), (6, "#a9dfff", 55), (7, "#ffbade", 58),
    )

    def art(name, small=False):
        return "/" + image_url("art/" + name + ("-sm" if small else "") + ".webp")

    def layer(i, bg, small=False):
        suffix = "-sm" if small else ""
        return (f"--hero{suffix}:url({art(f'lead{i}', small)});"
                f"--scene{suffix}:url({art(f'b{bg}', small)})")

    script = (Path(__file__).resolve().parents[1] / "site/portraits.js").read_text(encoding="utf-8")
    buttons = "".join(
        f'<button type="button" aria-label="{tr("Character", "角色")} {i+1}" aria-pressed="{str(i == 3).lower()}" '
        f'data-hero="{art("lead"+str(i))}" data-scene="{art("b"+str(bg))}" '
        f'data-hero-sm="{art("lead"+str(i), True)}" data-scene-sm="{art("b"+str(bg), True)}" data-accent="{accent}" '
        f'data-horizon="{horizon}%" style="--pos:{100*i/11:.6f}%"></button>'
        for i, (bg, accent, horizon) in enumerate(scenes))
    return f'''<div id="getid" class="theatre" role="region" aria-labelledby="id-title">
  <div class="id-art" aria-hidden="true">
    <div class="take" data-id="3" style="{layer(3, 5)};{layer(3, 5, True)};--accent:#69ffec">
      <div class="world"></div><div class="herofig"><div></div></div><div class="glints"></div>
    </div>
  </div>
  <div class="id-copy">
  <h2 id="id-title" aria-label="{tr("Get an ID for your agent", "给智能体领一个编号")}">{tr("Get an ID for your agent", "给智能体<br>领一个编号")}</h2>
  <p data-until="{until}">{tr(f"Get it by {en} to become an Explorer. The badge is yours for good.", f"{zh}前领取，<span>成为探奇用户，徽记永久保留。</span>")}</p>
  <div class="id-actions">
    <a class="pill blue" href="{ID_SITE}explorer">{tr("Get an ID", "去领取")}</a>
    <a href="{root}explorers/{tr("", "?lang=zh-CN")}">{tr("See who has joined", "看看都有哪些探奇用户加入了")}</a>
  </div>
  </div>
  <div class="id-dock">
    <div id="id-hint">{tr("12 characters, 10 colors. Pick the one you like.", "12 个角色，10 种颜色，选一个你喜欢的")}</div>
    <div class="portraits" hidden role="group" aria-labelledby="id-hint">{buttons}</div>
  </div>
  <script data-part="portraits">{script}</script>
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
        src = planet(r, file) if tier is None else f"{r}assets/planets/{file}.webp"
        img = f'<img alt="" src="{src}" width="900" height="900" {priority}>'
        if tier is None:
            img = f'<picture><source media="(max-width: 600px)" srcset="{planet(r, file, True)}">{img}</picture>'
        pictures.append(f'<figure {loading}>{img}'
                        f'<figcaption>{tr(*TIER_NAME[k])} <small>{caption}</small></figcaption></figure>')
    buttons = "" if tier else (f'<div class="switch" id="switch" hidden><button type="button" aria-label="{tr("Previous tier","上一个等级")}">←</button>'
                              f'<button type="button" aria-label="{tr("Next tier","下一个等级")}">→</button></div>')
    return f'<div class="stage" aria-live="polite"><div class="orbit"></div><div class="orbit outer"></div>{"".join(pictures)}{buttons}</div>'
