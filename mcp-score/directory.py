"""Static name index and bounded, deterministic name neighbours."""

from collections import defaultdict
from functools import lru_cache
from html import escape
import re
import string
from urllib.parse import quote

STOP = set(
    "a an and the of for in to with from on by at is as or mcp mcpserver server servers service services api tool tools toolkit client protocol model context ai agent agents integration connector official assistant plugin app data search manager remote local test demo example simple python node typescript go sdk http proxy bridge access open source system web based using provides that this your you can via allows get use create manage support".split()
)
TOKEN = re.compile(r"[^\W_]{2,}", re.UNICODE)


def words(text):
    return set(TOKEN.findall((text or "").casefold())) - STOP


def neighbours(rows, title):
    # Ignore frequent terms and bound the work even for thousands of identical names.
    ordered = sorted(rows, key=lambda r: r["name"])
    buckets = defaultdict(list)
    names = defaultdict(list)
    keys = []
    rare = {}

    @lru_cache(maxsize=2048)
    def description(i):
        return words((ordered[i].get("description") or "")[:480])

    for i, r in enumerate(ordered):
        key = title(r).strip().casefold()
        keys.append(key)
        tokens = words(key)
        parts = re.findall(r"[^\W_]+", key)
        if key and (not parts or any(part not in STOP for part in parts)):
            names[key].append(i)
        for token in tokens:
            buckets[token].append(i)
        # Store singletons as integers. Discard the list once a term is common.
        for token in description(i):
            hit = rare.get(token)
            if hit is None:
                rare[token] = i
            elif isinstance(hit, int):
                if hit >= 0:
                    rare[token] = [hit, i]
            elif len(hit) < 32:
                hit.append(i)
            else:
                rare[token] = -1

    result = {}
    for i, r in enumerate(ordered):
        same = names.get(keys[i], ())
        candidates = dict.fromkeys(same[:64], 10000)
        if len(same) <= 4:
            for token in words(keys[i]):
                ids = buckets[token]
                if len(ids) <= 64:
                    for j in ids:
                        candidates[j] = candidates.get(j, 0) + 1000 // len(ids)
        candidates.pop(i, None)
        if len(candidates) < 4:
            extra = {}
            for token in description(i):
                ids = rare[token]
                if isinstance(ids, list):
                    for j in ids:
                        if j != i and j not in candidates:
                            extra[j] = extra.get(j, 0) + 1000 // len(ids)
            for j in sorted(extra, key=lambda j: (-extra[j], j))[: 4 - len(candidates)]:
                candidates[j] = 0
        if candidates:
            same_set = set(same[:64])

            def rank(j):
                return j not in same_set, -candidates[j], -len(description(i) & description(j)), j

            result[r["name"]] = [ordered[j] for j in sorted(candidates, key=rank)[:4]]
    description.cache_clear()
    return result


def pager(current, total, url, T):
    if total < 2:
        return ""
    items = []
    if current > 1:
        items.append(f'<a rel="prev" href="{url(current - 1)}">{T("Previous", "上一页")}</a>')
    previous = 0
    for n in range(1, total + 1):
        if total > 50 and abs(current - n) > 4 and n not in (1, total):
            continue
        if n > previous + 1:
            items.append("…")
        previous = n
        items.append(f'<span aria-current="page">{n}</span>' if n == current else f'<a href="{url(n)}">{n}</a>')
    if current < total:
        items.append(f'<a rel="next" href="{url(current + 1)}">{T("Next", "下一页")}</a>')
    return '<div class="pages">' + "".join(items) + "</div>"


def bucket(c):
    return c if c in string.ascii_lowercase and c else "digits" if c and c in string.digits else "other"


def path(prefix, page=1):
    return "mcp/browse/" + "".join(k + "/" for k in prefix) + (f"page/{page}/" if page > 1 else "")


