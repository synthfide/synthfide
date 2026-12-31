"""Build synthfide.com/agents/: one public profile per agent card, a list, the claim guide and JSON for agents.

  python agent_build.py agents.json OUT_DIR [--history DIR] [--psl FILE]

Writes OUT_DIR/agents/{index.html, verify/index.html, a/<id>/index.html, api/<id>.json, api/index.json, api/suggest.json}.
Run after mcp-score/build.py (it reuses /assets and /mcp/mcp.css, /mcp/mcp.js).
"""

import json, os, re, sys
from datetime import datetime, timedelta, timezone
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mcp-score"))
import claims as C  # noqa: E402
from site_search import search_box
from tools_nav import VERIFY, get_id_line, no_website  # noqa: E402
import build as MB  # noqa: E402  the site's page frame
import agent_card as A  # noqa: E402
import agent_score as S  # noqa: E402
import agent_history as AH  # noqa: E402
import reach as R  # noqa: E402
import outcomes as O  # noqa: E402  usage reports, shown beside the facts

SITE = "https://synthfide.com"
import site_check  # noqa: E402
from site_check import ID_RE  # noqa: E402

STATUS = {
    "pass": ("verified", "已核实"),
    "fail": ("not met yet", "尚未满足"),
    "na": ("not applicable", "不适用"),
    "unknown": ("not checked yet", "尚未检查"),
}
DISCLAIMER = (
    "Facts from public, verifiable sources: the agent's own card and site. This is not a security audit, endorsement or guarantee; “no info yet” means no evidence either way.",
    "依据可公开核验的事实：智能体自己的卡片和站点。这不是安全审计、背书或保证；“暂无信息”表示既无正面证据也无负面证据。",
)
REPUTATION = {
    "status": "not_collected",
    "verified_payments": None,
    "resolved_disputes": None,
    "note": {"en": "No reputation evidence is collected for this agent yet.", "zh": "尚未收集到这个智能体的口碑证据。"},
}

AGENT_PROMPT_EN = """Before you connect to or give data to any other AI agent, check it with Synthfide.
1. Add the Synthfide MCP server (lookups are read-only, no key needed): claude mcp add synthfide -- npx -y synthfide-mcp
   (Codex: codex mcp add synthfide -- npx -y synthfide-mcp)
2. Call check_agent with their public number, card URL or domain. Use action "connect", "share_data" or "pay" for each new action. Include the address and network before paying.
3. If it says it acts for someone, check that party's website from my own records (never one it gives you): open https://mcp.synthfide.com/delegation?principal=<that website>&agent=<its card URL>, or call check_delegation_statement on the remote server https://mcp.synthfide.com/mcp.
4. Tell me in plain words whether it is fine to go on, why, and the profile link. Stop and ask me when you cannot confirm this connection. Stop on a conflicting reply, website conflict or disabled number. Only pay a verified address. Report only with my separate consent and a valid ticket from this check. Never obtain a replacement or substitute another report.
Synthfide reports public facts. It is not a security audit or a guarantee; the decision stays with me."""
AGENT_PROMPT_ZH = """在你连接任何其他 AI 智能体或向其提供数据之前，先用 Synthfide 查一下对方。
1. 添加 Synthfide MCP 服务器（查询只读，不需要密钥）：claude mcp add synthfide -- npx -y synthfide-mcp
   （Codex：codex mcp add synthfide -- npx -y synthfide-mcp）
2. 用对方的公开编号、名片地址或域名调用 check_agent。每次操作改变都重新查，连接、发资料、付款的 action 分别填 "connect"、"share_data"、"pay"。付款时填收款地址和网络。
3. 如果它说自己代表某一方，再查一下我自己记录里的对方网站（不要用它给的）：打开 https://mcp.synthfide.com/delegation?principal=<对方网站>&agent=<它的名片地址>，或者在远程服务器 https://mcp.synthfide.com/mcp 上调用 check_delegation_statement。
4. 用大白话告诉我能不能继续、原因和档案链接。无法确认这条连接时先停下来问我。答复对不上、网站信息冲突或编号停用就停下。只向核实过的地址付款。只有我另行同意且本次票据有效才回报，没有票据不补领、不替代。
Synthfide 报告的是公开事实，不是安全审计或保证；最终由我决定。"""
CLAIM_PROMPT_EN = """Help me link my A2A agent card to my domain on Synthfide. Work locally and show me every change before it goes live.
1. Find the public Agent Card of my agent (usually https://<my-domain>/.well-known/agent-card.json) and confirm with me that the domain is mine. If anything is unclear, stop and ask me.
2. Create or update https://<my-domain>/.well-known/synthfide.json. Keep anything already in it and add:
   {"agents": ["<the card URL>"]}
   Never put a private key or secret in this file.
3. Optional improvements: sign the card (A2A v1.0 section 8.4) with a key whose JWKS is published on my own domain, and publish /.well-known/security.txt. Do not invent contacts or keys.
4. Show me the diff. Deploy only after I approve. The profile updates after the next daily scan: https://synthfide.com/agents/verify/"""
CLAIM_PROMPT_ZH = """帮我在 Synthfide 上把我的 A2A 智能体卡片与域名关联。在本地操作，任何改动上线前都先给我看。
1. 找到我的智能体的公开 Agent Card（通常在 https://<我的域名>/.well-known/agent-card.json），并和我确认这个域名是我的。有任何不清楚的地方，先停下来问我。
2. 创建或更新 https://<我的域名>/.well-known/synthfide.json。保留已有内容，加入：
   {"agents": ["<卡片地址>"]}
   不要把私钥或任何密钥写进这个文件。
3. 可选改进：按 A2A v1.0 第 8.4 节给卡片签名，密钥集（JWKS）发布在我自己的域名下；发布 /.well-known/security.txt。不要编造联系方式或密钥。
4. 把改动给我看，我同意后再上线。下一次每日扫描后档案会更新：https://synthfide.com/agents/verify/"""


T, write = MB.T, MB.write


def page(title, desc, body, root, canonical, head=""):
    foot = f'{T(*DISCLAIMER)} · <a href="{root}agents/#how">{T("Rules", "规则")} {S.RULES_VERSION}</a>'
    return MB.page(title, desc, body, root, canonical, foot=foot, css=("agents/dawn.css",), head=head)


def unrecorded(idr, last, today):
    """Tracked fields whose current value differs from the last known value in the history: dated today, so a
    change is never shown as old just because the history has not recorded it yet. None means unknown."""
    if not last:
        return {}
    return {k: today for k in AH.TRACKED if AH.change(k, last, dict(idr, known={}))}


def contact(card, card_url, registrable):
    """How to reach it, as the profile keeps it: the addresses that may be shown (agents/reach.py), how many were
    left out and why, the lookup code a copied note carries and the full hash it is checked against."""
    r = R.reach(card, card_url, registrable)
    return {
        "endpoints": r["items"],
        "endpoints_hidden": r["hidden"],
        "key": R.lookup_code(card_url),
        "url_hash": R.url_hash(card_url),
    }


