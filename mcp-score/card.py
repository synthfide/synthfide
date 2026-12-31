"""Score card (1200x630) for a server: the picture an agent shows when someone asks "what is my score?",
and the page's share image (og:image). card_data() gives the numbers for one card; compose() draws
it from the pictures in art/ and saves a JPEG of at most 100 KB.

Rules for the picture: one language per card; a pending score is never drawn as a
number; "points available" is the sum of real tips, not 100 - score; tiers use the public fixed
thresholds in score.py; the percentile is shown only when it is 50% or more (same score does not
count as higher); the weekly change only when a comparable record from 7 days earlier exists; the
avatar is the project's initials (no third-party images); Early Claim is a small separate label;
every card says it measures transparency only, not security.
"""

import re

import score as S


def gain(r):
    """Points the project can still add: the sum of actionable tips, never more than 100 - score."""
    if r.get("score") is None:
        return 0
    g = sum(t.get("gain", 0) for t in r.get("tips", []))
    return max(0, min(g, 100 - r["score"]))


def groups(r):
    """One flag per check group: True when every applicable check in it is met."""
    out = []
    for gid, _en, _zh in S.GROUPS:
        cells = [r["status"][cid] for cid, grp, *_ in S.CHECKS if grp == gid and r["status"].get(cid) != "na"]
        out.append(bool(cells) and all(v == "pass" for v in cells))
    return out


def initials(r):
    t = (r.get("title") or r["name"].split("/")[-1]).strip()
    words = [w for w in re.split(r"[\s_\-./]+", t) if w and w[0].isalnum()]
    if not words:
        return "·"
    if len(words) == 1 or not words[1][0].isascii():
        caps = [c for c in words[0] if c.isupper()]
        if len(caps) >= 2:
            return "".join(caps[:2])
        return words[0][:2].upper() if words[0][:2].isascii() else words[0][0]
    return (words[0][0] + words[1][0]).upper()


def percentile(score, scores_sorted):
    """Share of scored servers with a strictly lower score, rounded down."""
    import bisect

    if score is None or not scores_sorted:
        return None
    return int(100 * bisect.bisect_left(scores_sorted, score) / len(scores_sorted))


def card_data(r, lang="en", ctx=None):
    ctx = ctx or {}
    sc = r.get("score")
    streak = ctx.get("streak")
    return {
        "lang": lang,
        "name": r["name"],
        "title": r.get("title") or r["name"].split("/")[-1],
        "avatar": initials(r),
        "score": sc,
        "tier": S.tier(sc, streak),
        "streak": streak if sc == 100 else None,
        "pct": percentile(sc, ctx.get("scores") or []),
        "scored": len(ctx.get("scores") or []),
        "delta": ctx.get("delta"),
        "passed": r.get("passed"),
        "total": r.get("total"),
        "gain": gain(r),
        "pending": r.get("pending") or 0,
        "groups": groups(r),
        "early_no": ctx.get("early_no"),
    }


# ---------------------------------------------------------------------------------------------
# Card composition. The scene behind the text depends only on the tier and which check groups are
# complete: the tier's planet with four moons below it, one per check group, lit when the group is
# complete. The planets and moons are pictures in art/, so a card needs only Pillow.

import os
import unicodedata
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "..", "assets", "fonts")
ART_DIR = os.path.join(HERE, "art")
TIER_STYLE = {  # fg, accent
    "diamond": ("#F2F7FF", "#A9D4FF"),
    "platinum": ("#F3F5F8", "#C9D3E6"),
    "gold": ("#F7F1E6", "#E7C27A"),
    "silver": ("#F1F2F4", "#B9BFC8"),
    "bronze": ("#F6EEE9", "#D49A76"),
    "starter": ("#EEF0F2", "#9AA1AB"),
    "pending": ("#EEF0F2", "#A7AFBA"),
}
TIER_NAME = {  # shown to people; data and badges keep the plain tier value (diamond, gold, ...)
    "diamond": ("Diamond · Galaxy", "钻石 · 银河"),
    "platinum": ("Platinum · Nebula", "铂金 · 星云"),
    "gold": ("Gold · Sun", "黄金 · 太阳"),
    "silver": ("Silver · Moon", "白银 · 月亮"),
    "bronze": ("Bronze · Meteor", "青铜 · 陨石"),
    "starter": ("Starter · Stardust", "起步 · 星尘"),
    "pending": ("Score pending", "分数待定"),
}
TXT = {
    "en": {
        "higher": "Higher than",
        "of": "of {} scored servers",
        "held": "Held at 100",
        "days": "days in a row",
        "toward": "Toward Diamond",
        "dAt": "days at 100",
        "next": "Next tier",
        "pts": "points to {}",
        "groups": "Groups complete",
        "gsub": "check groups",
        "week": "This week",
        "vs": "vs last week",
        "checks": "Checks",
        "avail": "+{} available",
        "all": "all met",
        "run": "more checks running",
        "brand": "· MCP Transparency Score · transparency only, not a security certification",
        "early": "Early Claim",
        "done": "Checked so far",
    },
    "zh": {
        "higher": "高于",
        "of": "的 {} 个已评分服务器",
        "held": "保持满分",
        "days": "天",
        "toward": "距钻石",
        "dAt": "天满分",
        "next": "距下一级",
        "pts": "分升至{}",
        "groups": "完成检查组",
        "gsub": "组",
        "week": "本周",
        "vs": "较上周",
        "checks": "检查项",
        "avail": "还可加 {} 分",
        "all": "全部满足",
        "run": "其余检查进行中",
        "brand": "· MCP 透明度分 · 仅衡量透明度，不构成安全认证",
        "early": "早期认领",
        "done": "已完成检查",
    },
}


