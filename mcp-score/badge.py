"""Flat, shields-style SVG badges."""

from html import escape

# Approximate Verdana 11px advance widths
_W = {
    **{c: 7.0 for c in "ABCDEFGHKNOPRSUVXYZ"},
    **{c: 8.0 for c in "MW"},
    **{c: 6.0 for c in "IJLT"},
    **{c: 6.2 for c in "abcdeghknopqsuvxyz"},
    **{c: 3.0 for c in "fijlrt"},
    "m": 9.6,
    "w": 8.6,
    **{c: 7.0 for c in "0123456789"},
    " ": 3.6,
    "/": 5.0,
    ".": 3.6,
    "-": 4.2,
    "·": 3.6,
}


def text_width(s):
    return sum(_W.get(c, 11.0 if "\u4e00" <= c <= "\u9fff" else 7.0) for c in s)


def color(score):
    """One brand colour for every score: the number speaks for itself, no traffic-light judgement."""
    return "#8B9BB4" if score is None else "#2563EB"


# The logo's two tubes and its capsule in one colour. (72, 56) is the corner of the logo's 780-unit square.
MARK = (
    '<g transform="translate(6 4) scale(.0154) translate(-72 -56)"><path d="M160 143H766V731H380M158 742V389H471V541" fill="none" '
    'stroke="#fff" stroke-width="112" stroke-linecap="round" stroke-linejoin="round"/><circle cx="625" cy="382" r="52" fill="#fff"/></g>'
)


def svg(label, value, fill):
    lw = int(text_width(label) + 30)  # room for the mark
    vw = int(text_width(value) + 14)
    w = lw + vw
    lx, vx = (lw + 16) / 2, lw + vw / 2
    t = escape(f"{label}: {value}")
    l, v = escape(label), escape(value)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="20" role="img" aria-label="{t}">'
        f'<clipPath id="r"><rect width="{w}" height="20" rx="3"/></clipPath><g clip-path="url(#r)">'
        f'<rect width="{lw}" height="20" fill="#0B1A3A"/><rect x="{lw}" width="{vw}" height="20" fill="{fill}"/></g>{MARK}'
        f'<g fill="#fff" text-anchor="middle" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11">'
        f'<text x="{lx}" y="15" fill="#000" opacity=".3">{l}</text><text x="{lx}" y="14">{l}</text>'
        f'<text x="{vx}" y="15" fill="#000" opacity=".3">{v}</text><text x="{vx}" y="14">{v}</text></g></svg>'
    )


def score_badge(r, lang="en"):
    score = r["score"]
    if score is None:
        value = "MCP 分数待定" if lang == "zh" else "MCP score pending"
    else:
        value = f"MCP 透明度分 {score}/100" if lang == "zh" else f"MCP transparency {score}/100"
    return svg("synthfide", value, color(score))
