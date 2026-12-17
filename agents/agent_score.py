"""Agent Transparency Score (12 checks, same scoring rules as the MCP Transparency Score) and the
five-part public profile: transparency, identity, continuity, reliability, reputation.

Statuses: pass, fail, na (not applicable, removed from the total), unknown (not checked yet; shown as
pending, never counted against the agent). Score = earned / completed applicable points x 100, shown
once completed checks cover 80% of the applicable points.
"""
import re
import urllib.parse

import agent_card as A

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
    ("security", 6, "Security contact published (RFC 9116 security.txt)", "公开了安全联系方式（RFC 9116 security.txt）"),
    ("provider_site", 6, "Provider website on the same domain as the card", "提供方网站与卡片在同一域名"),
    ("signature", 10, "Card signature verified with a key from the card's own site", "卡片签名已用其自身站点公布的密钥验证"),
    ("domain_claim", 8, "Card listed in the site's synthfide.json (domain control)", "卡片已列入站点的 synthfide.json（域名控制权）"),
]
POINTS = {c[0]: c[1] for c in CHECKS}
LABELS = {c[0]: (c[2], c[3]) for c in CHECKS}
TIPS = {
    "schema": ("Add the missing required fields: {x}", "补上缺少的必填字段：{x}"),
    "interfaces": ("Declare protocolBinding and protocolVersion for every interface", "为每个接口声明 protocolBinding 和 protocolVersion"),
    "https": ("Serve every interface over HTTPS", "所有接口改用 HTTPS"),
    "skills": ("Give every skill an id, name, description and tags", "给每个技能补上编号、名称、描述和标签"),
    "auth": ("Declare securitySchemes (and securityRequirements) in the card", "在卡片中声明 securitySchemes（以及 securityRequirements）"),
    "provider": ("Add provider.organization and an https provider.url", "补上 provider.organization 和 https 的 provider.url"),
    "docs": ("Add a reachable https documentationUrl", "补上可以访问的 https documentationUrl"),
    "security": ("Publish /.well-known/security.txt with Contact and a current Expires", "发布含 Contact 和有效 Expires 的 /.well-known/security.txt"),
    "provider_site": ("Point provider.url to a page on the card's own domain", "让 provider.url 指向卡片所在域名的页面"),
    "signature": ("Sign the card (A2A section 8.4) and publish the key set (jku) on your own site", "按 A2A 第 8.4 节给卡片签名，并在自己的站点发布密钥集（jku）"),
    "domain_claim": ('Add the card URL to /.well-known/synthfide.json: {"agents": ["<card url>"]}', '在 /.well-known/synthfide.json 中加入卡片地址：{"agents": ["<卡片地址>"]}'),
}

ADDR = re.compile(r"^0x[0-9a-fA-F]{40}$")


def _https(u):
    return isinstance(u, str) and u.startswith("https://") and bool(urllib.parse.urlparse(u).hostname)


def _host(u):
    try:
        return (urllib.parse.urlparse(u).hostname or "").lower() or None
    except Exception:
        return None


def payee_key(p):
    """'network|address' with EVM addresses lower-cased; None for anything malformed."""
    if not isinstance(p, dict):
        return None
    net, addr = str(p.get("network") or "").strip().lower(), str(p.get("address") or "").strip()
    if not net or not addr or len(net) > 64 or len(addr) > 128:
        return None
    return f"{net}|{addr.lower() if ADDR.match(addr) else addr}"


def claim(sig):
    """(status, claim_url, payees). The site's synthfide.json lists this card by URL or id."""
    docs = sig.get("claims") or {}
    unknown = False
    for url, doc in docs.items():
        if doc == "unknown":
            unknown = True
            continue
        if not isinstance(doc, dict):
            continue
        listed = doc.get("agents") or []
        if isinstance(listed, list) and (sig.get("url") in listed or sig.get("id") in listed):
            pays = sorted({k for k in (payee_key(p) for p in (doc.get("payees") or [])[:20]) if k})
            return PASS, url, pays
    return (U if unknown else FAIL), None, []