TIER_GLOW = {
    "diamond": (92, 58, 200),
    "platinum": (20, 124, 140),
    "gold": (176, 112, 20),
    "silver": (92, 106, 140),
    "bronze": (150, 62, 22),
    "starter": (70, 80, 100),
    "pending": (52, 58, 72),
}


@lru_cache(None)
def _art(name):
    from PIL import Image

    return Image.open(os.path.join(ART_DIR, name + ".webp")).convert("RGBA")


@lru_cache(128)
def scene(tier, groups):
    """The picture behind the text: stars, the tier's planet, and one moon per check group (lit = complete)."""
    import math
    import random
    from PIL import Image, ImageDraw, ImageFilter

    w, h, glow = 1200, 630, TIER_GLOW[tier]
    img = Image.new("RGB", (w, h), (8, 10, 17))
    light = Image.new("L", (w // 4, h // 4), 0)
    ImageDraw.Draw(light).ellipse((138, 2, 298, 150), fill=150)
    light = light.filter(ImageFilter.GaussianBlur(30)).resize((w, h), Image.BICUBIC)
    img.paste(Image.new("RGB", (w, h), glow), (0, 0), light)
    d = ImageDraw.Draw(img, "RGBA")
    rnd = random.Random(4)  # the same sky on every card
    for _ in range(150):
        x, y, a = rnd.random() * w, rnd.random() * h, rnd.random() ** 3
        a *= 0.35 if x < 660 else 1  # quieter behind the text
        r = 0.6 + a
        d.ellipse((x - r, y - r, x + r, y + r), fill=(225, 232, 255, int(30 + 170 * a)))
    cx, cy, rx, ry = 890, 292, 250, 218  # the moons' orbit
    orbit = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(orbit).arc([(cx - rx) * 2, (cy - ry) * 2, (cx + rx) * 2, (cy + ry) * 2], 22, 158, fill=90, width=3)
    img.paste((220, 228, 245), (0, 0, w, h), orbit.resize((w, h), Image.LANCZOS))
    planet = _art(tier)
    img.paste(planet, (590, 62), planet)
    halo = Image.new("L", (160, 160), 0)
    ImageDraw.Draw(halo).ellipse((44, 44, 116, 116), fill=120)
    halo = halo.filter(ImageFilter.GaussianBlur(16))
    for angle, done in zip((146, 109, 71, 34), groups):
        x = round(cx + rx * math.cos(math.radians(angle)))
        y = round(cy + ry * math.sin(math.radians(angle)))
        if done:
            img.paste(tuple(min(255, v + 70) for v in glow), (x - 80, y - 80, x + 80, y + 80), halo)
        moon = _art("moon-off" if not done else "moon-starter" if tier == "pending" else "moon-" + tier)
        img.paste(moon, (x - 27, y - 27), moon)
        if not done:
            ImageDraw.Draw(img, "RGBA").ellipse((x - 24, y - 24, x + 24, y + 24), outline=(210, 220, 240, 150), width=2)
    return img


@lru_cache(None)
def _font(size, weight=400, mono=False):
    from PIL import ImageFont

    f = ImageFont.truetype(os.path.join(FONT_DIR, "GeistMono-Variable.woff2" if mono else "Geist-Variable.woff2"), size)
    f.set_variation_by_axes([weight])
    return f


@lru_cache(None)
def _fallback_paths(bold):
    """Fallback fonts in order: CJK first, then one Noto font per script (fonts-noto-core), then wide-coverage fonts."""
    import glob

    w, b = ("Bold", "-Bold") if bold else ("Regular", "")
    paths = [os.environ.get("CARD_CJK_FONT", ""), f"/usr/share/fonts/opentype/noto/NotoSansCJK-{w}.ttc"]
    paths += sorted(glob.glob(f"/usr/share/fonts/truetype/noto/NotoSans*-{w}.ttf"))
    paths += [
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        f"/usr/share/fonts/truetype/dejavu/DejaVuSans{b}.ttf",
        f"/usr/share/fonts/truetype/freefont/FreeSans{w if bold else ''}.ttf",
    ]
    return [p for p in dict.fromkeys(paths) if p and os.path.exists(p)]


@lru_cache(None)
def _file_font(path, size):
    from PIL import ImageFont

    return ImageFont.truetype(path, size)


def _file_has(path, ch):
    return ord(ch) in _cmap(path)


def _file_has_any(ch):
    return any(_file_has(p, ch) for b in (False, True) for p in _fallback_paths(b))


@lru_cache(None)
def _fallback(size, weight=400, ch=""):
    """The first fallback font with a real glyph for ch (Geist itself when none has one)."""
    paths = _fallback_paths(weight >= 600)
    for p in paths:
        if not ch or _file_has(p, ch):
            return _file_font(p, size)
    return _file_font(paths[0], size) if paths else _font(size, weight)


@lru_cache(None)
def _cmap(path):
    """Code points the font file maps to glyphs (read once with fontTools)."""
    from fontTools.ttLib import TTFont, TTCollection

    if path.endswith(".ttc"):
        fonts = TTCollection(path, lazy=True).fonts[:1]
    else:
        fonts = [TTFont(path, lazy=True)]
    return frozenset(fonts[0].getBestCmap() or {})


def _has(ch, mono):
    """True when Geist has a glyph for ch."""
    return ch == " " or ord(ch) in _cmap(
        os.path.join(FONT_DIR, "GeistMono-Variable.woff2" if mono else "Geist-Variable.woff2")
    )


def _runs(text, size, weight, mono):
    out = []
    for ch in text:
        if _has(ch, mono):
            f = _font(size, weight, mono)
        elif out and unicodedata.category(ch).startswith("M"):  # a combining mark stays with its base character
            f = out[-1][0]
        else:
            f = _fallback(size, weight, ch)
        if out and out[-1][0] is f:
            out[-1][1] += ch
        else:
            out.append([f, ch])
    return out


@lru_cache(None)
def tnum():
    """Digits of one width; Pillow needs the Raqm layout engine for that feature."""
    from PIL import features

    return ["tnum"] if features.check("raqm") else None


def _len(f, t):
    return f.getlength(t, features=tnum()) if t else 0.0


def text_width(text, size, weight=400, track=0.0, mono=False):
    w = sum(_len(f, t) for f, t in _runs(text, size, weight, mono))
    return w + track * len(text)


def _shaped(t):
    """Scripts whose letters join or stack (Indic, Arabic, Hebrew, Thai...) are drawn as one shaped run."""
    return any(unicodedata.category(ch).startswith("M") or unicodedata.bidirectional(ch) in ("R", "AL") for ch in t)


def draw_text(img, x, top, text, size, weight=400, color="#fff", alpha=1.0, track=0.0, mono=False):
    """Draw at the CSS content-box top-left (baseline = top + Geist ascent). Returns the x after the text."""
    from PIL import Image, ImageDraw

    rgb = tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))
    if alpha < 1:  # semi-transparent text: draw on a small RGBA patch and blend it in
        w = text_width(text, size, weight, track, mono)
        box = (int(x) - 4, int(top) - 4, int(x + w) + 8, int(top + size * 1.7) + 8)
        patch = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), (0, 0, 0, 0))
        end = draw_text(patch, x - box[0], top - box[1], text, size, weight, color, 1.0, track, mono)
        a = patch.getchannel("A").point(lambda v: round(v * alpha))
        img.paste(Image.new("RGB", patch.size, rgb), box[:2], a)
        return end + box[0]
    d = ImageDraw.Draw(img)
    base = top + _font(size, weight, mono).getmetrics()[0]
    fill = rgb + (255,) if img.mode == "RGBA" else rgb
    for f, t in _runs(text, size, weight, mono):
        if track and not _shaped(t):  # letter-spacing; cumulative lengths keep the font's kerning
            for i, ch in enumerate(t):
                # a letter starts where the text up to and including it ends, minus its own advance (keeps kerning pairs)
                d.text(
                    (x + _len(f, t[: i + 1]) - _len(f, ch) + i * track, base),
                    ch,
                    font=f,
                    fill=fill,
                    anchor="ls",
                    features=tnum(),
                )
            x += _len(f, t) + len(t) * track
        else:
            d.text((x, base), t, font=f, fill=fill, anchor="ls", features=tnum())
            x += _len(f, t)
    return x


