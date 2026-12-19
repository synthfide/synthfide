# Builds index.html and zh/index.html from one source so EN and ZH never drift.
# 用同一份源文件生成中英文首页，避免两边不一致。用法：python3 site/build.py
import html, json, os, sys, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__))
mark = open(os.path.join(HERE,'parts/mark.svg')).read()
big = open(os.path.join(HERE,'parts/big.svg')).read()
foot = open(os.path.join(HERE,'parts/foot.svg')).read()
sys.path.insert(0, os.path.join(HERE, '..', 'mcp-score'))
from tools_nav import TOOLS, NAV  # every tool page, linked from every footer; the top bar
from install import SELF_LINKS, more_steps, WB_STEP, QW_STEP  # the same links and steps as the server pages


def tools(lang, r):
    zh = lang.startswith('zh')
    return '<p class="tools">' + ' · '.join(f'<a href="{r}{u}">{z if zh else e}</a>' for u, e, z in TOOLS) + '</p>'
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..')

T = {
 'en': dict(
  lang='en', root='./', other='./zh/', title='Synthfide · Transparency and reputation for AI services',
  desc='Synthfide helps AI agents tell, fast, if they can work together: who the other side is, who stands behind it, and how open it is, from public, verifiable information only. Free to check.',
  ogdesc='Help agents tell, fast, if they can work together. Free checks for MCP servers and A2A agents.',
  locale='en_US', home='Synthfide home',
  nav=[(u, en) for u, en, _ in NAV], menu='Menu',
  tag='MCP Transparency Score · Live', search='e.g. Stripe, Notion, npx @playwright/mcp', slabel='Can I install it? Paste its name, link or install command', stry='Try', sgh='Press Enter for the answer', snone='No close match in the list. Press Enter for the answer.',
  v=dict(busy='Checking…', err='Could not check right now. Please try again in a minute.', why='See why', copy='Copy for your AI', copied='Copied', cfail='Copy this text', src='Synthfide check: ', more=' Details: ', o=' (', c=')'),
  mission='So AI agents everywhere can work together with confidence.',
  h1='Help agents tell, <em>fast</em>, if they can work together.',
  sub='Any two agents can see who the other is, who stands behind it and how open it is, before they work together. Free scores for MCP servers and profiles for A2A agents, built only from public, verifiable information.',
  b1=('mcp/','Check an MCP server'), b2=('agents/','Check an agent'),
  report=('mcp/report/','New: MCP Ecosystem Transparency Report'),
  chips=('public <b>evidence</b>','<b>12</b> checks','<b>6</b> tiers'),
  ag_h='Send this to your coding agent to get your MCP server ready', ag_lead="Paste this into your coding agent's chat inside your MCP server's repository. It checks your project against the 12 checks and drafts the missing pieces, asking you before it changes anything.",
  copy='Copy', copied='Copied',
  fb='Feedback', fb_ph='What could be better? What else would help?', fb_lead="We'd genuinely love to hear from you. One sentence is enough, and we read feedback every day.", fb_send='Send', fb_err='Not sent. Please try again in a minute.',
  prompt='''Help me get my MCP server ready for the Synthfide MCP Transparency Score (synthfide.com). The score uses 12 checks of public, verifiable project information. GitHub stars, downloads and brand size do not count, and closed-source hosted servers can earn full marks.

Look at this repository and tell me which items are already in place and which are missing:
1. Published to the official MCP Registry (registry.modelcontextprotocol.io).
2. The Registry entry links to the source repository or homepage.
3. Ownership matches: the Registry namespace owns the repository, or the package metadata (package.json "repository", pyproject URLs) points back to it.
4. A README that says what the server does and how to use it.
5. A license (LICENSE file or package license field).
6. Version history: at least 2 releases or a CHANGELOG.
7. A security reporting channel (SECURITY.md).
8. The package is published (npm, PyPI, GHCR), or the HTTPS endpoint is declared.
9. The package version declared in server.json is published.
10. Install or connection steps for at least one MCP client.
11. The repository is active, not archived.
12. Maintenance within the last 6 months.

For each missing item, suggest the smallest change and draft it. Use only facts from this repository or facts I confirm. Ask me before you edit files, commit or publish anything.''',
  s1_eyebrow='01', s1_h='How the Transparency Score works',
  cards=[
   ('Public evidence only','Every check links to the public record behind it: the MCP Registry, the source repository, the package registry or the service\'s own site.'),
   ('Fair to every project','Stars, downloads and brand size never add points. Closed-source hosted servers have their own checks and can earn full marks.'),
   ('A number only with enough evidence','A score is published once the completed checks cover 80% of the applicable points. Checks that do not apply are left out of the total.'),
   ('A clear path to improve','Each page lists the missing items and the points each one adds, with the tier medal once the server is scored, and a score card to share where one has been made.'),
  ],
  s4_eyebrow='04', s4_h='Get started', rules=('mcp/#how','See the full scoring rules v1.1 ›'),
  m_cards=[('Find your server','Search for your server to see its score, the evidence behind each check and what to add next.','mcp/','Find your server'),
           ('Let your AI check first','Send one text to your AI assistant. It asks the assistant to look up the score here before it installs a tool or connects to another agent.','mcp/use/','Get the text to send'),
           ('Check an agent',"Type an agent's name, website or card address: see who it is, and which websites say they sent it.",'agents/','Check an agent')],
  foot='The Transparency Score measures public, verifiable project information. It is not a security audit, endorsement or guarantee of reliability.',
 ),
 'zh': dict(
  lang='zh-CN', root='../', other='../', title='Synthfide · AI 服务的透明度与信誉',
  desc='Synthfide 让智能体之间快速分清能不能合作：对方是谁、谁站在它背后、有多透明，全部基于公开、可核验的信息，免费查询。',
  ogdesc='让智能体之间，快速分清能不能合作。免费查 MCP 服务器和 A2A 智能体。',
  locale='zh_CN', home='Synthfide 首页',
  nav=[(u, zh) for u, _, zh in NAV], menu='菜单',
  tag='MCP 透明度分 · 已上线', search='例如 Stripe、Notion、npx @playwright/mcp', slabel='能不能装？贴上它的名字、链接或安装命令', stry='试试', sgh='按回车出结论', snone='列表里没有很像的。按回车出结论。',
  v=dict(busy='正在查…', err='暂时查不了，请过一分钟再试。', why='看依据', copy='复制给你的 AI', copied='已复制', cfail='请手动复制这段话', src='Synthfide 查询：', more=' 详情：', o='（', c='）'),
  mission='让全球的智能体都能够放心合作。',
  h1='让智能体之间，<br><em>快速分清能不能合作</em>',
  sub='合作之前，任意两个智能体都能看清对方是谁、谁站在它背后、有多透明。MCP 服务器有透明度分，A2A 智能体有档案，都免费查，完全基于公开、可核验的信息。',
  b1=('mcp/','查一个 MCP 服务器'), b2=('agents/','调查智能体'),
  report=('mcp/report/','新发布：MCP 生态透明度报告'),
  chips=('公开<b>证据</b>','<b>12</b> 项检查','<b>6</b> 个等级'),
  ag_h='把这段话发给你的编程智能体，让 MCP 服务器准备好', ag_lead='在你的 MCP 服务器仓库里，把这段话发给你的编程智能体。它会按 12 项检查逐项核对，并起草缺少的部分，改动任何东西之前都会先问你。',
  copy='复制', copied='已复制',
  fb='反馈', fb_ph='哪里不好用？还想要什么？', fb_lead='我们真心想听听你的想法。一句话就够，我们每天都会看。', fb_send='发送', fb_err='没有发出，请过一分钟再试。',
  prompt='''帮我让我的 MCP 服务器为 Synthfide MCP 透明度分（synthfide.com）做好准备。这个分数用 12 项检查衡量公开、可核验的项目信息；GitHub stars、下载量和品牌大小都不计分，闭源的托管服务也能拿满分。

请查看这个仓库，告诉我下面哪些已经具备、哪些还缺：
1. 已发布到官方 MCP Registry（registry.modelcontextprotocol.io）。
2. Registry 条目链接到了源码仓库或主页。
3. 归属一致：Registry 命名空间拥有这个仓库，或者包的元数据（package.json 的 "repository"、pyproject 里的 URL）指回这个仓库。
4. README 说明了这个服务器做什么、怎么用。
5. 有许可证（LICENSE 文件或包里的 license 字段）。
6. 有版本记录：至少 2 个 release，或者有 CHANGELOG。
7. 有安全问题报告渠道（SECURITY.md）。
8. 包已发布（npm、PyPI、GHCR），或声明了 HTTPS 端点。
9. server.json 里声明的包版本已经发布。
10. 至少写明一种 MCP 客户端的安装或连接步骤。
11. 仓库处于活跃状态，没有归档。
12. 最近 6 个月内有维护。

对每一项缺少的内容，给出最小的改动并起草出来。只使用这个仓库里的事实或我确认过的事实。修改文件、提交或发布任何内容之前，先问我。''',
  s1_eyebrow='01', s1_h='透明度分怎么算',
  cards=[
   ('只看公开证据','每一项检查都链接到背后的公开记录：MCP Registry、源码仓库、包管理平台或服务自己的网站。'),
   ('对每个项目都公平','stars、下载量和品牌大小一律不加分。闭源托管服务有自己的一套检查，同样可以拿满分。'),
   ('证据够了才出分','已完成的检查覆盖适用总分的 80% 后才公布分数。不适用的检查不计入总分。'),
   ('清楚的提升路径','每个页面列出缺少的项目和每项能加多少分，已出分的服务器还附上等级奖章，已生成分数卡的可直接分享。'),
  ],
  s4_eyebrow='04', s4_h='开始使用', rules=('mcp/#how','查看完整评分规则 v1.1 ›'),
  m_cards=[('找到你的服务器','搜索你的服务器，查看分数、每项检查的证据，以及接下来可以补什么。','mcp/','查找你的服务器'),
           ('让你的 AI 先查一查','给你的 AI 助手发一段话，请它在装工具或连接别的智能体之前，先来这里查分数。','mcp/use/','拿到要发的话'),
           ('调查智能体','输入智能体的名称、网站或名片地址，查清它是谁、哪些网站说派了它。','agents/','去调查')],
  foot='透明度分衡量的是公开、可核验的项目信息，不是安全审计、背书或可靠性保证。',
 ),
}

