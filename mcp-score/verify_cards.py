"""Check the score cards before they are published.

  python verify_cards.py golden WORK_DIR   compose the reference cards in tests/golden and compare them, region by
                                           region, with the same cards drawn by the full browser layout (the
                                           reference pictures). Needs the scenes, rendered with render_cards.mjs
                                           from WORK_DIR/scenes.json, which `prepare` writes.
  python verify_cards.py prepare WORK_DIR  write WORK_DIR/scenes.json and WORK_DIR/cards.json for the step above.
  python verify_cards.py site CARDS_DIR    every card build.py listed exists in the site, opens as a 1200x630
                                           JPEG, is at most 100 KB, and every character of its text has a glyph in
                                           the fonts used (no empty boxes).

What each check proves: the text on a card comes from the server's data (tests: CardDrawing, which records
every string drawn); the pixel comparison here proves the layout: every block is where the browser layout
puts it (within 1 px), no block is missing, and no glyph is drawn as an empty box.

Exit code 1 when anything differs, is missing or is too large.
"""
import json
import os
import sys

import card

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN = os.path.join(HERE, "tests", "golden")
# Each text block of the card: (left, top, right, bottom). The block may move by at most MAX_SHIFT px and,
# once aligned, must match the reference to within its limit (mean absolute difference, 0-255 grey levels).
# Limits: the largest difference measured over 364 cards drawn both ways (anti-aliasing, ligatures, CJK and
# Bengali fallback fonts), plus a margin; an emptied, moved or replaced block is well above them.
REGIONS = {"avatar": (64, 54, 124, 114), "title": (130, 55, 640, 88), "name": (130, 90, 640, 112),
           "tier": (64, 140, 400, 166), "number": (56, 180, 640, 400), "facts_label": (64, 436, 700, 456),
           "facts_value": (64, 458, 700, 490), "footer": (64, 568, 700, 600), "early": (900, 556, 1140, 600)}
LIMIT = {"avatar": 9.5, "title": 22.0, "name": 12.5, "tier": 8.5, "number": 6.0, "facts_label": 7.0,
         "facts_value": 10.5, "footer": 11.0, "early": 8.0}
MAX_SHIFT = 1
MAX_MEAN = 3.0  # whole picture, mean absolute difference


def compare(ref_path, new_path, early=True):
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(ref_path).convert("L"), dtype=np.float32)
    b = np.asarray(Image.open(new_path).convert("L"), dtype=np.float32)
    if a.shape != b.shape:
        return [f"size {b.shape} differs from {a.shape}"]
    bad = []
    for name, (x0, y0, x1, y1) in REGIONS.items():
        if name == "early" and not early:
            continue
        ref = a[y0:y1, x0:x1]
        r, dx, dy = min((float(np.abs(ref - b[y0 + dy:y1 + dy, x0 + dx:x1 + dx]).mean()), dx, dy)
                        for dx in range(-MAX_SHIFT - 2, MAX_SHIFT + 3) for dy in range(-MAX_SHIFT - 2, MAX_SHIFT + 3))
        if r > LIMIT[name] or abs(dx) > MAX_SHIFT or abs(dy) > MAX_SHIFT:
            bad.append(f"{name}: off by ({dx}, {dy}) px, difference {r:.1f}")
    m = float(np.abs(a - b).mean())
    if m > MAX_MEAN:
        bad.append(f"whole card: mean difference {m:.2f}")
    return bad


def prepare(work):
    items = json.load(open(os.path.join(GOLDEN, "cards.json"), encoding="utf-8"))
    scenes, jobs = {}, []
    for i, d in enumerate(items):
        sp = os.path.join(work, "scenes", card.scene_key(d) + ".png")
        scenes[sp] = {"score": d["score"], "tier": d["tier"], "groups": d["groups"]}
        jobs.append([d, sp, os.path.join(work, "cache", f"{i:02d}.jpg"), os.path.join(work, "new", f"{i:02d}.jpg")])
    os.makedirs(work, exist_ok=True)
    json.dump([[d, p] for p, d in scenes.items()], open(os.path.join(work, "scenes.json"), "w"))
    json.dump(jobs, open(os.path.join(work, "cards.json"), "w"), ensure_ascii=False)
    return jobs


def golden(work):
    jobs = prepare(work)
    card.compose_all(work, workers=2)
    problems = []
    for i, (d, _s, _c, new) in enumerate(jobs):
        for p in compare(os.path.join(GOLDEN, f"{i:02d}.jpg"), new, bool(d.get("early_no"))):
            problems.append(f"reference card {i:02d} ({d['tier'] or 'pending'}, {d['lang']}, {d['title'][:24]}): {p}")
    print(f"reference cards: {len(jobs)} compared, {len(problems)} differences")
    return problems


def missing_glyphs(d):
    """Characters of the card's text that no font in the chain can draw."""
    texts = [(d.get("title") or "", False), (d["name"], True)] + [(t, False) for t in card.TXT[d["lang"]].values()]
    return sorted({ch for t, mono in texts for ch in t if not card._has(ch, mono) and not card._file_has_any(ch)})


def site(cards_dir):
    from PIL import Image
    jobs = json.load(open(os.path.join(cards_dir, "cards.json"), encoding="utf-8"))
    problems = [] if jobs else ["no cards listed: the build gave no server a card"]
    for d, _s, _c, dst in jobs:
        gaps = missing_glyphs(d)
        if gaps:
            problems.append(f"no font draws {''.join(gaps)!r}: {dst}")
        if not os.path.isfile(dst):
            problems.append(f"missing: {dst}")
            continue
        if os.path.getsize(dst) > 100_000:
            problems.append(f"over 100 KB: {dst}")
        try:
            with Image.open(dst) as im:
                if im.format != "JPEG" or im.size != (1200, 630):
                    problems.append(f"not a 1200x630 JPEG: {dst}")
                im.verify()
        except Exception as e:
            problems.append(f"unreadable: {dst} ({e})")
    print(f"site cards: {len(jobs)} listed, {len(problems)} problems")
    return problems


if __name__ == "__main__":
    cmd, path = sys.argv[1], sys.argv[2]
    if cmd == "prepare":
        prepare(path)
        sys.exit(0)
    probs = golden(path) if cmd == "golden" else site(path)
    print("\n".join(probs[:50]))
    sys.exit(1 if probs else 0)
