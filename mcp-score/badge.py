"""Flat, shields-style SVG badges."""
from html import escape

# Approximate Verdana 11px advance widths
_W = {**{c: 7.0 for c in "ABCDEFGHKNOPRSUVXYZ"}, **{c: 8.0 for c in "MW"}, **{c: 6.0 for c in "IJLT"},
      **{c: 6.2 for c in "abcdeghknopqsuvxyz"}, **{c: 3.0 for c in "fijlrt"}, "m": 9.6, "w": 8.6,
      **{c: 7.0 for c in "0123456789"}, " ": 3.6, "/": 5.0, ".": 3.6, "-": 4.2, "·": 3.6}


def text_width(s):
    return sum(_W.get(c, 7.0) for c in s)


def color(score):
    if score is None:
        return "#8B9BB4"
    if score >= 90:
        return "#16A34A"
    if score >= 75:
        return "#2563EB"
    if score >= 60:
        return "#0E7490"
    return "#5B6B86"


MARK = ('<g transform="translate(6 4) scale(.12)" fill="#fff">'
        + "".join(f'<path d="M50,44 C40,34 42,16 50,8 C58,16 60,34 50,44 Z" transform="rotate({a} 50 50)"/>' for a in (0, 90, 180, 270))
        + '<circle cx="50" cy="50" r="5"/></g>')


def svg(label, value, fill):
    lw = int(text_width(label) + 30)  # room for the mark
    vw = int(text_width(value) + 14)
    w = lw + vw
    lx, vx = (lw + 16) / 2, lw + vw / 2
    t = escape(f"{label}: {value}")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="20" role="img" aria-label="{t}"><title>{t}</title><linearGradient id="s" x2="0" y2="100%"><stop offset="0" stop-color="#bbb" stop-opacity=".1"/><stop offset="1" stop-opacity=".1"/></linearGradient><clipPath id="r"><rect width="{w}" height="20" rx="3" fill="#fff"/></clipPath><g clip-path="url(#r)"><rect width="{lw}" height="20" fill="#0B1A3A"/><rect x="{lw}" width="{vw}" height="20" fill="{fill}"/><rect width="{w}" height="20" fill="url(#s)"/></g>{MARK}<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11"><text x="{lx}" y="15" fill="#010101" fill-opacity=".3">{escape(label)}</text><text x="{lx}" y="14">{escape(label)}</text><text x="{vx}" y="15" fill="#010101" fill-opacity=".3">{escape(value)}</text><text x="{vx}" y="14">{escape(value)}</text></g></svg>'''


def score_badge(r):
    if r["score"] is None:
        return svg("synthfide", "MCP score pending", color(None))
    return svg("synthfide", f"MCP transparency {r['score']}/100", color(r["score"]))


def checks_badge(r):
    return svg("synthfide", f"{r['passed']}/{r['total']} checks passed", color(r["score"]))