ICONS = ['<path d="M6 3h9l3 3v15H6z"/><path d="M9 12l2 2 4-4"/>',
         '<path d="M12 3v18"/><path d="M5 7h14"/><path d="M5 7l-3 7h6z"/><path d="M19 7l-3 7h6z"/>',
         '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
         '<path d="M4 18l6-6 4 4 6-8"/><path d="M14 8h6v6"/>']


EARLY = {'en': {'eyebrow': '03', 'h': 'Early Claim · 500 places', 'p': "The first 500 owners (GitHub accounts, organizations or domains) to claim an MCP server on Synthfide get a numbered Early Claim mark on that server's page and a place on the Early Claim list while the claim stays active. One server per owner, and the server must be listed in the official MCP Registry before launch. A claim is verified on the spot and never changes transparency scores, regular ranking or search order.", 'mark': 'Early Claim · first 500 owners', 'pre': 'Open now: 500 places', 'live': '{left} of {limit} places left', 'full': '{limit}/{limit} · Early Claim closed. You can still claim your server; new claims no longer get the mark.', 'steps': ['Find your server at synthfide.com/mcp and open its page.', 'Tap <b>Claim with GitHub</b> (a read-only sign-in), or add one DNS record for a domain. Other ways are listed on the page too.', 'The claim is verified on the spot. When the server qualifies for Early Claim and places remain, your page shows its Early Claim number.'], 'ph': 'Or send this to your coding agent', 'prompt': 'Claim my MCP server on Synthfide (synthfide.com) for me.\n\n1. Find the server name in server.json or package.json "mcpName" in this repository and confirm it with me.\n2. Call the claim_server tool of the Synthfide MCP server (https://mcp.synthfide.com/mcp) with that name. Without the tool, read https://mcp.synthfide.com/claim/start?name=<name>\n3. Do the first listed step you can finish yourself. Show me any change before you commit or push, and never send any token, key or password to Synthfide.\n4. Verify with claim_server (action "verify", with the same method, plus the gist URL for a gist). Without the tool, POST https://mcp.synthfide.com/claim/verify with JSON such as {"name":"<name>","method":"<method>"} (<method> is the method of the step you did, as step 2 lists it: file, dns or gist; add "gist":"<gist URL>" for a gist). Tell me the result it returns.', 'links': [('https://synthfide.com/mcp/early/', 'Early Claim list'), ('https://github.com/synthfide/synthfide/blob/main/mcp-score/README.md#claim-your-page', 'Full rules')], 'note': 'Early Claim recognizes early participation only and does not indicate endorsement, security certification, or a higher Transparency Score.'}, 'zh': {'eyebrow': '03', 'h': '早期认领 · 限 500 席', 'p': '最先在 Synthfide 认领 MCP 服务器的 500 位所有者（GitHub 账号、组织或域名），认领有效期间会在该服务器页面上获得带编号的早期认领徽记，并列入官网「早期认领名单」。每位所有者限一个服务，且该服务须在上线前已收录于官方 MCP Registry。认领当场核验，不影响透明度评分、常规排名或搜索排序。', 'mark': '早期认领 · 限前 500 位项目方', 'pre': '现已开放：限 500 席', 'live': '还剩 {left} / {limit} 席', 'full': '{limit}/{limit} · 早期认领已领满。服务认领仍然开放，之后的认领不再获得早期认领徽记。', 'steps': ['在 synthfide.com/mcp 找到你的服务器，打开它的页面。', '点<b>用 GitHub 认领</b>（只读登录），或者为域名添加一条 DNS 记录。页面上还列有其他认领方式。', '认领当场核验。符合早期认领条件且仍有名额时，页面显示认领编号。'], 'ph': '或者把这段话发给你的编程智能体', 'prompt': '帮我在 Synthfide（synthfide.com）认领我的 MCP 服务器。\n\n1. 在这个仓库的 server.json 或 package.json 的 "mcpName" 里找到服务器名称，先和我确认。\n2. 调用 Synthfide MCP 服务器（https://mcp.synthfide.com/mcp）的 claim_server 工具，name 填这个名称。没有这个工具就读取 https://mcp.synthfide.com/claim/start?name=<名称>\n3. 从列出的步骤里选第一个你自己能完成的去做。提交或推送之前先把改动给我看，不要把任何 token、密钥或密码发给 Synthfide。\n4. 用 claim_server 核验（action 填 "verify"，method 和刚才一致，用 gist 时附上 gist 链接）。没有这个工具就 POST https://mcp.synthfide.com/claim/verify，JSON 例如 {"name":"<名称>","method":"<方式>"}（<方式> 填你做的那一步在第 2 步结果里标明的方式：file、dns 或 gist；用 gist 时再加 "gist":"gist 链接"）。告诉我返回的结果。', 'links': [('https://synthfide.com/mcp/early/', '早期认领名单'), ('https://github.com/synthfide/synthfide/blob/main/mcp-score/README.zh.md', '完整规则')], 'note': '早期认领徽记仅纪念早期参与，不代表 Synthfide 推荐、安全认证或更高的透明度评分。'}}

