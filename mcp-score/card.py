"""Score card (1200x630) for a server: the picture an agent shows when someone asks "what is my score?",
and the page's share image (og:image). One HTML document per language; render_cards.mjs turns them into
JPEG files with a headless browser.

Rules for the picture (GPT-6.3 review): one language per card; a pending score is never drawn as a
number; "points available" is the sum of real tips, not 100 - score; 100 gets a completion line instead
of "+0"; pending and not-applicable checks are not drawn as passed; no traffic-light colours, no
ranks or percentiles; Early Claim is a separate small label.

  python card.py RESULT.json OUT.html [en|zh]
"""
import html
import json
import sys

import score as S

STYLE = "A"  # A glass orb (default), B isometric blocks, C medal

TXT = {
    "en": {"kicker": "MCP Transparency Score", "of": "of", "passed": "checks passed", "gain": "+{n} points available",
           "full": "Every applicable check verified", "pending_score": "Score pending", "pending_line": "{n} points still being checked",
           "pending_note": "A number appears once 80% of the checks are complete", "early": "EARLY CLAIM", "updated": "Updated",
           "src": "public, verifiable checks", "out_of": "/ 100", "groups": {g: en for g, en, _ in S.GROUPS}},
    "zh": {"kicker": "MCP 透明度分", "of": "/", "passed": "项检查已通过", "gain": "还有 {n} 分提升空间",
           "full": "所有适用检查均已核实", "pending_score": "分数待定", "pending_line": "另有 {n} 分待检查",
           "pending_note": "完成 80% 的检查后显示分数", "early": "早期认领", "updated": "更新于",
           "src": "公开、可核验的检查", "out_of": "/ 100", "groups": {g: zh for g, _, zh in S.GROUPS}},
}

def gain(r):
    """Points the project can still add: the sum of actionable tips, never more than 100 - score."""
    if r.get("score") is None:
        return 0
    g = sum(t.get("gain", 0) for t in r.get("tips", []))
    return max(0, min(g, 100 - r["score"]))


def groups(r):
    out = []
    for gid, en, zh in S.GROUPS:
        cells = [r["status"][cid] for cid, grp, *_ in S.CHECKS if grp == gid and r["status"].get(cid) != "na"]
        out.append((gid, ["pass" if v == "pass" else "part" if str(v).startswith("partial") else "wait" if v == "unknown" else "miss" for v in cells]))
    return out