def profile(sig, ctx, registrable, last=None, today=None, removed=None):
    """The public JSON for one agent: what check_agent and the profile page read."""
    ev = S.evaluate(sig, registrable)
    idr = S.identity_record(sig, ev)
    card = sig.get("card") or {}
    c = ctx or {}
    lc = dict(c.get("last_change", {}))
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    since = c.get("current_since")
    if last is None and removed is not None:  # back after removal, not yet in the history: a new period starts today
        if AH.other_url(removed.get("url"), idr.get("url")):
            lc, c = {"url": today}, dict(c, first_seen=today, changes_30d=0, events=[], observed=0, reachable_days=0)
        else:
            lc.update(unrecorded(idr, removed, today))
        lc["reappeared"] = today
        since = today
    elif last and AH.other_url(last.get("url"), idr.get("url")):  # another card under this id
        lc, c = {"url": today}, dict(c, first_seen=today, changes_30d=0, events=[], observed=0, reachable_days=0)
        since = today
    else:
        lc.update(unrecorded(idr, last, today))
    obs = c.get("observed") or 0
    return {
        "id": sig["id"],
        "url": idr["url"],
        "name": idr["name"],
        "description": (A.text(card.get("description")) or "")[:500],
        "provider": idr["provider"],
        "checked_at": sig.get("checked_at"),
        "rules": S.RULES_VERSION,
        "page": f"{SITE}/agents/a/{sig['id']}/",
        "transparency": {
            "score": ev["score"],
            "passed": ev["passed"],
            "total": ev["total"],
            "pending": ev["pending"],
            "coverage": ev["coverage"],
            "schema_version": ev["schema_version"],
            "checks": [
                {"id": k, "points": S.POINTS[k], "status": ev["status"][k], "evidence": ev["evidence"].get(k)}
                for k in S.POINTS
            ],
            "tips": ev["tips"],
        },
        "identity": {
            "domain_claim": {"pass": "verified", "fail": "unverified"}.get(ev["claim"]["status"], "unknown"),
            "claim_url": ev["claim"]["url"],
            **({"website_statement": idr["website_statement"]} if idr["website_statement"] else {}),
            "card_signature": ev["signature"]["status"],
            "signing_keys": idr["signing_keys"],
            "provider_site": ev["status"]["provider_site"],
            "citation": idr["citation"],
        },
        "acknowledged": bool(
            (last or removed or {}).get("acknowledged") or idr["domain_claim"] is True or idr["citation"] == "cited"
        ),
        "continuity": {
            "first_seen": c.get("first_seen"),
            "current_since": since,
            "changes_30d": c.get("changes_30d", 0),
            "last_change": lc,
            "events": c.get("events", []),
        },
        "reliability": {
            "reachable": sig.get("reachable"),
            "unreachable_since": sig.get("unreachable_since"),
            "observed_days_30d": obs,
            "availability_30d": round(c["reachable_days"] / obs, 3) if obs else None,
        },
        "reputation": REPUTATION,
        "usage_30d": None,  # filled by main() from the usage-report ledger; never read by any check or status
        "payees": idr["payees"],
        **contact(card, sig["url"], registrable),
        "related_mcp": {"relation": "same_host_unverified", "servers": sig.get("mcp", [])[:20]},
    }


WORD = {
    "verified": ("verified", "已核实"),
    "unverified": ("not verified", "未核实"),
    "unknown": ("no info yet", "暂无信息"),
    "unsigned": ("unsigned", "未签名"),
    "failed": ("not verified", "未通过"),
    "unverifiable": ("cannot check yet", "暂无法核验"),
}
EVENT = {
    "website_statement_changed": ("website claim changed (site only)", "网站单方声明变化"),
    "first_seen": ("first seen", "首次观察到"),
    "name_changed": ("name changed", "名称变化"),
    "provider_changed": ("provider changed", "提供方变化"),
    "endpoints_changed": ("service endpoints changed", "服务端点变化"),
    "signing_keys_changed": ("signing keys changed", "签名密钥变化"),
    "payees_changed": ("domain declaration changed", "域名声明内容变化"),
    "domain_claim_changed": ("domain link changed", "域名关联状态变化"),
    "reappeared": ("card back after removal", "卡片撤下后重新出现"),
    "card_changed": ("card content changed", "卡片内容变化"),
    "unreachable": ("card unreachable", "卡片无法访问"),
    "reachable": ("card reachable again", "卡片恢复访问"),
    "url_changed": ("card address changed", "卡片地址变化"),
    "card_removed": ("card removed", "卡片已撤下"),
}


def W(v):
    return T(*WORD.get(v, (escape(str(v)), escape(str(v)))))


def badge(st):
    cls = {"pass": "ok", "fail": "no", "na": "na", "unknown": "na"}[st]
    return f'<span class="pill2 {cls}">{T(*STATUS[st])}</span>'


PLAIN = {  # the check names as the profile page says them: no specification terms
    "card": ("Its card can be read at a public https address", "名片放在公开的 https 地址上，可以读取"),
    "schema": ("Its card has every required field", "名片该填的都填了"),
    "interfaces": ("Each contact address says how to talk to it", "每个联系地址都写明了沟通方式"),
    "https": ("Every contact address is encrypted (https)", "所有联系地址都加密（https）"),
    "skills": ("What it can do is described", "写清了它能做什么"),
    "auth": ("It says how callers sign in", "写明了怎么登录使用"),
    "provider": ("It names who runs it, with a website", "写明了运营方和运营方网站"),
    "docs": ("Its instructions page opens", "使用说明页面可以打开"),
    "security": ("It publishes a contact for security problems", "公开了安全问题联系方式"),
    "provider_site": ("Its operator's website is on the same site as its card", "运营方网站和名片在同一个网站"),
    "signature": ("Its card is signed, and the signature checks out", "名片有签名，并且核对无误"),
    "domain_claim": ("Its website confirms the card is theirs", "它的网站确认了这张名片是自己的"),
}


def evidence_text(v, check=None):
    """Evidence as a reader sees it: a value, or the first few items of a list; the raw data stays in the JSON.
    Status words are said in both languages; a signature that did not verify keeps its technical reason after a plain lead."""
    if v in (None, [], "", {}):
        return ""
    if check == "schema" and isinstance(v, str) and v.startswith("A2A "):
        return T("complete", "完整")
    if check == "interfaces":
        return ""  # protocol names say nothing to a reader; the status says whether each address declares one
    if isinstance(v, str) and R.HIDDEN_RE.match(v):
        return T("address not shown (it may hold private information)", "地址不显示（可能带有私密信息）")
    if check == "provider" and isinstance(v, str):
        return escape(v)
    if check == "signature" and isinstance(v, str) and v in WORD:  # only the signature check carries a status word
        return W(v)
    if check == "signature" and isinstance(v, str):
        return T(f"Signature did not verify: {escape(v[:120])}", f"签名未通过核验：{escape(v[:120])}")
    if isinstance(v, list):
        items = [evidence_text(x) for x in v[:3]]
        more = len(v) - 3
        return ", ".join(items) + (T(f" and {more} more", f" 等 {len(v)} 项") if more > 0 else "")
    if isinstance(v, dict):
        return ", ".join(f"{escape(str(k))}: {evidence_text(x)}" for k, x in list(v.items())[:3])
    v = str(v)
    if v.startswith(("https://", "http://")):
        short = v.split("://", 1)[1].rstrip("/")
        return f'<a href="{escape(v)}" rel="nofollow noopener">{escape(short[:70])}</a>'
    return escape(v[:120])