def early(t):
    e = EARLY['en' if t['lang']=='en' else 'zh']
    steps = ''.join(f'<li>{s}</li>' for s in e['steps'])
    links = ''.join(f'<a class="btn {"p" if i==0 else "s"}" href="{u}">{l}</a>' for i,(u,l) in enumerate(e['links']))
    return (f'<section id="early" class="early-sec"><div class="eyebrow" aria-hidden="true">{e["eyebrow"]}</div><h2>{e["h"]}</h2>\n'
      f'<p class="emark" aria-hidden="true"><span class="star">★</span><b>{e["mark"]}</b></p>\n'
      f'<p class="lead2">{e["p"]}</p>\n'
      f'<div class="counter" data-live="{e["live"]}" data-full="{html.escape(e["full"])}"><span class="st on">{e["pre"]}</span><div class="barw" hidden><i></i></div></div>\n'
      f'<ol class="steps">{steps}</ol>\n'
      f'<div class="prompt claim"><div class="bar"><b>{e["ph"]}</b><button class="copy" type="button" aria-controls="claim-prompt" data-done="{t["copied"]}">{t["copy"]}</button></div><blockquote id="claim-prompt">{html.escape(e["prompt"], quote=False)}</blockquote></div>\n'
      f'<div class="elinks">{links}</div><p class="note">{e["note"]}</p></section>')


