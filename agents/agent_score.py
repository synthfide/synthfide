"""Agent Transparency Score (12 checks, same scoring rules as the MCP Transparency Score) and the
five-part public profile: transparency, identity, continuity, reliability, reputation.

Statuses: pass, fail, na (not applicable, removed from the total), unknown (not checked yet; shown as
pending, never counted against the agent). Score = earned / completed applicable points x 100, shown
once completed checks cover 80% of the applicable points.
"""

import re
import hashlib
import json
import urllib.parse

import agent_card as A
import reach as R

RULES_VERSION = "agents-1.0"
PASS, FAIL, NA, U = "pass", "fail", "na", "unknown"
CHECKS = [  # id, points, English, Chinese
    ("card", 10, "Agent Card served over HTTPS at a public address", "通过 HTTPS 在公开地址提供 Agent Card"),
    ("schema", 10, "Card has every field the A2A specification requires", "卡片包含 A2A 规范要求的全部字段"),
    ("interfaces", 8, "Protocol binding and version declared for each interface", "每个接口都声明了协议绑定和版本"),
    ("https", 8, "Every service endpoint uses HTTPS", "所有服务端点都使用 HTTPS"),
    ("skills", 8, "Skills described (id, name, description, tags)", "技能有完整说明（编号、名称、描述、标签）"),
    ("auth", 10, "Authentication requirements declared", "声明了鉴权要求"),
    ("provider", 8, "Provider organization and website declared", "声明了提供方组织和网站"),
    ("docs", 8, "Documentation link reachable", "文档链接可以访问"),
    (
        "security",
        6,
        "Security contact published (RFC 9116 security.txt)",
        "公开了安全联系方式（RFC 9116 security.txt）",
    ),
    ("provider_site", 6, "Provider website on the same domain as the card", "提供方网站与卡片在同一域名"),
    (
        "signature",
        10,
        "Card signature verified with a key from the card's own site",
        "卡片签名已用其自身站点公布的密钥验证",
    ),
    ("domain_claim", 8, "Card linked to its domain in synthfide.json", "卡片已在 synthfide.json 中与域名关联"),
]
POINTS = {c[0]: c[1] for c in CHECKS}
LABELS = {c[0]: (c[2], c[3]) for c in CHECKS}
TIPS = {
    "schema": ("Add the missing required fields: {x}", "补上缺少的必填字段：{x}"),
    "interfaces": (
        "Declare protocolBinding and protocolVersion for every interface",
        "为每个接口声明 protocolBinding 和 protocolVersion",
    ),
    "https": ("Serve every interface over HTTPS", "所有接口改用 HTTPS"),
    "skills": ("Give every skill an id, name, description and tags", "给每个技能补上编号、名称、描述和标签"),
    "auth": (
        "Declare securitySchemes (and securityRequirements) in the card",
        "在卡片中声明 securitySchemes（以及 securityRequirements）",
    ),
    "provider": (
        "Add provider.organization and an https provider.url",
        "补上 provider.organization 和 https 的 provider.url",
    ),
    "docs": ("Add a reachable https documentationUrl", "补上可以访问的 https documentationUrl"),
    "security": (
        "Publish /.well-known/security.txt with Contact and a current Expires",
        "发布含 Contact 和有效 Expires 的 /.well-known/security.txt",
    ),
    "provider_site": (
        "Point provider.url to a page on the card's own domain",
        "让 provider.url 指向卡片所在域名的页面",
    ),
    "signature": (
        "Sign the card (A2A section 8.4) and publish the key set (jku) on your own site",
        "按 A2A 第 8.4 节给卡片签名，并在自己的站点发布密钥集（jku）",
    ),
    "domain_claim": (
        'Add the card URL to /.well-known/synthfide.json: {"agents": ["<card url>"]}',
        '在 /.well-known/synthfide.json 中加入卡片地址：{"agents": ["<卡片地址>"]}',
    ),
}

ADDR = re.compile(r"^0x[0-9a-fA-F]{40}$")
CAIP2 = re.compile(r"^[-a-z0-9]{3,8}:[-_a-zA-Z0-9]{1,32}$")
ACCOUNT = re.compile(r"^[-.%a-zA-Z0-9]{1,128}$")  # CAIP-10 account address characters
MAX_PAYEES = 20


def _https(u):
    try:
        return isinstance(u, str) and u.startswith("https://") and bool(urllib.parse.urlsplit(u).hostname)
    except ValueError:
        return False


def _host(u):
    try:
        return A.clean_host(urllib.parse.urlsplit(u).hostname)
    except Exception:
        return None