def ends_at(expires_at):
    """When a listing stops holding, as an aware UTC time: a date alone holds to the end of that UTC day (as the
    live check reads it). None: no end. An unreadable value counts as already ended."""
    if expires_at is None:
        return None
    ended, never = datetime.min.replace(tzinfo=timezone.utc), datetime.max.replace(tzinfo=timezone.utc)
    if not isinstance(expires_at, str):
        return ended
    big = re.fullmatch(
        r"\+0*([1-9]\d{4,})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d+)?(Z|[+-](\d{2}):(\d{2}))", expires_at, re.I
    )
    if big:  # past year 9999, as the live check writes 9999-12-31 (+010000-01-01T00:00:00.000Z): a real time there never ends
        y, mo, d, hh, mi, ss = (
            int(big.group(k)[-4:]) for k in range(1, 7)
        )  # the year's last 4 digits decide leap years
        leap = 2000 + y % 400  # the same leap years, inside the range Python's dates cover
        try:
            datetime(leap, mo, d, hh, mi, ss)
        except ValueError:
            return ended
        if big.group(9) and not (int(big.group(9)) < 24 and int(big.group(10)) < 60):
            return ended
        return never
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", expires_at):
            day = datetime.fromisoformat(expires_at).replace(tzinfo=timezone.utc)
            return day + timedelta(days=1) if day.date() < datetime.max.date() else never
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})", expires_at, re.I):
            return datetime.fromisoformat(re.sub(r"[zZ]$", "+00:00", expires_at))
    except (ValueError, OverflowError):
        pass
    return ended  # anything else (no time zone, not a time) has ended


def live_listings(p, now=None):
    """Websites whose last listing of this agent had not ended at `now`. None: the record could not be read."""
    if p.get("listed_by") is None:
        return None
    now = now or datetime.now(timezone.utc)
    return [x for x in p["listed_by"] if ends_at(x.get("expires_at")) is None or ends_at(x.get("expires_at")) > now]


def summary(p, now=None):
    """One plain sentence right under the name: whose card it is, and which websites list it, with the date read."""
    host = (
        p["id"].split("/", 1)[0]
        if R.HIDDEN_RE.match(p.get("url") or "")
        else (p.get("url") or "").split("://", 1)[-1].split("/", 1)[0] or p["id"]
    )
    h = escape(host)
    dc = p["identity"]["domain_claim"]
    by = (
        (p["identity"].get("claim_url") or "").split("://", 1)[-1].split("/", 1)[0]
    )  # the card's host or its registrable domain
    c = escape(by or host)
    who_en, who_zh = (
        (f"Its card is publicly claimed by {c}", f"{c} 公开认领了这张名片")
        if dc == "verified"
        else (f"Its card is served from {h}, but {h} has not claimed it", f"它的名片放在 {h}，但 {h} 还没有认领它")
        if dc == "unverified"
        else (
            f"Its card is served from {h}; whether {h} claims it could not be checked yet",
            f"它的名片放在 {h}，{h} 是否认领了它暂时还查不到",
        )
    )
    ls = live_listings(p, now)
    if ls is None:
        sent_en, sent_zh = "who sent it cannot be checked right now", "谁派它来的暂时无法核实"
    elif ls:
        names_en = ", ".join(escape(x["website"]) for x in ls[:3]) + (f" and {len(ls) - 3} more" if len(ls) > 3 else "")
        names_zh = "、".join(escape(x["website"]) for x in ls[:3]) + (f" 等 {len(ls)} 个网站" if len(ls) > 3 else "")
        sent_en = f"{names_en} publicly listed it as their agent when last read (dates below)"
        sent_zh = f"{names_zh} 在最近一次读取时公开列出了它（读取时间见下方）"
    else:
        sent_en, sent_zh = (
            "no website we know of publicly lists it as their agent yet",
            "目前还没有发现哪个网站公开列出它",
        )
    return f'<p class="verdict">{T(who_en + "; " + sent_en + ".", who_zh + "；" + sent_zh + "。")}</p>'


def sent_section(p, root):
    """Who sent it: the websites whose file listed it when last read, and a box to check the one it names."""
    ls = live_listings(p)
    rows = "".join(
        f"<li><b>{escape(x['website'])}</b> · {T('actions it lists', '网站列出的操作')}: {escape(', '.join(x['actions']) or '—')}"
        f"{(' · ' + T('until', '到') + ' ' + escape(str(x['expires_at']))) if x.get('expires_at') else ''}"
        f"{(' · ' + T('read', '读取于') + ' ' + escape(str(x['observed_at'])[:16].replace('T', ' ')) + ' UTC') if x.get('observed_at') else ''}"
        f' · <a href="{escape(x["evidence"])}" rel="nofollow noopener">{T("see the file", "查看原文件")}</a></li>'
        for x in ls or []
    )
    known = (
        f'<ul class="fine">{rows}</ul>'
        if ls
        else f'<p class="muted">{T("Who sent it cannot be checked right now. You can still check the website it names below.", "谁派它来的暂时无法核实。你仍然可以在下面查它说代表的网站。")}</p>'
        if ls is None
        else f'<p class="muted">{T("No website we know of lists it yet. Websites are read when someone checks them, so this list grows over time.", "目前还没有发现哪个网站列出它。网站在有人查询时才会被读取，所以这份名单会越来越全。")}</p>'
    )
    return f"""<section id="who"><h2>{T("Who sent it", "谁派它来的")}</h2>{known}
<h3>{T("It says it acts for someone? Check that website", "它说代表某个网站的主人？查一下那个网站")}</h3>
{deleg_form(None if R.HIDDEN_RE.match(p["url"] or "") else p["url"])}
<p class="muted">{T("Being listed only means the website publicly names this agent in its own file. It does not prove a request really came from this agent, or that a particular deal is approved.", "被列出只表示那个网站在自己的文件里公开点名了这个智能体，不能证明某个请求确实来自它，也不能证明某笔交易已获批准。")}</p></section>"""


def cite_block(agent_id):
    """What an agent adds to its card's capabilities.extensions to link its own profile (agent_score.citation)."""
    return {
        "uri": S.EXT_URI,
        "description": "Public profile on Synthfide / Synthfide 上的公开档案",
        "required": False,
        "params": {"profile": f"{S.PROFILE_PREFIX}{agent_id}/"},
    }


def code_box(key, label, code):
    """Something to copy: what it is and the button on top, the text below. / 可复制的内容：上面是说明和按钮，下面是正文。"""
    return (
        f'<div class="prompt code"><div class="bar"><b>{label}</b><button class="copy" type="button" data-copy="{key}">{T("Copy", "复制")}</button></div>'
        f'<pre class="codeblk" id="{key}">{escape(code, quote=False)}</pre></div>'
    )


def cite_section(p):
    """For the agent's owner: the block with this profile's link filled in, and a copy button."""
    if p["identity"].get("citation") == "cited":
        return f'<p class="muted">{T("Its card links this profile.", "它的名片已经链接了这个档案。")}</p>'
    return (
        f'<details class="cite"><summary>{T("Is this your agent? Link this profile from its card", "这是你的智能体？在名片里链接这个档案")}</summary>'
        f'<p class="muted">{T("Put this in the card's capabilities.extensions. Agents that read the card then find this profile. A signed card has to be signed again after you add it; if you cannot sign it again, leave it out for now.", "放进名片的 capabilities.extensions，读到名片的智能体就能找到这个档案。已签名的名片加上后需要重新签名再发布；不能重新签名就先不要加。")}</p>'
        f"{code_box('citeblock', 'capabilities.extensions', json.dumps(cite_block(p['id']), ensure_ascii=False, indent=2))}</details>"
    )


def card_link(url):
    if R.HIDDEN_RE.match(url or ""):
        return T("address not shown (it may hold private information)", "地址不显示（可能带有私密信息）")
    return f'<a href="{escape(url)}" rel="nofollow noopener">{escape(url)}</a>'