TIERS = {'en': {'h': 'Six tiers', 'p': 'Every scored server gets a tier and medal, and a shareable score card where one has been made. Diamond needs 100 on every daily record for 30 days in a row under the same rules version. Until the completed checks cover 80% of the applicable points there is no score and no tier yet; the card shows "Score pending".', 'tiers': [('Diamond', '100 for 30 days in a row'), ('Platinum', '98–100'), ('Gold', '90–97'), ('Silver', '80–89'), ('Bronze', '60–79'), ('Starter', '0–59')]}, 'zh': {'h': '六个等级', 'p': '每个已出分的服务器都有等级和奖章，已生成分数卡的可直接分享。钻石要求在同一规则版本下连续 30 天每天都是 100 分。已完成的检查覆盖适用总分不到 80% 时暂不出分、不定级，卡片显示“分数待定”。', 'tiers': [('钻石', '连续 30 天 100 分'), ('铂金', '98–100'), ('黄金', '90–97'), ('白银', '80–89'), ('青铜', '60–79'), ('起步', '0–59')]}}

import hashlib
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "site.css"), "rb") as _f:
    CSSV = hashlib.sha256(_f.read()).hexdigest()[:10]  # the address changes with the file, so a page never pairs with an older copy
_JS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp-score", "static", "mcp.js"), encoding="utf-8").read()
RANK = _JS[_JS.index("/*rank:start*/"):_JS.index("/*rank:end*/")]  # one ranking for both search boxes