CSS = """
@font-face{font-family:Geist;src:url({{fonts}}/Geist-Variable.woff2) format("woff2");font-weight:100 900}
@font-face{font-family:GeistMono;src:url({{fonts}}/GeistMono-Variable.woff2) format("woff2");font-weight:100 900}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1200px;height:630px;overflow:hidden}
body{font-family:Geist,Inter,"Noto Sans CJK SC","Noto Sans SC","WenQuanYi Zen Hei",sans-serif;-webkit-font-smoothing:antialiased;
 background:radial-gradient(900px 600px at 78% 40%,#1E4FD8 0%,#0B1F5C 45%,#050B24 100%);color:#fff;position:relative}
.mono{font-family:GeistMono,"JetBrains Mono",monospace}
.glow{position:absolute;border-radius:50%;filter:blur(60px)}
.g1{width:420px;height:420px;left:640px;top:60px;background:#38BDF8;opacity:.55}
.g2{width:300px;height:300px;left:-80px;top:380px;background:#2563EB;opacity:.3}
.grid{position:absolute;inset:0;background-image:linear-gradient(rgba(255,255,255,.05) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.05) 1px,transparent 1px);background-size:40px 40px;-webkit-mask-image:radial-gradient(600px 400px at 75% 50%,#000,transparent)}
.left{position:absolute;left:64px;top:52px;width:580px}
.logo{display:flex;align-items:center;gap:10px;font-weight:600;font-size:22px;letter-spacing:-.01em}
.logo svg{width:30px;height:30px}
.kicker{margin-top:38px;font-size:15px;letter-spacing:.18em;text-transform:uppercase;color:#93C5FD;font-weight:600}
h1{font-size:{{h1}}px;line-height:1.06;letter-spacing:-.03em;font-weight:700;margin-top:10px;max-height:120px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;word-break:break-word}
.nm{margin-top:10px;font-size:16px;color:#BFD3FF;opacity:.9;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rows{margin-top:26px;display:grid;gap:11px}
.row{display:grid;grid-template-columns:{{lw}}px 1fr;align-items:center;gap:14px;font-size:15px;color:#DBEAFE}
.pills{display:flex;gap:8px}
.pill{width:52px;height:14px;border-radius:99px;background:linear-gradient(180deg,#7DD3FC,#2563EB);box-shadow:0 0 12px rgba(56,189,248,.65),inset 0 1px 0 rgba(255,255,255,.7)}
.pill.part{background:linear-gradient(90deg,#7DD3FC 0,#2563EB 50%,rgba(255,255,255,.08) 50%);box-shadow:inset 0 0 0 1.5px rgba(147,197,253,.55)}
.pill.miss{background:rgba(255,255,255,.06);box-shadow:inset 0 0 0 1.5px rgba(147,197,253,.55)}
.pill.wait{background:transparent;box-shadow:none;border:1.5px dashed rgba(147,197,253,.5)}
.meta{margin-top:18px;font-size:18px;color:#DBEAFE}
.meta b{color:#fff}
.chips{margin-top:16px;display:flex;align-items:center;gap:12px}
.gain{padding:9px 18px;border-radius:99px;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.25);font-size:17px;font-weight:600}
.early{font-size:13.5px;color:#BFD3FF;letter-spacing:.08em;padding:6px 10px;border:1px solid rgba(191,211,255,.35);border-radius:8px}
.stage{position:absolute;left:690px;top:70px;width:460px;height:460px;perspective:900px}
.ring{position:absolute;inset:0;border-radius:50%;transform:rotateX(68deg) rotateZ(-20deg);
 background:conic-gradient(from 200deg,#38BDF8 0,#2563EB calc(var(--p)*1%),rgba(255,255,255,.08) calc(var(--p)*1%));
 -webkit-mask:radial-gradient(farthest-side,transparent calc(100% - 26px),#000 calc(100% - 25px));filter:drop-shadow(0 0 18px rgba(56,189,248,.8))}
.ring2{position:absolute;inset:-34px;border-radius:50%;transform:rotateX(68deg) rotateZ(-20deg);border:1.5px solid rgba(147,197,253,.35)}
.orb{position:absolute;left:95px;top:85px;width:270px;height:270px;border-radius:50%;
 background:radial-gradient(circle at 32% 28%,#FFFFFF 0,#BAE6FD 9%,#38BDF8 28%,#2563EB 58%,#0B2A8A 85%,#06134A 100%);
 box-shadow:0 40px 80px rgba(0,0,0,.55),0 0 90px rgba(56,189,248,.55),inset -20px -30px 60px rgba(3,10,50,.6)}
.orb:after{content:"";position:absolute;left:40px;top:26px;width:110px;height:60px;border-radius:50%;background:radial-gradient(ellipse,rgba(255,255,255,.85),rgba(255,255,255,0) 70%);transform:rotate(-25deg)}
.orb.pending{background:radial-gradient(circle at 32% 28%,#FFFFFF 0,#DBEAFE 10%,#93C5FD 32%,#3B5BA9 65%,#1B2B63 100%)}
.num{position:absolute;left:95px;top:85px;width:270px;height:270px;display:flex;flex-direction:column;align-items:center;justify-content:center;z-index:2;text-align:center}
.num b{font-size:{{nsz}}px;font-weight:800;letter-spacing:-.05em;line-height:1;text-shadow:0 2px 0 #1E40AF,0 4px 0 #1E3A8A,0 6px 0 #172554,0 14px 24px rgba(0,0,0,.5)}
.num small{font-size:20px;color:#E0F2FE;margin-top:4px;font-weight:600;letter-spacing:.06em}
.num .pend{font-size:30px;font-weight:700;letter-spacing:-.01em;text-shadow:0 3px 10px rgba(0,0,0,.4)}
.shadow{position:absolute;left:120px;top:385px;width:220px;height:40px;border-radius:50%;background:radial-gradient(ellipse,rgba(0,0,0,.6),transparent 70%)}
.foot{position:absolute;left:64px;bottom:38px;right:64px;display:flex;justify-content:space-between;color:#93C5FD;font-size:15px}
"""