def payee_key(p):
    """'network|address' for a well-formed CAIP-2 network and account address, else None.
    EVM (eip155) addresses must be 0x + 40 hex and are lower-cased; nothing else changes case."""
    if not isinstance(p, dict) or not isinstance(p.get("network"), str) or not isinstance(p.get("address"), str):
        return None
    net, addr = p["network"].strip(), p["address"].strip()
    if not CAIP2.match(net) or not ACCOUNT.match(addr):
        return None
    if net.startswith("eip155:"):
        if not ADDR.match(addr):
            return None
        addr = addr.lower()
    return f"{net}|{addr}"


def _payees(lst, given=True):
    """Sorted keys, or None when the list is malformed, too long or explicitly null (never a silent partial
    list). A field that is left out means the domain declares no payee: []."""
    if not given:
        return []
    if lst is None:
        return None
    if not isinstance(lst, list) or len(lst) > MAX_PAYEES:
        return None
    keys = [payee_key(p) for p in lst]
    return None if any(k is None for k in keys) else sorted(set(keys))


def claim(sig):
    """(status, claim_url, payees) from synthfide.json on the card's host or registrable domain.

    The card must be listed by its exact URL, as a string or as {"url": ..., "payees": [...]}. Payees belong
    to one agent: from its own entry, or from a top-level "payees" only when the file lists exactly one agent.
    payees is None when the file lists them in a form we cannot verify."""
    unknown = False
    for url, doc in (sig.get("claims") or {}).items():
        if doc == "unknown":
            unknown = True
            continue
        if not isinstance(doc, dict) or not isinstance(doc.get("agents"), list):
            continue
        listed = doc["agents"][:200]
        for a in listed:
            u = a if isinstance(a, str) else (a.get("url") if isinstance(a, dict) else None)
            if u != sig.get("url"):
                continue
            if isinstance(a, dict) and "payees" in a:
                return PASS, url, _payees(a["payees"])
            return PASS, url, (_payees(doc.get("payees"), "payees" in doc) if len(listed) == 1 else [])
    return (U if unknown else FAIL), None, []


def tally(st):
    """(score, coverage, applicable points by check) from check statuses, with the MCP score's rules: points of
    verified checks / points of completed applicable checks, published at 80% coverage, 99 at most while any
    applicable check is pending."""
    app = {k: POINTS[k] for k, x in st.items() if x != NA}
    done = sum(p for k, p in app.items() if st[k] != U)
    earned = sum(p for k, p in app.items() if st[k] == PASS)
    cov = done / sum(app.values()) if app else 0
    score = round(100 * earned / done) if done and cov >= 0.8 else None
    if score is not None and done < sum(app.values()):
        score = min(score, 99)
    return score, cov, app


def tips_for(st, miss=()):
    """One tip per failed check, with what fixing that check alone adds to the published score
    (None while the score is unpublished), largest first."""
    score, _, _ = tally(st)
    tips = []
    for k, x in st.items():
        if x == FAIL and k in TIPS:
            en, zh = TIPS[k]
            fixed, _, _ = tally(dict(st, **{k: PASS}))
            tips.append(
                {
                    "id": k,
                    "gain": fixed - score if score is not None and fixed is not None else None,
                    "en": en.replace("{x}", ", ".join(miss[:5])),
                    "zh": zh.replace("{x}", "、".join(miss[:5])),
                }
            )
    return sorted(tips, key=lambda t: (-(t["gain"] or 0), -POINTS[t["id"]]))


