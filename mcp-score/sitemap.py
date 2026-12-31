"""Sitemap of the built site, so search engines and crawlers find every public page.

  python sitemap.py SITE

writes SITE/sitemap.xml (a sitemap index) and SITE/sitemap-N.xml (at the site root, so each may list any page), at most 45,000 pages each (the protocol allows
50,000). A page is listed at its own path;
pages marked noindex (the 404 page) are left out, and so is any page whose canonical address is another page, on this site or another.
"""

import check_sample
import html
import os
import re
import sys
from urllib.parse import quote
from xml.sax.saxutils import escape

SITE = "https://synthfide.com"
PER_FILE = 45_000
HEAD = 6000  # bytes read from each page: the <head> holds the canonical link and the robots tag
CANON = re.compile(rb'<link rel="canonical" href="([^"]+)"')
NOINDEX = re.compile(rb'<meta name="robots" content="[^"]*noindex')


def url_of(rel):
    """Site path of a page file: a/b/index.html -> /a/b/, index.html -> /."""
    rel = rel.replace(os.sep, "/")
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[: -len("index.html")]
    return "/" + rel


def loc(u):
    """A URL as a sitemap may carry it: characters outside ASCII and spaces percent-encoded, nothing else changed."""
    return quote(u, safe="/:@&=+$,;~!*'()-._?#%")


def pages(site):
    """Sorted, unique page URLs of the site."""
    out = set()
    for d, dirs, fs in os.walk(site):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for f in fs:
            if not f.endswith(".html"):
                continue
            rel = os.path.relpath(os.path.join(d, f), site)
            if rel == "404.html":
                continue
            with open(os.path.join(d, f), "rb") as fh:
                head = fh.read(HEAD)
            if NOINDEX.search(head):
                continue
            own = SITE + url_of(rel)
            m = CANON.search(head)
            if m:
                c = html.unescape(m.group(1).decode("utf-8", "replace"))
                if c.rstrip("/") != own.rstrip("/"):
                    continue  # another page is the one to list
            out.add(own)
    return sorted(out)


def write(site, urls, today=None):
    """The sitemap files; returns how many were written (index excluded)."""
    prefix = SITE + "/mcp/s/"
    regular, samples = [], {}
    for url in urls:
        key = check_sample.shard(url[len(prefix) : -1]) if url.startswith(prefix) and url.endswith("/") else None
        (regular if key is None else samples.setdefault(key, [])).append(url)
    parts = {i // PER_FILE + 1: regular[i : i + PER_FILE] for i in range(0, len(regular), PER_FILE)}
    if not parts and not samples:
        parts[1] = []
    for key, sample in sorted(samples.items()):
        if key in parts or len(sample) > PER_FILE:
            raise ValueError("sitemap shard capacity exceeded")
        parts[key] = sample
    for i, part in parts.items():
        body = "".join(f"<url><loc>{escape(loc(u))}</loc></url>\n" for u in part)
        with open(os.path.join(site, f"sitemap-{i}.xml"), "w", encoding="utf-8") as f:
            f.write(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</urlset>\n'
            )
    lm = f"<lastmod>{today}</lastmod>" if today else ""
    idx = "".join(f"<sitemap><loc>{SITE}/sitemap-{i}.xml</loc>{lm}</sitemap>\n" for i in parts)
    with open(os.path.join(site, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{idx}</sitemapindex>\n'
        )
    return len(parts)


if __name__ == "__main__":
    import datetime as dt

    s = sys.argv[1]
    u = pages(s)
    n = write(s, u, dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"))
    print(f"sitemap: {len(u)} pages in {n} file(s)")