def evaluate(sig, registrable):
    """Checks, score and evidence for one card's signals."""
    card = sig.get("card") or {}
    st, ev, miss = {}, {}, []
    st["card"] = PASS if card and _https(sig.get("url")) else FAIL
    ev["card"] = sig.get("url")
    ver, missing = A.schema(card)
    st["schema"] = PASS if ver else FAIL
    ev["schema"] = f"A2A {ver}" if ver else ", ".join(missing[:8])
    miss = missing
    ifs = A.interfaces(card)
    st["interfaces"] = PASS if ifs and all(b and v for _, b, v in ifs) else FAIL
    ev["interfaces"] = [f"{b or '?'} {v or '?'}" for _, b, v in ifs][:5]
    st["https"] = PASS if ifs and all(_https(u) for u, _, _ in ifs) else FAIL
    ev["https"] = [u for u, _, _ in ifs][:5]
    skills = card.get("skills") or []
    good = [s for s in skills if isinstance(s, dict) and all(s.get(k) for k in ("id", "name", "description")) and isinstance(s.get("tags"), list) and s["tags"]]
    st["skills"] = PASS if skills and len(good) == len(skills) else FAIL
    ev["skills"] = f"{len(good)}/{len(skills)}"
    schemes = card.get("securitySchemes")
    st["auth"] = PASS if isinstance(schemes, dict) and schemes else FAIL
    ev["auth"] = sorted(schemes)[:5] if isinstance(schemes, dict) else None
    prov = card.get("provider") if isinstance(card.get("provider"), dict) else {}
    st["provider"] = PASS if prov.get("organization") and _https(prov.get("url")) else FAIL
    ev["provider"] = prov.get("organization")
    d = sig.get("docs")
    st["docs"] = U if d == "unknown" else (PASS if d else FAIL)
    ev["docs"] = card.get("documentationUrl")
    s = sig.get("security_txt")
    st["security"] = U if s == "unknown" else (PASS if s else FAIL)
    ev["security"] = s if s != "unknown" else None
    ch = _host(sig.get("url"))
    ph = _host(prov.get("url")) if _https(prov.get("url")) else None
    st["provider_site"] = NA if not ph else (PASS if A.same_site(ph, ch, registrable) else FAIL)
    ev["provider_site"] = ph
    v = A.verify(card, ch, sig.get("jwks") or {}, registrable)
    st["signature"] = {"verified": PASS, "unverifiable": U}.get(v["status"], FAIL)
    ev["signature"] = v["status"] if v["status"] != "failed" else v["detail"]
    cs, curl, pays = claim(sig)
    st["domain_claim"] = cs
    ev["domain_claim"] = curl

    app = {k: POINTS[k] for k, x in st.items() if x != NA}
    done = {k: p for k, p in app.items() if st[k] != U}
    earned = sum(p for k, p in done.items() if st[k] == PASS)
    cov = sum(done.values()) / sum(app.values()) if app else 0
    score = round(earned / sum(done.values()) * 100) if done and cov >= 0.8 else None
    if score == 100 and len(done) < len(app):
        score = 99  # 100 only when every applicable check is verified
    tips = []
    for k, x in st.items():
        if x == FAIL and k in TIPS:
            en, zh = TIPS[k]
            tips.append({"id": k, "gain": POINTS[k], "en": en.replace("{x}", ", ".join(miss[:5])), "zh": zh.replace("{x}", "、".join(miss[:5]))})
    tips.sort(key=lambda t: -t["gain"])
    return {
        "score": score, "coverage": round(cov, 3), "passed": sum(1 for x in st.values() if x == PASS),
        "total": len(app), "pending": sum(p for k, p in app.items() if st[k] == U),
        "status": st, "evidence": ev, "tips": tips, "schema_version": ver,
        "signature": v, "claim": {"status": cs, "url": curl}, "payees": pays if cs == PASS else [],
    }


def identity_record(sig, ev):
    """The facts whose changes over time make up continuity (history.py diffs these day to day)."""
    card = sig.get("card") or {}
    prov = card.get("provider") if isinstance(card.get("provider"), dict) else {}
    return {
        "name": card.get("name"),
        "provider": prov.get("organization"),
        "endpoints": sorted({u for u, _, _ in A.interfaces(card) if isinstance(u, str)})[:20],
        "signing_keys": ev["signature"]["keys"],
        "payees": ev["payees"],
        "domain_claim": ev["claim"]["status"] == PASS,
        "card_sha256": A.fingerprint(card) if card else None,
    }