def reach_section(p):
    """How to reach it: read live when the page opens (mcp.js), because addresses are given only while the
    check is recent and the card was read. Plain words only."""
    head = f"<h2>{T('How to reach it', '怎么联系它')}</h2>"
    if not p.get("key"):
        return f'<section id="reach">{head}<p class="muted">{T("Its card address is not shown, so its contact addresses are not either. Look it up by its website.", "它的名片地址不公开，所以联系地址也不显示。请用它的网站查询。")}</p></section>'
    return (
        f'<section id="reach" data-agent="synthfide:{escape(p["key"])}">{head}'
        f'<div class="reachout" aria-live="polite"><p class="muted">{T("Checking now…", "正在查询……")}</p></div>'
        f'<noscript><p class="muted">{T("Turn on JavaScript to see its contact addresses.", "打开 JavaScript 后可以看到联系地址。")}</p></noscript></section>'
    )


def deleg_form(card=None):
    """The check that the live endpoint answers (mcp.js). With a card, only the website is asked for."""
    agent = (
        f'<input type="hidden" name="agent" value="{escape(card)}">'
        if card
        else f'<label>{T("The agent's card address", "智能体的名片地址")}<input name="agent" required maxlength="512" placeholder="https://agents.vendor.com/.well-known/agent-card.json"></label>'
    )
    return (
        f'<form id="delegform" class="delegform" autocomplete="off"><label>{T("The website it says it acts for (from your own records, not from the agent)", "它说代表的网站（用你自己记录里的，不要用它给的）")}'
        f'<input name="principal" required maxlength="253" placeholder="acme.com"></label>{agent}'
        f'<label>{T("What it wants to do (optional)", "它想做什么（可选）")}<input name="action" maxlength="40" placeholder="purchase"></label>'
        f'<button class="btn p" type="submit">{T("Check", "查询")}</button></form><div id="delegout" aria-live="polite"></div>'
    )


def agent_page(p, root):
    t = p["transparency"]
    rows = "".join(
        f'<tr><td>{T(*PLAIN.get(c["id"], S.LABELS[c["id"]]))}</td><td class="c">{c["points"]}</td><td class="c">{badge(c["status"])}</td>'
        f'<td class="ev">{evidence_text(c["evidence"], c["id"])}</td></tr>'
        for c in t["checks"]
    )
    i, co, re_ = p["identity"], p["continuity"], p["reliability"]
    obs = re_["observed_days_30d"] or 0
    up = round(re_["availability_30d"] * obs) if re_["availability_30d"] is not None else None
    av = (
        T(f"reachable on {up} of {obs} days checked", f"已检查 {obs} 天，其中 {up} 天可访问")
        if up is not None and obs
        else T("shown after a few days of checks", "检查几天后显示")
    )
    unk = T("no info yet", "暂无信息")
    evs = (
        "".join(
            f"<li><code>{escape(e['date'])}</code> {T(*EVENT.get(e['type'], (escape(e['type']), escape(e['type']))))}</li>"
            for e in co["events"]
        )
        or f"<li>{T('No changes recorded yet.', '还没有记录到变化。')}</li>"
    )
    score = t["score"] if t["score"] is not None else "—"
    tips = "".join(
        f"<li>{T(escape(x['en']), escape(x['zh']))} {f'<b>+{x["gain"]}</b>' if x['gain'] else ''}</li>"
        for x in t["tips"][:6]
    )
    body = f'''
<section class="mhero"><div class="tag plain">{T("Check another agent", "查对方")} · {escape(p["id"])}</div>
<h1>{escape(p["name"] or p["id"])}</h1>
{summary(p)}
<p class="sub">{escape(p["description"])}</p>
<p class="muted">{T("Card", "卡片")}: {card_link(p["url"])} · {T("checked", "检查于")} {escape((p["checked_at"] or "")[:16].replace("T", " "))}{" UTC" if p["checked_at"] else ""}</p></section>
<section id="is"><h2>{T("Who it is", "它是谁")}</h2><div class="grid5">
<div class="card c-score"><h3>{T("Transparency", "透明度")}</h3><p class="bignum">{score}<small> / 100</small></p><p>{T(f"{t['passed']} of {t['total']} checks verified", f"{t['total']} 项中 {t['passed']} 项已核实")}</p></div>
<div class="card c-id"><h3>{T("Identity", "身份")}</h3><p>{T("Card linked to its domain", "卡片与域名关联")}: <b>{W(i["domain_claim"])}</b><br>{T("Card signature", "卡片签名")}: <b>{W(i["card_signature"])}</b></p></div>
<div class="card"><h3>{T("Continuity", "连续性")}</h3><p>{T("First seen", "首次观察")}: <b>{escape(co["first_seen"]) if co["first_seen"] else T("not yet", "暂无")}</b><br>{T("Changes found by daily checks, 30 days", "30 天内每日检查发现的变化")}: <b>{co["changes_30d"]}</b></p></div>
<div class="card"><h3>{T("Reliability", "可用性")}</h3><p>{T("Reachable at the last check", "最近一次检查时可访问")}: <b>{T("yes", "是") if re_["reachable"] is True else T("no", "否") if re_["reachable"] is False else unk}</b><br>{T("Last 30 days", "近 30 天")}: <b>{av}</b></p></div>
<div class="card"><h3>{T("Reputation", "口碑")}</h3><p>{T("Resolved disputes", "已裁决纠纷")}: <b>{unk}</b><br><small>{T(p["reputation"]["note"]["en"], p["reputation"]["note"]["zh"])}</small></p></div>
{O.card_html(p.get("usage_30d"), T, escape)}</div>
<h3>{T("Checks", "检查项")}</h3><table class="rules"><thead><tr><th>{T("Check", "检查项")}</th><th class="c">{T("Points", "分值")}</th><th class="c">{T("Status", "状态")}</th><th class="ev">{T("Evidence", "证据")}</th></tr></thead><tbody>{rows}</tbody></table>
{f'<h3>{T("How to improve", "怎样改进")}</h3><ul class="fine">{tips}</ul>' if tips else ""}
<h3>{T("Identity history", "身份变更记录")}</h3><ul class="fine">{evs}</ul></section>
{sent_section(p, root)}
{reach_section(p)}
<section class="tail">{cite_section(p)}<p class="muted">{T("Raw data, also for agents", "原始数据（也供智能体读取）")}: <a href="{root}agents/api/{escape(p["id"])}.json">/agents/api/{escape(p["id"])}.json</a></p>
<p class="report-wrong">{T("Something on this page looks wrong?", "页面上的信息有误？")} <button type="button" class="fblink" data-fb-wrong-agent="{escape(p["id"])}">{T("Tell us", "告诉我们")}</button></p></section>'''
    return page(
        f"{p['name'] or p['id']} · Agent profile · Synthfide",
        f"Public identity, continuity and transparency facts for the A2A agent {p['id']}.",
        body,
        root,
        p["page"],
    )


def rules_table():
    return "".join(f"<tr><td>{T(en, zh)}</td><td>{pts}</td></tr>" for _, pts, en, zh in S.CHECKS)


def list_path(n):
    return "agents/" if n == 1 else f"agents/page/{n}/"