POPULAR = (("io.github.github/github-mcp-server", "GitHub"), ("com.stripe/mcp", "Stripe"), ("com.notion/mcp", "Notion"),
           ("com.supabase/mcp", "Supabase"), ("app.linear/linear", "Linear"), ("com.figma.mcp/mcp", "Figma"),
           ("com.cloudflare.mcp/mcp", "Cloudflare"), ("io.github.getsentry/sentry-mcp", "Sentry"))  # shown before anything is typed; the same list as site/build.py

# Tried with one tap before anything is typed: a name, an install command and a link, so people see all three work
EXAMPLES = (("com.stripe/mcp", "Stripe"), ("com.notion/mcp", "Notion"), ("app.linear/linear", "Linear"),
            ("npx @playwright/mcp", "npx @playwright/mcp"), ("https://github.com/github/github-mcp-server", "github.com/github/github-mcp-server"))

MEDALS = ('diamond', 'platinum', 'gold', 'silver', 'bronze', 'starter')  # the medal images the score pages use

def tiers(t):
    e = TIERS['en' if t['lang']=='en' else 'zh']
    chips = ''.join(f'<div class="tier t{i}"><img src="{t["root"]}mcp/medals/{MEDALS[i]}.jpg" alt="" width="96" height="96" loading="lazy"><b>{n}</b><span>{r}</span></div>' for i,(n,r) in enumerate(e['tiers']))
    return f'<section id="tiers"><div class="eyebrow" aria-hidden="true">02</div><h2>{e["h"]}</h2><p class="lead2">{e["p"]}</p><div class="tiers">{chips}</div></section>'

HOME_JS = open(os.path.join(HERE, 'parts', 'home.js'), encoding='utf-8').read()

def home_js(t, r):
    """The home box: candidates while typing; Enter, a candidate or an example gets the plain answer in place."""
    words = dict(t['v'], enter=t['sgh'], none=t['snone'])
    return (HOME_JS.replace('__ROOT__', json.dumps(r)).replace('__LANG__', json.dumps('zh' if t['lang'].startswith('zh') else 'en'))
            .replace('__WORDS__', json.dumps(words, ensure_ascii=False)))
ADD = {
 'en': dict(h='Let your AI check MCP servers before installing them', add='Add to', claude='Add to Claude',
  note='Adds Synthfide to your app. Cursor and VS Code show what will be added and ask you to confirm. Free, no sign-up.',
  app='Claude app or claude.ai: open Connectors, choose “Add custom connector” and paste this address.', open='Open Claude connectors',
  code='Claude Code: paste this into your terminal.', addr='Address', more='More apps: ChatGPT, Grok, WorkBuddy, Qwen, Kimi', wb='WorkBuddy (desktop app): open “Experts · Skills · Connectors”, choose “Custom connector”, then “Add MCP”, paste this in place of what is there, save and tap “Trust”.', qw='Qwen Code: paste this into your terminal.'),
 'zh': dict(h='让你的 AI 装 MCP 服务器前，先查一查', add='装进', claude='装进 Claude',
  note='把 Synthfide 装进你的应用。Cursor 和 VS Code 会先显示要添加的内容，由你确认。免费，不用注册。',
  app='Claude 桌面版或网页版：打开“连接器”，选“添加自定义连接器”，粘贴这个地址。', open='打开 Claude 连接器',
  code='Claude Code：把这一行粘贴到终端运行。', addr='地址', more='更多应用：ChatGPT、Grok、WorkBuddy、通义千问、Kimi', wb='WorkBuddy（电脑版）：打开“专家 · 技能 · 连接器”，点“自定义连接器”，再点“添加 MCP”，用下面这段替换编辑框里的内容，保存后点“信任”。', qw='Qwen Code（通义千问）：把这一行粘贴到终端运行。'),
}