def _ellipsize(text, max_w, size, weight=400, track=0.0, mono=False):
    if text_width(text, size, weight, track, mono) <= max_w:
        return text
    while text and text_width(text + "…", size, weight, track, mono) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


@lru_cache(None)
def _avatar_box():
    from PIL import Image, ImageDraw, ImageFilter

    pad = 24
    box = Image.new("RGBA", (52 + 2 * pad, 52 + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("L", box.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((pad, pad + 6, pad + 52, pad + 58), 14, fill=64)
    box.putalpha(sh.filter(ImageFilter.GaussianBlur(9)))
    g = Image.new("RGBA", (52, 52))
    for y in range(52):
        for x in range(52):
            t = min(1, max(0, (x * 0.64 + y * 0.77) / 73))
            g.putpixel(
                (x, y), tuple(round(a + (b - a) * t) for a, b in zip((0x2B, 0x2F, 0x36), (0x12, 0x14, 0x18))) + (255,)
            )
    m = Image.new("L", (52, 52), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, 51, 51), 14, fill=255)
    box.paste(g, (pad, pad), m)
    ImageDraw.Draw(box).rounded_rectangle((pad, pad, pad + 51, pad + 51), 14, outline=(255, 255, 255, 31), width=1)
    return box, pad


def _logo(img, x, y, color):
    """The logo's two tubes and its capsule in one colour, 16 px wide (same outline as badge.MARK)."""
    from PIL import Image, ImageDraw

    big = 8
    s = 16 * big / 780
    layer = Image.new("L", (16 * big, 16 * big), 0)
    d = ImageDraw.Draw(layer)

    def dot(px, py, r):
        d.ellipse([(px - 72 - r) * s, (py - 56 - r) * s, (px - 72 + r) * s, (py - 56 + r) * s], fill=255)

    for line in (((160, 143), (766, 143), (766, 731), (380, 731)), ((158, 742), (158, 389), (471, 389), (471, 541))):
        d.line([((px - 72) * s, (py - 56) * s) for px, py in line], fill=255, width=round(112 * s))
        for px, py in line:
            dot(px, py, 56)
    dot(625, 382, 52)
    layer = layer.resize((16, 16), Image.LANCZOS)
    rgb = tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))
    img.paste(Image.new("RGB", (16, 16), rgb), (x, y), layer)