def directory(rows, title, T, frame, search, site, tiers):
    search_cache = {}
    groups = defaultdict(list)
    for r in sorted(rows, key=lambda r: (title(r).lower(), r["name"])):
        key = title(r).lower()
        prefix = bucket(key[:1]), bucket(key[1:2])
        groups[prefix].append(r)
    counts = {(): len(rows)}
    for pair, entries in groups.items():
        counts[pair] = len(entries)
        counts[pair[:1]] = counts.get(pair[:1], 0) + len(entries)

    def label(k):
        return {"digits": "0–9", "other": T("Other", "其他")}.get(k, k.upper())

    def row(r, root):
        tier = r.get("tier") or "pending"
        name = r["name"]
        score = r["score"] if r["score"] is not None else "—"
        return (
            f'<a class="drow" href="{root}mcp/s/{quote(name, safe="/@:+")}/"><b>{escape(title(r))}</b>'
            f'<code>{escape(name)}</code><span><img src="{root}assets/planets/{tier}.webp" alt="" width="64" height="64" loading="lazy">{T(*tiers[tier])}</span><strong>{score}</strong>↗</a>'
        )

    for prefix, count in sorted(counts.items()):
        pages = (count + 99) // 100 if len(prefix) == 2 else 1
        for n in range(1, pages + 1):
            here = path(prefix, n)
            root = "../" * here.count("/")
            if root not in search_cache:
                search_cache[root] = search(root, T, directory=True)

            def letters(base):
                items = []
                for k in (*string.ascii_lowercase, "digits", "other"):
                    sub = base + (k,)
                    text = label(k)
                    if base and len(base[0]) == len(k) == 1:
                        text = base[0].upper() + k
                    if sub not in counts:
                        items.append(f"<span>{text}</span>")
                    else:
                        active = ' aria-current="true"' if prefix[: len(sub)] == sub else ""
                        items.append(f'<a href="{root}{path(sub)}"{active}>{text}</a>')
                return "<div>" + "".join(items) + "</div>"

            code = (
                "".join(prefix).upper().capitalize()
                if all(len(k) == 1 for k in prefix)
                else " · ".join(map(label, prefix))
            )
            heading = (code + " · " if code else "") + T(f"{count:,} tools", f"{count:,} 个工具")
            if len(prefix) == 2:
                listing = T(f"Page {n} of {pages} · Up to 100 per page", f"第 {n} / {pages} 页 · 每页最多 100 个")
                listing += (
                    '<div class="dlist">'
                    + "".join(row(r, root) for r in groups[prefix][(n - 1) * 100 : n * 100])
                    + "</div>"
                )
                listing += pager(n, pages, lambda i: root + path(prefix, i), T)
            else:
                listing = (
                    '<div class="buckets">'
                    + "".join(
                        f'<a href="{root}{path(sub)}">{label(sub[-1])}<b>{size:,}</b></a>'
                        for sub, size in sorted(counts.items(), key=lambda x: (len(x[0][-1:] and x[0][-1]) > 1, x[0]))
                        if sub[:-1] == prefix and sub
                    )
                    + "</div>"
                )
            body = f"""<div class="directory"><div class="line"><div><div class="tag">{T("MCP Transparency Score", "MCP 透明度分")}</div>
<h1>{T("Tool directory", "工具目录")}</h1>{T(f"{len(rows):,} tools in total", f"共 {len(rows):,} 个工具")}</div>
<div class="find">{search_cache[root]}</div></div>
<div id="letters">{letters(())}{letters(prefix[:1]) if prefix else ""}</div>
<div class="line"><h2>{heading}</h2><a href="{root}mcp/#tiers">{T("About tiers", "等级说明")} →</a></div>
{listing}</div>"""
            key = " / ".join(prefix).upper() or "A–Z"
            yield (
                here,
                frame(
                    f"MCP tools · {key} · {n} | 工具目录 · Synthfide",
                    f"Browse {count:,} MCP tools by name ({key}), page {n} of {pages}. 查看工具的公开资料和透明度分。",
                    body,
                    root,
                    site + "/" + here,
                ),
            )