def addai(t):
    """One click puts Synthfide into Cursor, VS Code or Claude, so the AI checks before it installs anything."""
    a = ADD['en' if t['lang'] == 'en' else 'zh']
    esc = html.escape
    return (f'<div class="addai" id="add"><p class="ah">{a["h"]}</p><div class="apps">'
            f'<a class="btn p" href="{esc(SELF_LINKS["cursor"])}">{a["add"]} Cursor</a><a class="btn p" href="{esc(SELF_LINKS["vscode"])}">{a["add"]} VS Code</a></div>'
            f'<details><summary>{a["claude"]}</summary><p>{a["app"]}</p>'
            f'<div class="prompt"><div class="bar"><b>{a["addr"]}</b><button class="copy" type="button" aria-controls="add-url" data-done="{t["copied"]}">{t["copy"]}</button></div><blockquote id="add-url">{esc(SELF_LINKS["connector"])}</blockquote></div>'
            f'<p><a href="https://claude.ai/customize/connectors" rel="noopener" target="_blank">{a["open"]} ↗</a></p><p>{a["code"]}</p>'
            f'<div class="prompt"><div class="bar"><b>Claude Code</b><button class="copy" type="button" aria-controls="add-cc" data-done="{t["copied"]}">{t["copy"]}</button></div><blockquote id="add-cc">{esc(SELF_LINKS["claude_code"])}</blockquote></div></details>'
            f'<details><summary>{a["more"]}</summary>'
            f'<div class="prompt"><div class="bar"><b>{a["addr"]}</b><button class="copy" type="button" aria-controls="add-url2" data-done="{t["copied"]}">{t["copy"]}</button></div><blockquote id="add-url2">{esc(SELF_LINKS["connector"])}</blockquote></div><ul>'
            + ''.join(f'<li>{f"""<a href="{u}" rel="noopener" target="_blank">{n} ↗</a>""" if u else f"<b>{n}</b>"}{(": " + e) if t["lang"] == "en" else ("：" + z)}</li>' for n, u, e, z in more_steps(SELF_LINKS, True))
            + f'</ul><p>{WB_STEP[0] if t["lang"] == "en" else WB_STEP[1]}</p><div class="prompt"><div class="bar"><b>WorkBuddy</b><button class="copy" type="button" aria-controls="add-wb" data-done="{t["copied"]}">{t["copy"]}</button></div><blockquote id="add-wb">{esc(SELF_LINKS["workbuddy"])}</blockquote></div>'
            + f'<p>{QW_STEP[0] if t["lang"] == "en" else QW_STEP[1]}</p><div class="prompt"><div class="bar"><b>Qwen Code</b><button class="copy" type="button" aria-controls="add-qw" data-done="{t["copied"]}">{t["copy"]}</button></div><blockquote id="add-qw">{esc(SELF_LINKS["qwen_code"])}</blockquote></div></details>'
            f'<p class="anote">{a["note"]}</p></div>')