def compose(d, out_path, max_bytes=100_000):
    """Draw one card: the tier's scene plus the text layer. Saves a JPEG of at most max_bytes."""
    from PIL import Image, ImageDraw

    lang = "zh" if d.get("lang") == "zh" else "en"
    T = TXT[lang]
    key = "pending" if d["score"] is None else d["tier"]
    fg, acc = TIER_STYLE[key]
    img = over = scene(key, tuple(d["groups"])).copy()
    # identity
    box, pad = _avatar_box()
    img.paste(box, (68 - pad, 58 - pad), box)
    av = d.get("avatar") or "·"
    aw = text_width(av, 19, 700, -0.38)
    draw_text(over, 68 + (52 - aw) / 2, 71.5, av, 19, 700, fg, track=-0.38)
    draw_text(over, 134, 56.2, _ellipsize(d.get("title") or "", 534, 24, 650, -0.6), 24, 650, fg, track=-0.6)
    draw_text(over, 134, 90.8, _ellipsize(d.get("name") or "", 534, 13.5, 400, 0, True), 13.5, 400, fg, 0.55, mono=True)
    # tier line
    ImageDraw.Draw(over, "RGBA").rectangle((68, 153.5, 95, 154.5), fill=acc)
    name = TIER_NAME[key][lang == "zh"]
    draw_text(over, 106, 136 if lang == "en" else 138, name.upper() if lang == "en" else name, 23, 650, acc, track=1.2)
    # big number
    if d["score"] is None:
        draw_text(over, 56, 165, "—", 200, 700, fg, 0.75, track=-15)
    else:
        draw_text(over, 56, 152, str(d["score"]), 230, 700, fg, track=-7)
    # facts
    facts = []
    if d["score"] is None:
        facts.append((T["done"], f"{d['passed']}/{d['total']}", ""))
    elif key == "diamond":
        facts.append(
            (T["held"], str(d["streak"]) if d["streak"] <= S.DIAMOND_DAYS else f"{S.DIAMOND_DAYS}+", T["days"])
        )
    elif d["score"] == 100 and d.get("streak") is not None:
        facts.append((T["toward"], f"{min(d['streak'], S.DIAMOND_DAYS - 1)}/{S.DIAMOND_DAYS}", T["dAt"]))
    elif d.get("pct") is not None and d["pct"] >= 50:
        facts.append((T["higher"], f"{d['pct']}%", T["of"].format(f"{d['scored']:,}")))
    elif key == "starter":
        facts.append(
            (T["next"], str(dict(S.TIERS)["bronze"] - d["score"]), T["pts"].format(TIER_NAME["bronze"][lang == "zh"]))
        )
    else:
        facts.append((T["groups"], f"{sum(1 for g in d['groups'] if g)}/4", T["gsub"]))
    if d.get("delta") is not None:
        dv = d["delta"]
        facts.append((T["week"], f"▲ {dv}" if dv > 0 else f"▼ {-dv}" if dv < 0 else "±0", T["vs"]))
    if d["score"] is not None:
        facts.append(
            (
                T["checks"],
                f"{d['passed']}/{d['total']}",
                T["avail"].format(d["gain"]) if d["gain"] > 0 else T["run"] if d.get("pending") else T["all"],
            )
        )
    x = 70
    for k, v, small in facts:
        kk = k.upper() if lang == "en" else k
        kw = text_width(kk, 11.5, 550, 1.38)
        draw_text(over, x, 438, kk, 11.5, 550, fg, 0.5, track=1.38)
        e = draw_text(over, x, 459 if lang == "en" else 460, v, 21, 600, fg, track=-0.42)
        if small:
            e = draw_text(over, e + 4, 467 if lang == "en" else 468, small, 13, 500, fg, 0.55)
        x = max(x + kw, e) + 36
    # footer
    # The footer row is anchored to the bottom and centred on its tallest item: without the Early Claim
    # pill the brand line sits lower (measured against the browser layout: 4 px, 3 px with CJK fallback).
    fy = 0 if d.get("early_no") else (4 if lang == "en" else 3)
    _logo(over, 70, 571 + fy, fg)
    draw_text(over, 94, 569.5 + fy, "synthfide", 14, 600, fg)
    draw_text(over, 94 + 70.8, 569.5 + fy, T["brand"], 14, 450, fg, 0.55)
    if d.get("early_no"):
        t = f"{T['early']} · #{d['early_no']:03d}"
        t = t.upper() if lang == "en" else t
        w = text_width(t, 11.5, 650, 1.38) + 22
        rgb = tuple(int(acc[i : i + 2], 16) for i in (1, 3, 5))
        ImageDraw.Draw(over, "RGBA").rounded_rectangle((1132 - w, 565, 1131, 591), 13.5, outline=rgb + (0x55,), width=1)
        draw_text(over, 1132 - w + 11, 571, t, 11.5, 650, acc, track=1.38)
    rgb = img
    import io

    for q in (86, 80, 74, 68, 60, 50):
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=q, progressive=True)
        if buf.tell() <= max_bytes or q == 50:
            break
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(buf.getvalue())
    return buf.tell()


def _one(job):
    d, cache, _dst = job
    if not os.path.exists(cache):
        compose(d, cache)
    return os.path.getsize(cache)


def compose_all(cards_dir, workers=None):
    """Compose every card listed by build.py, copy the current ones into the site, drop stale cache files."""
    import json
    import shutil
    from multiprocessing import Pool

    jobs = json.load(open(os.path.join(cards_dir, "cards.json"), encoding="utf-8"))
    with Pool(workers or os.cpu_count()) as pool:
        sizes = pool.map(_one, jobs, chunksize=16)
    keep = set()
    for _d, cache, dst in jobs:
        keep.add(os.path.normpath(cache))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(cache, dst)
    for root, _dirs, files in os.walk(os.path.join(cards_dir, "cache")):
        for f in files:
            if os.path.normpath(os.path.join(root, f)) not in keep:
                os.remove(os.path.join(root, f))
    over = sum(1 for s in sizes if s > 100_000)
    print(f"cards: {len(jobs)} in the site, largest {max(sizes, default=0) // 1024} KB, {over} over 100 KB")
    return over


if __name__ == "__main__":
    import sys

    sys.exit(1 if compose_all(sys.argv[1]) else 0)