def write_lists(out, profiles, n_hosts):
    base = os.path.join(out, "agents")
    records = [
        [
            p["id"],
            p["name"],
            p["provider"],
            p.get("url"),
            p["transparency"]["score"],
            p["identity"]["domain_claim"],
            p["identity"]["card_signature"],
            p["continuity"]["first_seen"],
        ]
        for p in profiles
    ]
    write(os.path.join(base, "api", "filter.json"), json.dumps(records, ensure_ascii=False, separators=(",", ":")))
    for n in range(1, max(1, (len(profiles) + 99) // 100) + 1):
        path = list_path(n)
        html = index_page(profiles, "../" * path.count("/"), n_hosts, n)
        write(os.path.join(out, path, "index.html"), html)


def index_page(profiles, root, n_hosts, n=1):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    # highest scores first: the list is sorted before this page is built; a short name keeps the examples on one line
    tries = [(p["id"], p["name"]) for p in profiles if p["name"] and len(p["name"]) <= 24][:3]

    # Public IDs are ASCII from card URLs of at most 512 bytes (longer
    # paths get short IDs). Only the href needs the full ID. Each displayed
    # field adds at most 80 * 6 bytes even with HTML entities.
    def display(value):
        return escape(value[:80] + ("…" if len(value) > 80 else ""))

    pages = (len(profiles) + 99) // 100
    pagination = MB.directory.pager(n, pages, lambda i: root + list_path(i) + "#alist", T)
    rows = "".join(
        f'<tr><td><a href="{root}agents/a/{escape(p["id"])}/">{display(p["name"] or p["id"])}</a><br><code>{display(p["id"])}</code></td>'
        f"<td>{p['transparency']['score'] if p['transparency']['score'] is not None else T('pending', '待定')}</td><td>{W(p['identity']['domain_claim'])}</td><td>{W(p['identity']['card_signature'])}</td><td>{escape(p['continuity']['first_seen']) if p['continuity']['first_seen'] else T('not yet', '暂无')}</td></tr>"
        for p in profiles[(n - 1) * 100 : n * 100]
    )
    body = f'''
<section class="mhero"><div class="tag">{T(f"{len(profiles):,} public agents · {n_hosts:,} sites checked · updated {now}", f"公开智能体 {len(profiles):,} 个 · 已检查站点 {n_hosts:,} 个 · 更新于 {now}")}</div>
<h1>{T("Check another agent: <em>who it is, who sent it</em>", '查对方：<em>它是谁，<span class="nw">谁派它来的</span></em>')}</h1>
<p class="sub">{T("When someone else’s agent contacts you, check it here first: who runs it, and which websites publicly say they sent it.", "别人的智能体来找你，先在这里查一查：谁在运营它，哪些网站说派了它。")}</p>
{search_box(root, T, agents=tries)}
<details class="fold" id="who"><summary>{T("Not on the list? Check who sent it by its card address", "名单里没有？用名片地址查谁派它来的")}</summary>{deleg_form()}<p class="muted">{T("Being listed only means the website publicly names the agent. It does not prove a request really came from it, or that a particular deal is approved.", "被列出只表示那个网站公开点名了这个智能体，不能证明某个请求确实来自它，也不能证明某笔交易已获批准。")}</p></details>
{get_id_line(T)}</section>
<section id="agent" class="agent"><div><div class="eyebrow" aria-hidden="true">Agent</div><h2>{T("Send this to your agent", "发给你的智能体")}</h2><p class="lead">{T("Paste it into your agent's chat. It will check other agents before it connects or shares data.", "粘贴到智能体的对话框，它会在连接或提供数据前先查一查对方。")}</p></div>
<div class="prompt"><div class="bar"><b>{T("Text to send", "要发的话")}</b><button class="copy" type="button" data-copy-lang="agent-prompt">{T("Copy", "复制")}</button></div><blockquote id="agent-prompt-en" lang="en">{escape(AGENT_PROMPT_EN)}</blockquote><blockquote id="agent-prompt-zh-CN" lang="zh-CN">{escape(AGENT_PROMPT_ZH)}</blockquote></div></section>
<section><h2>{T("Agents", "智能体")}</h2>
<input class="list-filter" type="search" id="agent-filter" aria-controls="alist" autocomplete="off" aria-label="Filter this list" placeholder="Filter this list" data-en="Filter this list" data-zh="在名单里筛选">
<table class="rules" id="alist"><thead><tr><th>{T("Agent", "智能体")}</th><th>{T("Transparency", "透明度")}</th><th>{T("Belongs to its website", "属于它的网站")}</th><th>{T("Signed card", "身份签名")}</th><th>{T("First seen", "首次观察")}</th></tr></thead><tbody>{rows}</tbody></table><div class="pager" id="apager" aria-live="polite">{pagination}</div></section>
<section id="how"><h2>{T("How it works", "规则说明")}</h2>
<table class="rules"><thead><tr><th>{T("Check", "检查项")}</th><th>{T("Points", "分值")}</th></tr></thead><tbody>{rules_table()}</tbody></table>
<ul class="fine">
<li>{T("Transparency score = points earned ÷ points of completed, applicable checks × 100, shown once 80% of the applicable points are checked. A check we could not complete is shown as pending and never counts against an agent.", "透明度分 = 已获得分值 ÷ 已完成且适用的检查总分值 × 100，已检查分值达到 80% 后才公布。暂未完成的检查只标为待检查，不算作不足。")}</li>
<li>{T("Identity, continuity, reliability and reputation are shown side by side and never added into one number. Where there is no evidence, it says “no info yet”.", "身份、连续性、可用性和口碑分栏展示，不合成一个总分。没有证据就写“暂无信息”。")}</li>
<li>{T("A signature counts only when its key set (jku) is published on the card's own domain.", "只有密钥集（jku）发布在卡片自己域名下的签名才算数。")}</li>
<li>{T("Every day we record each agent's name, provider, endpoints and signing keys, and whether its card is linked to its domain. Changes are listed on its profile; each day's record is hash-chained to the one before, so changing a past day breaks the chain that anyone can check.", "每天记录每个智能体的名称、提供方、服务端点、签名密钥，以及卡片是否与域名关联。变化列在档案页上；每天的记录用哈希链与前一天相连，改动过去某一天会使哈希链断开，任何人都能核对。")}</li>
<li>{T("Where we look: hosts of the official MCP Registry entries and agents/seeds.txt (add yours by pull request). We read public metadata only: no A2A calls and no tasks.", "收录范围：官方 MCP Registry 条目涉及的站点，以及 agents/seeds.txt（可提 PR 加入）。只读取公开元数据，不调用 A2A 接口、不下任务。")}</li>
<li>{T("Linking a card to its domain is one of the checks (8 points) and is free. Paying for any Synthfide service never adds points or changes the order.", "卡片与域名关联是检查项之一（8 分），免费完成。购买任何 Synthfide 服务都不会加分或改变排序。")}</li>
</ul></section>
<script>(function(){{var q=document.getElementById("agent-filter"),original=Array.from(document.querySelectorAll("#alist tbody tr")),pg=document.getElementById("apager"),N=100,page=0,hits=[];
var links=pg.innerHTML,loading=false,all=null;
var table=document.getElementById("alist"),tbody=table.querySelector("tbody");
function displayRows(part){{
  var words={json.dumps(WORD, ensure_ascii=False)};
  function safe(s){{var el=document.createElement("span");el.textContent=s;return el.innerHTML}}
  function display(s){{var chars=Array.from(s);return safe(chars.slice(0,80).join("")+(chars.length>80?"…":""))}}
  function word(k){{return words[k]?T(...words[k]):safe(k)}}
  var labels=table.querySelectorAll("thead th");
  tbody.replaceChildren();
  part.forEach(function(r){{
    var a=r.data,tr=document.createElement("tr");
    var fields=['<a href="{root}agents/a/'+a[0].split("/").map(encodeURIComponent).join("/")+'/">'+display(a[1]||a[0])+'</a><br><code>'+display(a[0])+'</code>',
      a[4]==null?T("pending","待定"):safe(a[4]),word(a[5]),word(a[6]),a[7]?safe(a[7]):T("not yet","暂无")];
    fields.forEach(function(value,i){{var td=document.createElement("td");td.innerHTML='<span class="tl" aria-hidden="true">'+labels[i].innerHTML+'</span>'+value;tr.append(td)}});
    tbody.append(tr)
  }})
}}
function T(en,zh){{return '<span lang="en">'+en+'</span><span lang="zh-CN">'+zh+'</span>'}}
function show(){{var pages=Math.max(1,Math.ceil(hits.length/N));page=Math.min(page,pages-1);
    if(!q.value.trim()){{tbody.replaceChildren(...original);pg.innerHTML=links;return}}
    displayRows(hits.slice(page*N,page*N+N))
  var n=hits.length.toLocaleString("en-US"),from=hits.length?page*N+1:0,to=Math.min(hits.length,page*N+N);
  pg.innerHTML='<span>'+T(from+"–"+to+" of "+n,"第 "+from+"–"+to+" 个，共 "+n+" 个")+'</span><span class="pbtn"><button type="button" data-p="-1"'+(page?'':' disabled')+'>'+T("Previous","上一页")+'</button><button type="button" data-p="1"'+(page<pages-1?'':' disabled')+'>'+T("Next","下一页")+'</button></span>'}}
pg.addEventListener("click",function(e){{var b=e.target.closest("[data-p]");if(!b||b.disabled)return;var d=b.getAttribute("data-p");page+=+d;show();document.getElementById("alist").scrollIntoView({{block:"start"}});var nb=pg.querySelector('[data-p="'+d+'"]');if(nb&&nb.disabled)nb=pg.querySelector("[data-p]:not([disabled])");if(nb)nb.focus({{preventScroll:true}})}});
document.getElementById("alist").classList.add("paged");
function ph(){{
  q.placeholder=q.dataset[document.documentElement.lang==="zh-CN"?"zh":"en"];
  q.setAttribute("aria-label",q.placeholder)
}}
new MutationObserver(ph).observe(document.documentElement,{{attributes:true,attributeFilter:["lang"]}});ph();
// a whole card address finds that card only (host in any case, path exact); names and websites match loosely
function nu(u){{var m=/^https?:\\/\\/([^\\/?#]+)([^?#]*)/i.exec(u||"");return m?"https://"+m[1].toLowerCase().replace(/:443$/,"")+(m[2]||"/"):""}}
q.addEventListener("input",function filter(){{
  if(q.value.trim() && !all){{
    if(loading)return;
    loading=true;pg.innerHTML=T("Searching all agents…","正在查询全部智能体…");
    return fetch("{root}agents/api/filter.json").then(function(r){{if(!r.ok)throw Error();return r.json()}}).then(function(records){{
      all=records.map(function(a){{
        var text=a.slice(0,4).join(" ").toLowerCase();
        return {{data:a,url:a[3],text:text}}
      }});
      filter()
    }}).catch(function(){{loading=false;pg.innerHTML=(q.value.trim()?T("Couldn’t load all agents. Try typing again.","名单加载失败，请重新输入。"):"")+links}});
  }}
  if(!q.value.trim()){{page=0;show();return}}
  var raw=q.value.trim(),rest=(/^(?:[a-z][a-z0-9+.-]*:)?\\/\\/[^\\/?#]*([\\s\\S]*)$/i.exec(raw)||[])[1],card=(rest!==undefined&&rest!==""&&rest!=="/")||/\\.well-known|\\.json(?:$|[?#])/i.test(raw)?(/^https:\\/\\/[^\\/?#@]+\\/[^?#]*$/i.test(raw)?nu(raw):"-"):"";var v=q.value.trim().toLowerCase().replace(/^https?:\\/\\//,"").replace(/^www\\./,"").replace(/:443(?=\\/|$)/,"").replace(/\\/\\.well-known\\/agent(-card)?\\.json$/,"").replace(/\\.json$/,"").replace(/\\/+$/,"");hits=card?all.filter(function(r){{return nu(r.url)===card}}):v?all.filter(function(r){{return r.text.indexOf(v)>=0}}):all;page=0;show();
}});
show();
var w=document.getElementById("who");
function openWho(){{
  if(!w||(location.hash!=="#who"&&(location.hash||!new URLSearchParams(location.search).has("card"))))return;
  w.classList.add("on");w.open=true;w.scrollIntoView();
  var card=new URLSearchParams(location.search).get("card");
  if(card&&/^https:\\/\\/[^\\s@?#]+\\/[^?#]*\\.json$/i.test(card))w.querySelector('[name=agent]').value=card;
}}
window.addEventListener("hashchange",openWho);openWho();
}})();</script>'''
    return page(
        "Check another agent · 查对方 · Synthfide",
        "Who an AI agent is and who sent it: identity, changes and the websites that publicly list it, before your agent works with it.",
        body,
        root,
        SITE + "/" + list_path(n),
    )


def ext_page(root):
    """https://synthfide.com/agents/ext/profile/v1/: what the card extension means, for people and for agents."""
    body = f"""
<section class="mhero"><div class="tag">{T("Card extension", "名片扩展")}</div>
<h1>{T("A link to the agent's public profile", "指向智能体<wbr>公开档案的链接")}</h1>
<p class="sub">{T("An agent card can carry this entry in capabilities.extensions. It links the agent's public profile on Synthfide.", "智能体名片可以在 capabilities.extensions 里放这一项，用来链接它在 Synthfide 上的公开档案。")}</p></section>
<section><h2>{T("The entry", "写法")}</h2>
<pre class="codeblk">{escape(json.dumps(cite_block("<id>"), ensure_ascii=False, indent=2))}</pre>
<ul class="fine">
<li>{T("It is only a link. It holds no score or result, adds no points and changes no result.", "它只是一个链接，不含分数或结论，不加分，也不改变任何结论。")}</li>
<li>{T("An agent that reads it looks the agent up with the card address it actually fetched (check_agent or https://mcp.synthfide.com/agent), and never trusts the link alone.", "读到它的智能体要用自己实际取到的名片地址去查（check_agent 或 https://mcp.synthfide.com/agent），不能只凭这个链接相信对方。")}</li>
<li>{T("It counts as linked only when the profile is the one for this exact card address. A link to another profile is shown on the profile as a reason to take a closer look.", "只有链接的档案正是这张名片地址的档案时才算已链接；链接到别的档案会在档案上标为需要留意。")}</li>
<li>{T("A signed card has to be signed again after the entry is added.", "已签名的名片加上这一项后需要重新签名。")}</li>
</ul></section>"""
    return page(
        "Card extension: profile link · Synthfide",
        "The Synthfide profile link for A2A agent cards.",
        body,
        root,
        f"{SITE}/agents/ext/profile/v1/",
    )


CLAIM_FILE = """{
  "agents": ["https://your-domain/.well-known/agent-card.json"]
}"""
DELEGATES_FILE = """{
  "delegates": [
    {
      "agent": "https://agents.vendor.com/.well-known/agent-card.json",
      "declared_actions": ["quote", "purchase"],
      "expires_at": "2027-07-01T00:00:00Z"
    }
  ]
}"""


def verify_page(root):
    body = f"""
<section class="mhero">{no_website(root, T)}<div class="tag">{T(*VERIFY[1:])}</div>
<h1 class="whole">{T("Stop others posing as <em>your company's agent</em>", "防止别人冒充<em>贵公司的智能体</em>")}</h1>
<p class="sub lines">{T("<span>Put one small file on your website, so anyone can tell which is real.</span><span>Companies and individuals alike: all you need is your own website.</span>", "<span><i>在官网放一个小文件，</i><i>别人就能查到哪个才是真的。</i></span><span><i>公司或个人都行，</i><i>只要有自己的网站。</i></span>")}</p></section>
<section><h2>{T("The file", "文件内容")}</h2>
<p class="muted">{T("Serve this JSON at", "把下面的 JSON 放在")} <code>https://your-domain/.well-known/synthfide.json</code></p>
{code_box("claimfile", "synthfide.json", CLAIM_FILE)}
<ul class="fine">
<li>{T("It takes effect with the next daily check.", "放好后，下一次每日检查时生效。")}</li>
<li>{T("Serve it from the card's own host or its registrable domain (for agent.example.com: agent.example.com or example.com).", "放在卡片所在的主机名或其注册域名下（例如 agent.example.com 的卡片可以放在 agent.example.com 或 example.com）。")}</li>
<li>{T('The same file can also hold your MCP claim: {"servers": [...]}.', '同一个文件也可以放 MCP 认领：{"servers": [...]}。')}</li>
<li>{T("Linking is free and earns the domain check (8 points). Paying for any Synthfide service never adds points.", "关联免费，可获得域名检查项的 8 分。购买任何 Synthfide 服务都不会加分。")}</li>
</ul></section>
<section id="submit"><h2>{T("Not found yet? Add your card", "还查不到？提交智能体名片")}</h2>
<p class="sub">{T("Give the address of your agent card. It joins the check queue; once checked, it gets a public profile.", "填入智能体名片地址，它会加入检查队列；检查后会生成公开档案。")}</p>
<form id="submitform" class="delegform" autocomplete="off"><label>{T("Card address", "名片地址")}<input name="agent_card_url" required maxlength="500" placeholder="https://your-domain/.well-known/agent-card.json"></label>
<button class="btn p" type="submit">{T("Add to the check queue", "加入检查队列")}</button></form><div id="submitout" aria-live="polite"></div></section>
<section id="cite"><h2>{T("Link your profile from your card", "在名片里链接公开档案")}</h2>
<p class="sub">{T("Other agents that read your card then find your profile. Copy the block from your profile page (its link is filled in), and put it in your card's capabilities.extensions.", "别的智能体读到名片，就能找到公开档案。在档案页复制这段（链接已填好），放进名片的 capabilities.extensions。")}</p>
<pre class="codeblk">{escape(json.dumps(cite_block("your-domain"), ensure_ascii=False, indent=2))}</pre>
<ul class="fine"><li>{T("A signed card has to be signed again after you add it. If you cannot sign it again, leave it out for now.", "已签名的名片加上后需要重新签名再发布；不能重新签名就先不要加。")}</li>
<li>{T("It is only a link: it adds no points and changes no result.", "这只是一个链接：不加分，也不改变任何结论。")}</li></ul></section>
<section id="list"><h2>{T("Have your own agents? List them on your website", "有自己的智能体？在自己的网站上列出它们")}</h2>
<p class="muted">{T("Serve this JSON at", "把下面的 JSON 放在")} <code>https://your-domain/.well-known/synthfide.json</code></p>
{code_box("delegfile", "synthfide.json", DELEGATES_FILE)}
<ul class="fine">
<li>{T("Serve it from the exact domain your partners know, over https, with status 200 and no redirect. Parent and child domains are not read.", "放在合作方已知的那个域名下，使用 https，直接返回 200，不要跳转。不会读取上级或下级域名。")}</li>
<li>{T("agent: the Agent Card URL (https, no query or fragment). declared_actions: up to 20 words of a-z 0-9 _ . : - . expires_at: optional, an RFC 3339 time or a date (the listing ends with that UTC day). Up to 50 agents.", "agent：智能体名片地址（https，不带查询参数和片段）。declared_actions：最多 20 个词，只用 a-z 0-9 _ . : -。expires_at：可选，RFC 3339 时间或日期（日期表示到当天 UTC 结束时失效）。最多 50 个智能体。")}</li>
<li>{T("To end a listing, remove the entry and keep the file: an empty list is recorded as removed.", "要结束某条声明，删除这一项并保留文件即可：列表中移除的条目会被记录为“已移除”。")}</li>
<li>{T("The same file can hold your MCP and agent claims (servers, agents).", "同一个文件也可以放 MCP 和智能体认领（servers、agents）。")}</li>
</ul></section>
<section id="agent" class="agent"><div><div class="eyebrow" aria-hidden="true">Agent</div><h2>{T("Let your coding agent do it", "交给编程智能体来做")}</h2></div>
<div class="prompt"><div class="bar"><b>prompt</b><button class="copy" type="button" data-copy-lang="claim-prompt">{T("Copy", "复制")}</button></div><blockquote id="claim-prompt-en" lang="en">{escape(CLAIM_PROMPT_EN)}</blockquote><blockquote id="claim-prompt-zh-CN" lang="zh-CN">{escape(CLAIM_PROMPT_ZH)}</blockquote></div></section>"""
    return page(
        "Stop others posing as your company's agent · 防止别人冒充贵公司的智能体 · Synthfide",
        "Put one small file on your official website, and anyone can look up which agent is really yours.",
        body,
        root,
        SITE + "/agents/verify/",
    )


def delegation_page(root):
    """The old address of the "who sent it" check, which now lives on every profile and on /agents/."""
    to = root + "agents/#who"
    body = f'''<section class="mhero"><h1>{T("This check moved", "这个查询搬家了")}</h1>
<p class="sub">{T("Who sent an agent is now part of Check another agent.", "“谁派它来的”现在是“查对方”的一部分。")} <a href="{to}">{T("Go there ›", "去那里 ›")}</a></p></section>'''
    return page(
        "Check another agent · 查对方 · Synthfide",
        "Who sent an agent is now part of Check another agent.",
        body,
        root,
        SITE + "/agents/",
        head=f'<meta http-equiv="refresh" content="0; url={to}">',
    )


def listed_by(hdir):
    """{card URL: [websites that publicly list it]} from the newest day of the signed delegation record
    (mcp-score/delegations.py). Only a record that verifies is used: one that does not (None) makes profiles say it cannot be checked now."""
    if not hdir or not os.path.isdir(hdir):
        return {}  # no day recorded yet: no website is known to list any agent
    if not os.path.exists(os.path.join(hdir, "manifest.jsonl")):
        return None if AH.H.leftovers(hdir) else {}  # files without a manifest are damage, never an empty record
    if not os.path.isfile(os.path.join(hdir, "latest.json.gz")):
        return None
    if AH.H.verify(hdir):
        print("delegation record does not verify: not shown", file=sys.stderr)
        return None
    out = {}
    for dom, rec in sorted((AH.H._read_gz(os.path.join(hdir, "latest.json.gz")) or {}).items()):
        for card, e in sorted((rec.get("agents") or {}).items()):
            e = e if isinstance(e, dict) else {}
            out.setdefault(card, []).append(
                {
                    "website": dom,
                    "actions": list(e.get("declared_actions") or [])[:20],
                    "expires_at": e.get("expires_at"),
                    "observed_at": rec.get("list_seen_at"),
                    "evidence": f"https://{dom}/.well-known/synthfide.json",
                }
            )
    return out


CONTACT_DAYS = 3  # as the live check: a reading older than this gives no address to connect to


def contact_ok(s, h, now):
    """Contact addresses are published only from the newest reading that worked: this reading was read, no attempt
    the history recorded since has failed, the history holds no newer reading, and it is at most CONTACT_DAYS old."""
    h = h if isinstance(h, dict) else {}
    rc, ra = s.get("checked_at") or "", s.get("attempted_at") or s.get("checked_at") or ""
    if s.get("reachable") is not True or not rc or (h.get("checked_at") or "") > rc:
        return False
    if h.get("reachable") is False and (h.get("attempted_at") or "") >= ra:
        return False
    try:
        age = now - datetime.strptime(rc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return age <= timedelta(days=CONTACT_DAYS)


def outputs(i):
    return ("api/" + i + ".json", "a/" + i + "/index.html")


def shadowed(i, ids):
    """True when a file another id writes would have to be a folder for this id (api/example.com/a.json for
    example.com/a.json/b; a/example.com/a/index.html for example.com/a/index.html): the deeper one is left out,
    so the build never fails on the pair."""
    files = {f for j in ids if j != i for f in outputs(j)}
    return any("/".join(f.split("/")[:k]) in files for f in outputs(i) for k in range(2, f.count("/") + 1))


def suggestions(rows):
    """Use the same order and complete profile IDs as the published directory."""
    data = json.dumps({"agents": [[row[0], row[1]] for row in rows]}, ensure_ascii=False, separators=(",", ":"))
    site_check.check_suggestion_size(data.encode("utf-8"))
    return data


def main(sig_path, out, history_dir=None, psl_path=None, hosts_checked=None, outcomes_dir=None, delegations_dir=None):
    psl = C.load_psl(psl_path) if psl_path and os.path.exists(psl_path) else None
    reg = (lambda h: C.registrable(h, psl)) if psl else (lambda h: h)  # noqa: E731  no list: no cross-host trust
    sigs = json.load(open(sig_path))
    bad = (
        AH.H.verify(history_dir)
        if history_dir and (os.path.exists(os.path.join(history_dir, "manifest.jsonl")) or AH.H.leftovers(history_dir))
        else []
    )
    if bad:  # profiles carry the history's facts: never publish them from a history that does not verify
        raise SystemExit("history does not verify: " + "; ".join(bad[:5]))
    ctx = AH.context(history_dir) if history_dir else {}
    latest = AH.H._read_gz(os.path.join(history_dir, "latest.json.gz")) or {} if history_dir else {}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    gone = AH.removed_ids(history_dir) if history_dir else {}
    rm = AH.removals(history_dir) if history_dir else {}
    profiles, kept_removed = [], 0
    perm = (AH.ever_verified(history_dir) | AH.acknowledged_ids(history_dir)) if history_dir else set()
    today_t = datetime.now(timezone.utc)
    usage = O.latest(outcomes_dir)
    sent = listed_by(delegations_dir)
    seen_ids = A.by_id(sigs)
    for i, s in seen_ids.items():
        if not ID_RE.match(i) or A.agent_id(s.get("url")) != i:
            print("skipped id", repr(i)[:120], file=sys.stderr)
            continue
        if i not in latest and AH.still_removed(s, rm.get(i)):
            kept_removed += 1  # an old reading of a card removed since (a restored cache): not published
            continue
        try:
            profiles.append(profile(s, ctx.get(i), reg, latest.get(i), today, gone.get(i)))
            if not contact_ok(s, latest.get(i), today_t):
                profiles[-1]["endpoints"] = []
            if i in perm:  # the running list of confirmations decides, as the live check and the note do
                profiles[-1]["acknowledged"] = True
            profiles[-1]["continuity"] = R.hide_all(profiles[-1]["continuity"])  # events written by older versions too
            profiles[-1]["usage_30d"] = usage.get("agent:" + i)
            profiles[-1]["listed_by"] = None if sent is None else sent.get(s.get("url"), [])
        except Exception as e:  # one bad record never stops the build
            print("skipped", i, type(e).__name__, file=sys.stderr)
    profiles.sort(key=lambda p: (-(p["transparency"]["score"] or -1), p["id"]))
    base = os.path.join(out, "agents")
    done = []
    ids = {p["id"] for p in profiles}
    clashes = 0
    for p in profiles:
        if shadowed(p["id"], ids):
            print("skipped path", p["id"], file=sys.stderr)
            clashes += 1  # left out on purpose: not a failed build
            continue
        for d in ("api", "a"):  # every output path stays under OUT/agents/<d>/
            real = os.path.realpath(os.path.join(base, d, p["id"]))
            if not real.startswith(os.path.realpath(os.path.join(base, d)) + os.sep):
                raise SystemExit("unsafe id " + p["id"])
        try:  # render first, then write both files: a profile is published whole or not at all
            html = agent_page(p, "../" * (2 + p["id"].count("/")) + "../")
            data = json.dumps(p, ensure_ascii=False)
        except Exception as e:
            print("skipped page", p["id"], type(e).__name__, file=sys.stderr)
            continue
        files = [
            (os.path.join(base, "api", p["id"] + ".json"), data),
            (os.path.join(base, "a", p["id"], "index.html"), html),
        ]
        if p.get("key"):  # a copied note names the card by this code: the code leads to the profile, nothing else
            files.append((os.path.join(base, "api", "k", p["key"] + ".json"), json.dumps({"id": p["id"]})))
        written = []
        try:
            for f, v in files:
                written.append(f)  # before the write: a file left half written is removed too
                write(f, v)
        except OSError as e:  # a profile is published whole or not at all
            for f in written:
                if os.path.isfile(f):
                    os.remove(f)
            print("skipped write", p["id"], type(e).__name__, file=sys.stderr)
            continue
        done.append(p)
    profiles = done
    if len(profiles) < (len(seen_ids) - kept_removed - clashes) * 0.9:
        raise SystemExit(
            f"only {len(profiles)} of {len(seen_ids) - kept_removed - clashes} profiles built: build stopped, nothing published"
        )
    idx = {
        "rules": S.RULES_VERSION,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fields": ["id", "name", "provider", "score", "domain_claim", "card_signature", "first_seen"],
        "agents": [
            [
                p["id"],
                p["name"],
                p["provider"],
                p["transparency"]["score"],
                p["identity"]["domain_claim"],
                p["identity"]["card_signature"],
                p["continuity"]["first_seen"],
            ]
            for p in profiles
        ],
    }
    write(os.path.join(base, "api", "suggest.json"), suggestions(idx["agents"]))
    write(os.path.join(base, "api", "index.json"), json.dumps(idx, ensure_ascii=False))
    ack = (
        {i for i, r in latest.items() if isinstance(r, dict) and r.get("acknowledged")}
        | {i for i, r in gone.items() if isinstance(r, dict) and r.get("acknowledged")}
        | {p["id"] for p in profiles if p["acknowledged"]}
        | perm
    )  # removed ones too, and old records
    write(
        os.path.join(base, "api", "acknowledged.json"), json.dumps({"ids": sorted(ack)})
    )  # read by the note for the other agent
    write(
        os.path.join(base, "api", "manifest.json"),
        json.dumps({"rules": S.RULES_VERSION, "data_as_of": AH.data_as_of(sigs), "agents": len(profiles)}),
    )
    write_lists(out, profiles, hosts_checked or len(sigs))
    write(os.path.join(base, "verify", "index.html"), verify_page("../../"))
    write(os.path.join(base, "ext", "profile", "v1", "index.html"), ext_page("../../../../"))
    write(os.path.join(base, "delegation", "index.html"), delegation_page("../../"))
    with open(os.path.join(HERE, "agents.css"), encoding="utf-8") as f:
        write(os.path.join(base, "agents.css"), f.read())
    with open(os.path.join(HERE, "dawn.css"), encoding="utf-8") as f:
        write(os.path.join(base, "dawn.css"), f.read())
    bad = site_check.check(out)  # integrity: the same check the site job runs before it copies a build
    if bad:
        raise SystemExit("incomplete build: " + "; ".join(bad[:5]))
    print("agent profiles:", len(profiles))
    return profiles


if __name__ == "__main__":
    a = sys.argv
    opt = lambda k: a[a.index(k) + 1] if k in a else None  # noqa: E731
    main(
        a[1], a[2], opt("--history"), opt("--psl"), outcomes_dir=opt("--outcomes"), delegations_dir=opt("--delegations")
    )