def page(k):
    t = T[k]; r = t['root']
    en = k == 'en'
    nav = ''.join(f'<a href="{h if h.startswith("http") else r + h}">{n}</a>' for h, n in t['nav'])
    cards = ''.join(f'<div class="card"><div class="ic"><svg viewBox="0 0 24 24">{ICONS[i]}</svg></div><h3>{a}</h3><p>{b}</p></div>' for i, (a, b) in enumerate(t['cards']))
    mc = ''.join(f'<div class="card"><h3>{a}</h3><p>{b}</p><a class="btn {"p" if i==0 else "s"}" href="{u if u.startswith("http") else r + u}">{l}</a></div>' for i, (a, b, u, l) in enumerate(t['m_cards']))
    langsw = (f'<a href="./" hreflang="en" lang="en" aria-current="true">EN</a><a href="./zh/" hreflang="zh-CN" lang="zh-CN">中文</a>' if en
              else f'<a href="../" hreflang="en" lang="en">EN</a><a href="./" hreflang="zh-CN" lang="zh-CN" aria-current="true">中文</a>')
    canon = 'https://synthfide.com/' + ('' if en else 'zh/')
    import json
    fbph, fbsend, fberr, fblead = (json.dumps(t[k], ensure_ascii=False) for k in ('fb_ph', 'fb_send', 'fb_err', 'fb_lead'))
    lang = 'en' if en else 'zh'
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
<link rel="stylesheet" href="{r}assets/site.css?v={CSSV}">
<meta name="theme-color" content="#F6F9FF">
<link rel="icon" type="image/svg+xml" href="{r}assets/favicon.svg">
<link rel="icon" type="image/png" sizes="32x32" href="{r}assets/favicon-32.png">
<link rel="apple-touch-icon" href="{r}assets/apple-touch-icon.png">
<meta property="og:title" content="{t['title']}">
<meta property="og:description" content="{t['ogdesc']}">
<meta property="og:image" content="https://synthfide.com/assets/og-image.png">
<meta property="og:url" content="{canon}">
<meta property="og:locale" content="{t['locale']}">
<meta name="twitter:site" content="@synthfide">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="https://synthfide.com/assets/og-image.png">
</head>
<body>
<div class="sky" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
<div class="wrap">
<header><a class="logo" href="./" aria-label="{t['home']}">{mark}<span class="word">synthfide</span></a><div class="right"><button class="menu" type="button" aria-expanded="false" aria-controls="mainnav">{t['menu']}</button><nav id="mainnav" aria-label="Main">{nav}</nav><div class="lang" role="group" aria-label="Language">{langsw}</div></div></header>
<main id="main">
<div class="hero">
  <div><div class="tag">{t['tag']}</div><h1 class="hl">{t['h1']}</h1><p class="mission">{t['mission']}</p><p class="sub">{t['sub']}</p><form class="hsearch" role="search" action="{r}mcp/" method="get"><label for="hq">{t['slabel']}</label><input id="hq" type="search" autocomplete="off" placeholder="{t['search']}"><ul class="hsug" id="hsug" hidden></ul><div class="verdict" id="hv" role="status" aria-live="polite" hidden></div><p class="qtry">{t['stry']}: {''.join(f'<a href="{r}mcp/{"s/" + n + "/" if "/" in n and " " not in n and ":" not in n else "?q=" + urllib.parse.quote(n, safe="")}" data-n="{html.escape(n)}">{html.escape(l)}</a>' for n, l in EXAMPLES)}</p></form><div class="cta"><a class="btn p" href="{r}{t['b1'][0]}">{t['b1'][1]}</a><a class="btn s" href="{r}{t['b2'][0]}">{t['b2'][1]}</a></div><p class="rlink"><a href="{r}{t['report'][0]}">{t['report'][1]} →</a></p>{addai(t)}</div>
  <div class="art" aria-hidden="true"><div class="ring r3"></div><div class="ring"></div><div class="ring r2"></div><div class="halo"></div>{big}
    <div class="chip c1"><i></i>{t['chips'][0]}</div><div class="chip c2">{t['chips'][1]}</div><div class="chip c3">{t['chips'][2]}</div></div>