def evaluate(sig, registrable):
    """Checks, score and evidence for one card's signals."""
    card = sig.get("card") or {}
    st, ev, miss = {}, {}, []
    st["card"] = PASS if card and _https(sig.get("url")) else FAIL
    ev["card"] = R.hide(sig.get("url"))
    ver, missing = A.schema(card)
    st["schema"] = PASS if ver else FAIL
    ev["schema"] = f"A2A {ver}" if ver else ", ".join(missing[:8])
    miss = missing
    ifs = A.interfaces(card)
    st["interfaces"] = PASS if ifs and all(b and v for _, b, v in ifs) else FAIL
    ev["interfaces"] = [f"{b or '?'} {v or '?'}" for _, b, v in ifs][:5]
    st["https"] = PASS if ifs and all(_https(u) for u, _, _ in ifs) else FAIL
    ev["https"] = [R.scheme_host(u) for u, _, _ in ifs][:5]  # the scheme and host show https; the address is in reach
    skills = A.items(card.get("skills"))
    good = [
        s
        for s in skills
        if isinstance(s, dict)
        and all(s.get(k) for k in ("id", "name", "description"))
        and isinstance(s.get("tags"), list)
        and s["tags"]
    ]
    st["skills"] = PASS if skills and len(good) == len(skills) else FAIL
    ev["skills"] = f"{len(good)}/{len(skills)}"
    schemes = card.get("securitySchemes")
    st["auth"] = PASS if isinstance(schemes, dict) and schemes else FAIL
    ev["auth"] = sorted(schemes)[:5] if isinstance(schemes, dict) else None
    prov = card.get("provider") if isinstance(card.get("provider"), dict) else {}
    st["provider"] = PASS if A.text(prov.get("organization")) and _https(prov.get("url")) else FAIL
    ev["provider"] = A.text(prov.get("organization"))
    d = sig.get("docs")
    st["docs"] = U if d == "unknown" else (PASS if d else FAIL)
    ev["docs"] = R.hide_all(card.get("documentationUrl"), R.hide_link)
    s = sig.get("security_txt")
    st["security"] = U if s == "unknown" else (PASS if s else FAIL)
    ev["security"] = R.hide_all(s, R.hide_link) if s != "unknown" else None
    ch = _host(sig.get("url"))
    ph = _host(prov.get("url")) if _https(prov.get("url")) else None
    st["provider_site"] = NA if not ph else (PASS if A.same_site(ph, ch, registrable) else FAIL)
    ev["provider_site"] = ph
    v = A.verify(card, ch, sig.get("jwks") or {}, registrable)
    st["signature"] = {"verified": PASS, "unverifiable": U}.get(v["status"], FAIL)
    ev["signature"] = v["status"] if v["status"] != "failed" else v["detail"]
    cs, curl, pays = claim(sig)
    st["domain_claim"] = cs
    ev["domain_claim"] = R.hide_all(curl, R.hide_link)

    score, cov, app = tally(st)
    tips = tips_for(st, miss)
    return {
        "score": score,
        "coverage": round(cov, 3),
        "passed": sum(1 for x in st.values() if x == PASS),
        "total": len(app),
        "pending": sum(p for k, p in app.items() if st[k] == U),
        "status": st,
        "evidence": ev,
        "tips": tips,
        "schema_version": ver,
        "signature": v,
        "claim": {"status": cs, "url": R.hide_all(curl, R.hide_link)},
        "payees": (pays if cs == PASS else []),
    }


EXT_URI = "https://synthfide.com/agents/ext/profile/v1"
PROFILE_PREFIX = "https://synthfide.com/agents/a/"


def citation(card, agent_id):
    """ "cited" when the card's capabilities.extensions links exactly this card's own profile, "mismatch" when it links
    another Synthfide profile, None when it links none (an entry in another shape is ignored). Never scored."""
    caps = card.get("capabilities") if isinstance(card.get("capabilities"), dict) else {}
    links = [
        e["params"]["profile"]
        for e in A.items(caps.get("extensions"))
        if isinstance(e, dict)
        and e.get("uri") == EXT_URI
        and isinstance(e.get("params"), dict)
        and isinstance(e["params"].get("profile"), str)
        and e["params"]["profile"].startswith(PROFILE_PREFIX)
    ]
    if not links:
        return None
    return "cited" if agent_id and f"{PROFILE_PREFIX}{agent_id}/" in links else "mismatch"


def website_statement(sig, ev):
    """A site claim alone conveys no rights. The service separately records signed links."""
    claim = ev["claim"]
    if claim["status"] == U:
        return None
    if claim["status"] != PASS:
        return {}
    doc = (sig.get("claims") or {}).get(claim["url"]) or {}
    entries = [a for a in doc.get("agents", [])[:200] if isinstance(a, dict) and a.get("url") == sig.get("url")]
    if len(entries) != 1:
        return {}
    entry = entries[0]
    number = entry.get("identity")
    if not isinstance(number, str) or not re.fullmatch(r"did:key:z6Mk[1-9A-HJ-NP-Za-km-z]{44}", number):
        return {}
    card = sig.get("card") or {}
    material = json.dumps(
        [claim["url"], doc, card.get("provider"), R.tracked(card)], sort_keys=True, separators=(",", ":")
    ).encode()
    return {"id": number, "fingerprint": hashlib.sha256(material).hexdigest()}


def identity_record(sig, ev):
    """The facts whose changes over time make up continuity (agent_history.py diffs these day to day).
    None means "could not be determined this time" and is never compared as a change."""
    card = sig.get("card") or {}
    prov = card.get("provider") if isinstance(card.get("provider"), dict) else {}
    sv, cs = ev["signature"]["status"], ev["claim"]["status"]
    return {
        "url": R.hide(sig.get("url")),
        "name": A.text(card.get("name")),
        "provider": A.text(prov.get("organization")),
        "endpoints": sorted({R.hide(u) for u, _, _ in A.interfaces(card) if isinstance(u, str)}),
        "interfaces": R.tracked(card),
        "signing_keys": None if sv == "unverifiable" else ev["signature"]["keys"],
        "payees": None if cs == U else ev["payees"],
        "domain_claim": None if cs == U else cs == PASS,
        "website_statement": website_statement(sig, ev),
        "card_sha256": A.fingerprint(card) if card else None,
        "citation": citation(card, sig.get("id")) if card else None,
    }