LOGO = ('<svg viewBox="0 0 100 100" aria-hidden="true"><defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#60A5FA"/>'
        '<stop offset="1" stop-color="#38BDF8"/></linearGradient></defs>'
        + "".join(f'<path d="M50,44 C40,34 42,16 50,8 C58,16 60,34 50,44 Z" fill="url(#lg)" transform="rotate({a} 50 50)"/>' for a in (0, 90, 180, 270))
        + "".join(f'<path d="M50,44 C43,37 44,26 50,20 C56,26 57,37 50,44 Z" fill="url(#lg)" opacity=".55" transform="rotate({a} 50 50)"/>' for a in (45, 135, 225, 315))
        + '<circle cx="50" cy="50" r="4" fill="url(#lg)"/></svg>')


def pills(cells):
    return "".join('<i class="pill %s"></i>' % c for c in cells)


def render(r, lang="en", fonts="../../assets/fonts"):
    t = TXT[lang]
    e = html.escape
    title = r.get("title") or r["name"].split("/")[-1]
    sc = r.get("score")
    rows = "".join(
        f'<div class="row"><span>{e(t["groups"][gid])}</span><div class="pills">{pills(cells)}</div></div>'
        for gid, cells in groups(r) if cells)
    if sc is None:
        meta = e(t["pending_note"])
        chip = f'<span class="gain">{e(t["pending_line"].format(n=r.get("pending", 0)))}</span>' if r.get("pending") else ""
        orb = f'<div class="orb pending"></div><div class="num"><span class="pend">{e(t["pending_score"])}</span></div>'
        p = 0
    else:
        meta = (f'<b>{r["passed"]} {t["of"]} {r["total"]}</b> {e(t["passed"])}' if lang == "en"
                else f'<b>{r["passed"]}{t["of"]}{r["total"]}</b> {e(t["passed"])}')
        g = gain(r)
        chip = f'<span class="gain">{e(t["full"])}</span>' if sc == 100 else (
            f'<span class="gain">{e(t["gain"].format(n=g))}</span>' if g else "")
        if r.get("pending") and sc != 100:
            chip += f'<span class="early" style="border-style:dashed">{e(t["pending_line"].format(n=r["pending"]))}</span>'
        orb = f'<div class="orb"></div><div class="num"><b>{sc}</b><small>{t["out_of"]}</small></div>'
        p = sc
    early = f'<span class="early">{e(t["early"])}</span>' if r.get("early_claim") else ""
    h1 = 54 if len(title) <= 22 else 44 if len(title) <= 40 else 36
    css = CSS
    for k, v in {"fonts": fonts, "h1": h1, "lw": 190 if lang == "en" else 110, "nsz": 118 if sc != 100 else 104}.items():
        css = css.replace("{{" + k + "}}", str(v))
    date = (r.get("checked_at") or "")[:10]
    body = f'''<div class="grid"></div><div class="glow g1"></div><div class="glow g2"></div>
<div class="left"><div class="logo">{LOGO}synthfide</div>
<div class="kicker">{e(t["kicker"])}</div><h1>{e(title)}</h1>{"" if title == r["name"] else '<div class="nm mono">' + e(r["name"]) + '</div>'}
<div class="rows">{rows}</div><div class="meta">{meta}</div><div class="chips">{chip}{early}</div></div>
<div class="stage" style="--p:{p}"><div class="ring2"></div><div class="ring"></div><div class="shadow"></div>{orb}</div>
<div class="foot"><span>synthfide.com/mcp</span><span>{e(t["updated"])} {e(date)} · {e(t["src"])}</span></div>'''
    return f'<!DOCTYPE html><html lang="{"zh-CN" if lang == "zh" else "en"}"><head><meta charset="utf-8"><style>{css}</style></head><body>{body}</body></html>'


if __name__ == "__main__":
    r = json.load(open(sys.argv[1]))
    open(sys.argv[2], "w", encoding="utf-8").write(render(r, sys.argv[3] if len(sys.argv) > 3 else "en", sys.argv[4] if len(sys.argv) > 4 else "../../assets/fonts"))