</div>
<section id="score"><div class="eyebrow" aria-hidden="true">{t['s1_eyebrow']}</div><h2>{t['s1_h']}</h2><div class="grid">{cards}</div><p class="rlink"><a href="{r}{t['rules'][0]}">{t['rules'][1]}</a></p></section>
{tiers(t)}
{early(t)}
<section id="developers"><div class="eyebrow" aria-hidden="true">{t['s4_eyebrow']}</div><h2>{t['s4_h']}</h2><div class="grid3h">{mc}</div>
<details class="fold" id="agent"><summary>{t['ag_h']}</summary><p class="lead">{t['ag_lead']}</p>
<div class="prompt"><div class="bar"><b>prompt</b><button class="copy" type="button" aria-controls="agent-prompt" data-done="{t['copied']}">{t['copy']}</button></div><blockquote id="agent-prompt">{html.escape(t['prompt'], quote=False)}</blockquote></div></details></section>
</main>
<footer>{foot}<div>{tools(t['lang'], r)}© 2026 Synthfide · {t['foot']} · <a href="https://github.com/synthfide/synthfide">GitHub</a> · <a href="https://x.com/synthfide">X (@synthfide)</a> · <button type="button" class="fblink" data-fb-open>{t['fb']}</button></div></footer>
</div>
<script>
document.querySelectorAll('.lang a[hreflang]').forEach(function(a){{a.addEventListener('click',function(){{try{{localStorage.setItem('sf-lang',a.getAttribute('hreflang'))}}catch(e){{}}}})}});
(function(){{var b=document.querySelector('header .menu');if(!b)return;var h=b.closest('header');b.addEventListener('click',function(){{b.setAttribute('aria-expanded',h.classList.toggle('open'))}});
document.addEventListener('keydown',function(e){{if(e.key==='Escape'&&h.classList.contains('open')){{h.classList.remove('open');b.setAttribute('aria-expanded','false');b.focus()}}}})}})();
document.querySelectorAll('.copy').forEach(function(b){{b.addEventListener('click',function(){{
  var t=document.getElementById(b.getAttribute('aria-controls')).innerText,d=b.dataset.label||(b.dataset.label=b.textContent);
  (navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(function(){{b.textContent=b.dataset.done;setTimeout(function(){{b.textContent=d}},1800)}},function(){{
    var r=document.createRange();r.selectNodeContents(document.getElementById(b.getAttribute('aria-controls')));var s=getSelection();s.removeAllRanges();s.addRange(r);}});
}});}});
(function(){{var c=document.querySelector('.counter');if(!c||!window.fetch)return;
var st=c.querySelector('.st'),bw=c.querySelector('.barw'),num=function(x){{return typeof x==='number'&&isFinite(x)&&x>=0?Math.floor(x):null}};
function load(){{fetch('https://synthfide.com/mcp/api/early.json',{{cache:'no-store'}}).then(function(r){{if(!r.ok)throw 0;return r.json()}}).then(function(d){{
var lim=num(d.limit)||500,n=[d.awarded_total,d.taken,d.claimed].map(num).filter(function(x){{return x!==null}})[0];
if(d.full===true||(n!=null&&n>=lim)){{st.textContent=c.dataset.full.split('{{limit}}').join(lim);st.classList.remove('on');c.classList.add('full');bw.hidden=true;document.querySelectorAll('.steps,.prompt.claim').forEach(function(x){{x.hidden=true}});return true}}
if(n==null)return;
st.textContent=c.dataset.live.replace('{{left}}',lim-n).replace('{{limit}}',lim);bw.hidden=false;bw.querySelector('i').style.width=((lim-n)/lim*100)+'%';}}).catch(function(){{}}).then(function(full){{if(!full)setTimeout(load,60000)}})}}
load();}})();
// footer "Feedback": a one-line box in place; Enter sends (never while an input method is composing), Esc closes
(function(){{var a=document.querySelector('[data-fb-open]');if(!a||!window.fetch)return;
a.addEventListener('click',function(){{if(a.nextElementSibling&&a.nextElementSibling.classList.contains('fbline'))return;
  var s=document.createElement('span');s.className='fbline';s.innerHTML='<span class="fblead"></span><input type="text" maxlength="2000"><button type="button"></button>';a.after(s);s.querySelector('.fblead').textContent={fblead};
  var i=s.querySelector('input'),b=s.querySelector('button');i.placeholder={fbph};i.setAttribute('aria-label',{fbph});b.textContent={fbsend};
  function go(){{var m=i.value.trim();if(m.length<3||b.disabled)return;b.disabled=true;
    fetch('https://mcp.synthfide.com/feedback',{{method:'POST',keepalive:true,headers:{{'content-type':'application/json'}},body:JSON.stringify({{message:m,kind:'other',source:'web',lang:'{lang}',page:location.origin+location.pathname}})}})
    .then(function(r){{return r.json().then(function(d){{if(!r.ok)throw 0;return d}})}})
    .then(function(d){{try{{var k='sf-fb',l=JSON.parse(localStorage.getItem(k)||'[]');l.push({{ref:d.ref,kind:'other',server:null,t:Date.now()}});localStorage.setItem(k,JSON.stringify(l.slice(-20)))}}catch(e){{}}
      var o=document.createElement('span');o.className='fbok';o.textContent='✓ '+d.receipt['{lang}'];s.replaceWith(o)}},
      function(){{b.disabled=false;var e=s.querySelector('.fberr')||s.appendChild(document.createElement('span'));e.className='fberr';e.textContent={fberr}}})}}
  b.addEventListener('click',go);i.addEventListener('keydown',function(e){{if(e.key==='Enter'&&!e.isComposing&&e.keyCode!==229){{e.preventDefault();go()}}if(e.key==='Escape')s.remove()}});i.focus()}})}})();
</script>
<script data-part="search">
{RANK}
{home_js(t, r)}
</script>
</body>
</html>
'''

open(out + '/index.html', 'w').write(page('en'))
open(out + '/zh/index.html', 'w').write(page('zh'))
