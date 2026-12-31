"""MCP servers listed in other public directories but not in the official MCP Registry.

Stdlib only. Usage:
  python sources.py fetch DIR [--budget-minutes N]   update DIR/mcpso.json and DIR/lists.json
  python sources.py lists DIR                         update DIR/lists.json only (no mcp.so)
  python sources.py merge REGISTRY.json DIR [--previous LAST_REGISTRY.json] [--expect URL]
                                                     add the servers missing from the Registry to REGISTRY.json
  python sources.py check-pages SITE URL [--strict]
                                               stop when SITE has less than half the directory pages live at URL
                                               (--strict: also when URL cannot be read; used by the deploy)
  python sources.py stamp SITE                 write SITE/mcp/directories.json (the count the next run checks against)

What is read, and why it is allowed:
  mcp.so               no API. Its robots.txt allows the sitemap and the /servers/ pages, and its terms of service
                       set no limit on reading them. We read the sitemap, then only pages that are new or whose
                       lastmod changed, one at a time with a pause, within a daily time budget. Only the repoUrl
                       field is kept.
  awesome-mcp-servers  punkpeye/awesome-mcp-servers and wong2/awesome-mcp-servers, both MIT licensed, read from
                       raw.githubusercontent.com.
  Docker MCP Registry  docker/mcp-registry (MIT): the source.project of each servers/<name>/server.yaml, read from one
                       archive of the repository.
Glama, PulseMCP and Smithery are not read: their APIs need a key or a partner agreement, and Glama's terms do not
allow its data in a product like this one without a written licence. Smithery's old API closed on 31 October 2026.

Only one fact is taken from a directory: the GitHub repository it lists. Every point of the score comes from our own
reading of GitHub, npm and PyPI, exactly as for a Registry server. A server is added only when no Registry entry lists
its repository. Its name is github.com/<owner>/<repo> in lower case: a name no Registry entry can have, so it is never
taken for a verified Registry namespace. When a directory cannot be read, or its list suddenly shrinks by more than
half, its last good list is kept, so a network problem never removes servers.
"""

import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

import scan as SC

LISTING = "com.synthfide/listing"  # _meta key of an entry that comes from another directory
MCPSO_SITEMAP = "https://mcp.so/sitemap.xml"
LISTS = {  # id -> (README address, page shown to people)
    "awesome-mcp-servers": (
        "https://raw.githubusercontent.com/punkpeye/awesome-mcp-servers/HEAD/README.md",
        "https://github.com/punkpeye/awesome-mcp-servers",
    ),
    "wong2/awesome-mcp-servers": (
        "https://raw.githubusercontent.com/wong2/awesome-mcp-servers/HEAD/README.md",
        "https://github.com/wong2/awesome-mcp-servers",
    ),
}
DOCKER = (
    "https://codeload.github.com/docker/mcp-registry/tar.gz/HEAD",
    "https://github.com/docker/mcp-registry/tree/main/servers/",
)
SOURCES = {  # id -> display name and home page, for pages and the API
    "mcp.so": ("mcp.so", "https://mcp.so/"),
    "docker-mcp-registry": ("Docker MCP Registry", "https://github.com/docker/mcp-registry"),
    "awesome-mcp-servers": ("awesome-mcp-servers", "https://github.com/punkpeye/awesome-mcp-servers"),
    "wong2/awesome-mcp-servers": ("awesome-mcp-servers (wong2)", "https://github.com/wong2/awesome-mcp-servers"),
}
# GitHub paths that are not repositories, and repositories that are directories, not servers
NOT_OWNERS = {
    "orgs",
    "topics",
    "sponsors",
    "features",
    "apps",
    "marketplace",
    "settings",
    "collections",
    "about",
    "login",
    "join",
    "explore",
    "search",
    "trending",
    "notifications",
    "pricing",
    "enterprise",
    "site",
}
NOT_REPOS = {
    ("punkpeye", "awesome-mcp-servers"),
    ("wong2", "awesome-mcp-servers"),
    ("appcypher", "awesome-mcp-servers"),
    ("chatmcp", "mcp-directory"),
    ("chatmcp", "mcpso"),
    ("modelcontextprotocol", "servers"),
    ("modelcontextprotocol", "registry"),
    ("docker", "mcp-registry"),
}
PREFIX = "github.com/"  # names of servers from other directories: github.com/<owner>/<repo>, lower case
GH_URL = re.compile(
    r"https?://(?:www\.)?github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([A-Za-z0-9_.-]{1,100})(/[^\s)\"'<>#?]*)?",
    re.I,
)


def _load(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_repo(url):
    """(owner, repo, subpath) of a GitHub repository address, or None. subpath is "" for the repository root."""
    url = (url or "").strip()
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url) or "\\" in url or "%" in url:
        return None  # one plain address only: a browser resolves "x%20/../../y", "x\\..\\y" or "x /../y" elsewhere
    m = GH_URL.match(url)
    if not m or url[m.end() :][:1] not in ("", "#", "?"):
        return None  # the whole address must be read, not only its start
    if any(x in (".", "..") for x in (m.group(3) or "").split("/")):
        return None  # a path that climbs out of the repository names another one
    owner, repo, rest = m.group(1), re.sub(r"\.git$", "", m.group(2)), (m.group(3) or "").rstrip("/")
    if owner.lower() in NOT_OWNERS or repo in (".", "..") or not repo:
        return None
    if (owner.lower(), repo.lower()) in NOT_REPOS:
        return None
    sub = ""
    t = re.match(r"/(?:tree|blob)/[^/]+/(.+)", rest)
    if t:
        sub = t.group(1).strip("/")
    elif rest:
        return None  # an issue, wiki, release or other page, not the repository
    return owner, repo, sub


# ---------------------------------------------------------------- mcp.so
LOC = re.compile(r"<url>\s*<loc>([^<]+)</loc>(?:\s*<lastmod>([^<]+)</lastmod>)?", re.S)
# The page's data is the router state. Real mcp.so pages carry it in one of two layouts of data scripts
# (<script data-tsr-stream-part="">, read as a browser does): three scripts (start-up code, the assignment, the closing code) or one script
# holding all three; the start-up and closing code are below, copied from real pages. The page's data scripts must
# be exactly one of those layouts, and the page must name $_TSR nowhere else. The whole state is read with a strict parser for the literal syntax the router writes; its matches
# list must hold exactly one match for the page ({i:"...#servers#<page slug>",l:{server:{slug:"<page slug>",
# repoUrl:"...",...}}}). Anything else, including a second mention of the router anywhere: the page is not read.
TSR_ATTRS = ' data-tsr-stream-part=""'  # the tag exactly as written
# what a browser reads as markup: comments, and elements whose content is raw text (a script's code, or text that never
# runs, such as a textarea's); template and plaintext are not followed, so a page with them is not read
_HTML = re.compile(
    r"<!--|<(script|title|textarea|style|xmp|iframe|noembed|noframes|noscript)\b([^>]*)>|<(?:template|plaintext)\b",
    re.I,
)


def _scripts(text):
    """[(attributes, code)] of every script element a browser would see in the page, in order; None when the page
    has markup this reader does not follow."""
    out, i = [], 0
    while True:
        m = _HTML.search(text, i)
        if not m:
            return out
        if m.group(0) == "<!--":
            if text.startswith(">", m.end()) or text.startswith("->", m.end()):
                i = text.index(">", m.end()) + 1  # <!--> and <!---> are empty comments
                continue
            e = text.find("-->", m.end())
            if e < 0:
                return out  # the rest of the page is a comment
            i = e + 3
            continue
        if not m.group(1):
            return None
        name = m.group(1).lower()
        end = re.compile("</" + name, re.I | re.A).search(text, m.end())  # on the text itself: lower() can move it
        if not end:
            return None
        e = end.start()
        if name == "script":
            out.append((m.group(2), text[m.end() : e]))
        i = e + 2


ROUTER, CALL = "$_TSR.router=($R=>", ')($R["tsr"])'
TSR_BEFORE = (
    '(self.$R=self.$R||{})["tsr"]=[];self.$_TSR={h(){this.hydrated=!0,this.c()},e(){this.streamEnded=!0,'
    "this.c()},c(){this.hydrated&&this.streamEnded&&(delete self.$_TSR,delete self.$R.tsr)},p(e){this."
    "initialized?e():this.buffer.push(e)},buffer:[]};"
)
TSR_AFTER = (
    ";$_TSR.e();{let s=document.currentScript,p;while((p=s.previousElementSibling)&&p.hasAttribute("
    "'data-tsr-stream-part'))p.remove();s.remove()}"
)
STOP = "stop"  # the site asked us to slow down or refused: stop for today


def _own_part(u):
    """Whether a part named in the sitemap is one of mcp.so's own server lists: the site never chooses another host."""
    try:
        p = urllib.parse.urlsplit(u)
        return (
            (p.scheme, p.netloc, p.path) == ("https", "mcp.so", "/sitemap.xml")
            and "#" not in u
            and re.fullmatch(r"section=servers(&page=[0-9]{1,4})?", p.query) is not None
        )
    except ValueError:
        return False


def mcpso_sitemap(deadline=None):
    """{page URL: lastmod} for every server page; STOP when the site answered 403 or 429; None when the sitemap
    could not be read completely. One try per file: a site that asks to slow down is never asked again today.
    deadline (time.time()): no request starts after it, even when the caller stopped waiting for this one."""
    if deadline is not None and time.time() >= deadline:
        return None
    st, body = SC.http(MCPSO_SITEMAP, limit=2_000_000, retries=0, raw=True)
    if st in (403, 429):
        return STOP
    if st != 200:
        return None
    idx = [u.replace("&amp;", "&") for u in re.findall(r"<loc>([^<]+)</loc>", body.decode("utf-8", "ignore"))]
    parts = [u for u in dict.fromkeys(idx) if _own_part(u)]
    if not parts:
        return None
    pages = {}
    for u in parts:
        time.sleep(1)
        if deadline is not None and time.time() >= deadline:
            return None
        st, body = SC.http(u, limit=20_000_000, retries=0, raw=True)
        if st in (403, 429):
            return STOP
        if st != 200:
            return None  # a partial list would look like removals
        for loc, mod in LOC.findall(body.decode("utf-8", "ignore")):
            loc = loc.strip()
            if loc.startswith("https://mcp.so/servers/") and "?" not in loc:
                pages[loc] = (mod or "").strip()
    return pages or None


def mcpso_page(url, deadline=None):
    """{"repo": GitHub address or None} from one server page; {"gone": True} for a removed page; STOP when the
    site answered 403 or 429; None when the page could not be read now. deadline (time.time()): no request starts
    after it, even when the caller stopped waiting for this one."""
    if deadline is not None and time.time() >= deadline:
        return None
    st, body = SC.http(url, limit=1_500_000, retries=0, raw=True)
    if st in (403, 429):
        return STOP
    if st == 404:
        return {"gone": True}
    if st != 200:
        return None
    read, repo = page_repo(body.decode("utf-8", "ignore"), url.rstrip("/").rsplit("/", 1)[-1])
    return {"repo": repo} if read else None  # data not as expected: read again another day


_WS = re.compile(r"\s*")
_REF = re.compile(r"\$R\[\d+\]")
_KEY = re.compile(r"[A-Za-z_$][\w$]*")
_STR = re.compile(r'"((?:[^"\\\r\n]|\\.)*)"')  # a line break inside a string is a syntax error
_LIT = re.compile(
    r"(?:null|undefined|void 0|true|false|!0|!1|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\$R\[\d+\]"
    r'|new Date\("[0-9TZ:.+-]*"\))(?![\w$])'
)


class _Bad(Exception):
    pass


_OTHER = object()  # a literal that is not null: true, a number, undefined, a reference, a date


def _value(s, i, depth=0):
    """(value, end) of one literal at s[i]: a string (str, as written), an object (list of (key, value) in order),
    an array (tuple), null (None) or any other literal (_OTHER). Raises _Bad for anything else, such as an operator
    or a call."""
    if depth > 60:
        raise _Bad
    m = _REF.match(s, i)
    if m and s.startswith("=", m.end()):  # $R[n]=value: the serializer naming a value
        i = m.end() + 1
    c = s[i : i + 1]
    if c == '"':
        m = _STR.match(s, i)
        if not m:
            raise _Bad
        return m.group(1), m.end()
    if c == "{":
        fields, i = [], _WS.match(s, i + 1).end()
        if s.startswith("}", i):
            return fields, i + 1
        while True:
            m = _STR.match(s, i) or _KEY.match(s, i)
            if not m:
                raise _Bad
            key = m.group(1) if m.re is _STR else m.group(0)
            if "\\" in key:
                raise _Bad  # an escaped key name (repo\u0055rl) could repeat another key unseen
            i = _WS.match(s, m.end()).end()
            if not s.startswith(":", i):
                raise _Bad
            v, i = _value(s, _WS.match(s, i + 1).end(), depth + 1)
            fields.append((key, v))
            i = _WS.match(s, i).end()
            if s.startswith(",", i):
                i = _WS.match(s, i + 1).end()
            elif s.startswith("}", i):
                return fields, i + 1
            else:
                raise _Bad
    if c == "[":
        items, i = [], _WS.match(s, i + 1).end()
        if s.startswith("]", i):
            return tuple(items), i + 1
        while True:
            v, i = _value(s, i, depth + 1)
            items.append(v)
            i = _WS.match(s, i).end()
            if s.startswith(",", i):
                i = _WS.match(s, i + 1).end()
            elif s.startswith("]", i):
                return tuple(items), i + 1
            else:
                raise _Bad
    m = _LIT.match(s, i)
    if not m:
        raise _Bad
    return (None if m.group(0) == "null" else _OTHER), m.end()


def _one(fields, key, kind):
    """The value of `key` when the object names it exactly once and the value is of `kind`, else raises _Bad."""
    vals = [v for k, v in fields if k == key]
    if len(vals) != 1 or not isinstance(vals[0], kind):
        raise _Bad
    return vals[0]


def page_repo(text, slug):
    """(read, address) for the page of `slug`: read is False when the page's data cannot be read as expected (then
    the page is tried again another day); address is the GitHub address of its repoUrl, or None when it has none."""
    found = _scripts(text)
    if found is None:
        return False, None
    scripts = [code for attrs, code in found if attrs == TSR_ATTRS]
    if len(scripts) == 3 and scripts[0] == TSR_BEFORE[:-1] and scripts[2] == TSR_AFTER[1:]:
        script, at, tail = scripts[1], 0, CALL
    elif len(scripts) == 1:
        script, at, tail = scripts[0], len(TSR_BEFORE), CALL + TSR_AFTER
    else:
        return False, None
    if (
        not script.startswith(ROUTER + "$R[0]={", at)
        or not script.startswith(TSR_BEFORE[:at])
        or text.count("$_TSR") != (TSR_BEFORE + ROUTER + TSR_AFTER).count("$_TSR")
        or text.count("data-tsr-stream-part") != len(scripts) + TSR_AFTER.count("data-tsr-stream-part")
    ):
        return False, None  # not one of the two layouts, or $_TSR or a data script somewhere else in the page
    at += len(ROUTER)
    want = "#servers#" + (slug or "").lower()
    try:
        state, end = _value(script, at)
        if script[end:] != tail or not isinstance(state, list):
            raise _Bad  # the script must end as the router writes it: nothing else is done with the state
        matches = _one(state, "matches", tuple)
        if not all(isinstance(x, list) for x in matches):
            raise _Bad
        ids = [_one(x, "i", str) for x in matches]
        if any("\\" in i for i in ids):
            raise _Bad  # an escape could spell the page's id unseen
        own = [x for x, i in zip(matches, ids) if i.lower().endswith(want)]
        if len(own) != 1:
            raise _Bad
        server = _one(_one(own[0], "l", list), "server", list)
        name = _one(server, "slug", str)
        if "\\" in name or name.lower() != (slug or "").lower():
            raise _Bad
        vals = [v for k, v in server if k == "repoUrl"]
        if len(vals) != 1 or not (vals[0] is None or isinstance(vals[0], str)):
            raise _Bad
    except _Bad:
        return False, None
    v = vals[0]
    if v is not None and "\\" in v:
        return False, None
    if not v:
        return True, None  # the page names no repository (null or "")
    ok = re.match(r"https?://(?:www\.)?github\.com/", v) and parse_repo(v)
    return True, (v if ok else None)


def repo_field(text, slug):
    """The GitHub address in repoUrl of the page's own server (see page_repo), or None."""
    return page_repo(text, slug)[1]


def _within(fn, arg, secs):
    """fn(arg), or None when it takes longer than secs: a host that sends a page a byte at a time never holds the
    job (socket timeouts count each read, not the whole answer)."""
    import threading

    box = []
    t = threading.Thread(target=lambda: box.append(fn(arg)), daemon=True)
    t.start()
    t.join(secs)
    _within.finished = not t.is_alive()
    return box[0] if box else None


_within.finished = True


def _repos(pages):
    """Distinct whole repositories the pages list: what the merge can use, so a redesign that points every page at one
    address counts as one."""
    out = set()
    for p in pages.values():
        r = parse_repo(p.get("repo") or "")
        if r and not r[2]:
            out.add((r[0].lower(), r[1].lower()))
    return len(out)


def fetch_mcpso(path, budget_s=3600, pause=1.0, sitemap=None, page=None, now=None, sleep=time.sleep, clock=time.time):
    """Bring DIR/mcpso.json up to date, one page at a time with a pause: pages never read first, then pages whose
    lastmod changed. The time budget is per UTC day and counts the sitemap too, so a second run on the same day only
    uses what is left; a 403 or 429 stops reading until the next day. The list is saved only when it still holds at
    least half the repositories it held before, so a site redesign that hides repoUrl never empties it.
    Returns (pages read, pages left), with pages left None when nothing was read."""
    sitemap, page = sitemap or mcpso_sitemap, page or mcpso_page
    stamp = now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    day = stamp[:10]
    old = _load(path, {})
    state = (
        old.get("today") if (old.get("today") or {}).get("day") == day else {"day": day, "spent_s": 0, "stopped": False}
    )
    left_s = budget_s - state["spent_s"]

    def save(doc):
        doc["today"] = state
        SC._save(doc, path)

    if state["stopped"] or left_s <= 0:
        print("mcp.so: today's reading is done (time budget used or the site asked to slow down)", flush=True)
        return 0, None
    start = clock()
    end = start + left_s  # fixed once, from the same reading of the clock: no request of today starts after it
    if os.environ.get("DIRECTORY_DAY"):
        if day != os.environ["DIRECTORY_DAY"] or time.strftime("%Y-%m-%d", time.gmtime(start)) != day:
            raise ValueError("directory slot expired")
        end = min(end, (int(start) // 86400 + 1) * 86400)
        left_s = end - start
    pages = dict(old.get("pages") or {})
    now_ = clock()
    dl = min(end, now_ + 600)
    sm = _within(sitemap, dl, max(0, dl - now_))
    if sm == STOP:
        state.update(stopped=True, spent_s=state["spent_s"] + clock() - start)
        save(dict(old, attempted_at=stamp))
        print("mcp.so: the site asked to slow down; stopping until tomorrow", flush=True)
        return 0, None
    if sm is None and not _within.finished:
        state["stopped"] = True  # the request is still running in the background: never start a second one today
    if sm is None or (old.get("sitemap_pages") and len(sm) < old["sitemap_pages"] / 2):
        state["spent_s"] += clock() - start
        save(dict(old, attempted_at=stamp))
        print(
            "mcp.so: sitemap not readable or much shorter than last time; keeping the last list of",
            len(pages),
            "pages",
            flush=True,
        )
        return 0, None
    pages = {u: p for u, p in pages.items() if u in sm}  # pages no longer in the sitemap were removed from mcp.so
    todo = [u for u in sm if u not in pages or (sm[u] and sm[u] != pages[u].get("lastmod"))]
    todo.sort(key=lambda u: (u in pages, sm[u], u))
    done, last_save, base = 0, clock(), state["spent_s"]
    for u in todo:
        if clock() - start >= left_s:
            break
        sleep(pause)
        rest = left_s - (clock() - start)  # checked again after the pause, so no request starts past the budget
        if rest <= 0:
            break
        now_ = clock()
        dl = min(end, now_ + 90)
        r = _within(lambda a: page(*a), (u, dl), max(0, dl - now_))
        if r is None and not _within.finished:
            # the request is still running in the background: stop for today rather than start a second one
            state["stopped"] = True
            print("mcp.so: a page did not finish in time; stopping for today", flush=True)
            break
        if r == STOP:  # before the checkpoint below, so no saved state ever says the site may still be read today
            state.update(stopped=True, spent_s=base + clock() - start)
            save(dict(old, attempted_at=stamp))
            print("mcp.so: the site asked to slow down; stopping until tomorrow", flush=True)
            break
        if clock() - last_save > 300 and _repos(pages) >= _repos(old.get("pages") or {}) / 2:
            # checkpoint every 5 minutes, so a job stopped from outside keeps what it read and the time it used
            state["spent_s"] = base + clock() - start
            save(dict(old, pages=dict(pages), attempted_at=stamp))
            last_save = clock()
        if r is None:
            continue  # not readable now: read again next time
        if r.get("gone"):
            pages.pop(u, None)
            continue
        pages[u] = {"lastmod": sm[u], "repo": r["repo"], "read_at": stamp}
        done += 1
    state["spent_s"] = base + clock() - start
    left = sum(1 for u in sm if u not in pages or (sm[u] and sm[u] != pages[u].get("lastmod")))
    before = _repos(old.get("pages") or {})
    if before and _repos(pages) < before / 2:
        save(dict(old, attempted_at=stamp))
        print(f"mcp.so: repositories would drop from {before} to {_repos(pages)}; keeping the last list", flush=True)
        return done, left
    doc = {
        "pages": pages,
        "sitemap_pages": len(sm),
        "pending": left,
        "attempted_at": stamp,
        "synced_at": stamp if left == 0 else old.get("synced_at"),
    }  # synced: every page read, none waiting
    save(doc)
    print(f"mcp.so: {len(sm)} server pages, {done} read now, {left} still to read", flush=True)
    return done, left


# ---------------------------------------------------------------- open lists
ITEM = re.compile(r"^\s*[-*]\s+(?:\*\*)?\[([^\]]+)\]\((https?://(?:www\.)?github\.com/[^)\s]+)\)(.*)$")


def parse_list(text):
    """[(GitHub address, short description)] for every list item whose first link is a GitHub repository."""
    out = []
    for line in text.splitlines():
        m = ITEM.match(line)
        if not m:
            continue
        rest = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", m.group(3))  # badges and icons
        rest = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", rest)
        rest = re.sub(r"[`*_]|<[^>]+>", "", rest)
        rest = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", rest)
        desc = re.sub(r"^\s*[-–—:]\s*", "", re.sub(r"\s+", " ", rest)).strip()
        out.append((m.group(2), desc[:300]))
    return out


def _scalar(v):
    """A plain one-line YAML value: quotes around it removed, a trailing # comment dropped. None for anything else
    (a block or flow value, an anchor, a tag, a quote that does not close)."""
    v = v.strip()
    q = re.fullmatch(r"(['\"])([^'\"]*)\1(?:\s+#.*)?", v)
    if q:
        return q.group(2)
    if v[:1] in ("'", '"', "|", ">", "&", "*", "!", "[", "{"):
        return None
    return re.sub(r"\s+#.*$", "", v)


def _source_fields(yaml_text):
    """{key: value} of the top-level `source:` block of a server.yaml, or None unless every line of it is a plain
    `key: value` at one indent (blank and comment lines allowed). Anything else, such as a value that goes on over
    another line, is refused whole rather than read in part."""
    lines = re.split(r"\r\n|\r|\n", yaml_text)  # YAML line breaks: CR LF, CR or LF
    at = [i for i, l in enumerate(lines) if re.fullmatch(r"source:[ \t]*(?:#.*)?", l.rstrip())]
    if len(at) != 1:
        return None
    out, indent = {}, None
    for l in lines[at[0] + 1 :]:
        if not l.strip() or l.strip().startswith("#"):
            continue
        if not l[0].isspace():
            break  # the next top-level key
        m = re.fullmatch(r"([ \t]+)([A-Za-z_][\w-]*):(?:[ \t]+(.*))?", l.rstrip())
        if not m or (indent is not None and m.group(1) != indent) or m.group(2) in out:
            return None
        indent = m.group(1)
        v = _scalar(m.group(3) or "")
        if v is None:
            return None
        out[m.group(2)] = v
    return out


def parse_docker(tar_bytes):
    """[(GitHub address, server directory name)] from an archive of docker/mcp-registry. A server in a subfolder of
    its repository gets the address of that folder, so it is left out like any other monorepo package. When Docker
    builds from its own fork, the original repository (upstream) is the one listed."""
    import io, tarfile

    out = []
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as t:
        for m in t:
            parts = m.name.split("/")
            if (
                not m.isfile()
                or len(parts) != 4
                or parts[1] != "servers"
                or parts[3] != "server.yaml"
                or m.size > 200_000
            ):
                continue
            f = _source_fields(t.extractfile(m).read().decode("utf-8", "ignore"))
            if not f:
                continue
            proj = f.get("upstream") or f.get("project") or ""
            r = parse_repo(proj)
            if not proj.startswith("https://github.com/") or any(c in proj for c in "?#") or not r or r[2]:
                continue  # one plain repository root, read whole
            url = proj.rstrip("/").removesuffix(".git")
            sub = f.get("directory", "").strip("/")
            if sub and (parse_repo(url + "/tree/HEAD/" + sub) or ("", "", ""))[2] != sub:
                continue  # a folder that cannot be read as one plain path
            out.append((url + ("/tree/HEAD/" + sub if sub else ""), parts[2]))
    return out


def _distinct(items):
    """Distinct whole repositories in a list of [address, ...] items."""
    out = set()
    for it in items or []:
        r = parse_repo(it[0])
        if r and not r[2]:
            out.add((r[0].lower(), r[1].lower()))
    return len(out)


def _keep(lid, new, old):
    """The new list, unless it is empty or holds less than half the distinct repositories of the last good one
    (a partial read, or a list whose links all point to one place, is not removals)."""
    if new and _distinct(new) >= _distinct(old) / 2:
        return new, True
    print(
        f"{lid}: not readable or much shorter than last time; keeping the last copy ({len(old or [])} items)",
        flush=True,
    )
    return old or [], False


def fetch_lists(path, get=None, now=None):
    """DIR/lists.json: {"lists": {id: [[address, description or directory], ...]}, "synced_at": {id: time}}."""
    get = get or (lambda u: SC.http(u, limit=40_000_000))
    old = _load(path, {})
    lists, synced = dict(old.get("lists") or {}), dict(old.get("synced_at") or {})
    stamp = now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for lid, (url, _) in LISTS.items():
        st, body = get(url)
        items = [list(i) for i in parse_list(body.decode("utf-8", "ignore"))] if st == 200 else []
        lists[lid], ok = _keep(lid, items, lists.get(lid))
        if ok:
            synced[lid] = stamp
        print(f"{lid}: {len(lists[lid])} items", flush=True)
    st, body = get(DOCKER[0])
    try:
        items = [list(i) for i in parse_docker(body)] if st == 200 else []
    except Exception:
        items = []
    lists["docker-mcp-registry"], ok = _keep("docker-mcp-registry", items, lists.get("docker-mcp-registry"))
    if ok:
        synced["docker-mcp-registry"] = stamp
    print(f"docker-mcp-registry: {len(lists['docker-mcp-registry'])} servers", flush=True)
    SC._save({"lists": lists, "synced_at": synced}, path)
    return lists


# ---------------------------------------------------------------- merge
def _norm(url):
    r = SC.parse_github(url or "")
    return (r[0].lower(), r[1].lower()) if r else None


def listing(entry):
    """The other directories an entry comes from, or None for a Registry entry."""
    return ((entry or {}).get("_meta") or {}).get(LISTING)


def external_entries(registry, src_dir):
    """Registry-shaped entries for servers listed elsewhere whose repository no Registry entry lists."""
    have_repo = set()
    for e in registry:
        r = _norm((e["server"].get("repository") or {}).get("url"))
        if r:
            have_repo.add(r)  # also a package in a subfolder: the repository is already in the Registry
    found = {}  # (owner, repo) in lower case -> {"owner", "repo", "sources": {id: url}, "description"}

    def add(url, sid, link, desc=""):
        p = parse_repo(url)
        if not p or p[2]:
            return  # only whole repositories; a server in a subfolder of a monorepo is not added yet
        k = (p[0].lower(), p[1].lower())
        if k in have_repo:
            return
        f = found.setdefault(k, {"owner": p[0], "repo": p[1], "sources": {}, "description": ""})
        f["sources"].setdefault(sid, link)
        if desc and not f["description"]:
            f["description"] = desc

    mp = os.path.join(src_dir, "mcpso.json")
    if os.path.exists(mp):
        for u, p in sorted((_load(mp, {}).get("pages") or {}).items()):
            if p.get("repo"):
                add(p["repo"], "mcp.so", u)
    lp = os.path.join(src_dir, "lists.json")
    lists = _load(lp, {}).get("lists") or {}
    for lid in LISTS:
        for url, desc in lists.get(lid) or []:
            add(url, lid, LISTS[lid][1], desc)
    for url, d in lists.get("docker-mcp-registry") or []:
        add(url, "docker-mcp-registry", DOCKER[1] + d)
    out = []
    for k in sorted(found):
        f = found[k]
        out.append(
            {
                "server": {
                    "name": PREFIX + "/".join(k),
                    "title": f"{f['owner']}/{f['repo']}",
                    "description": f["description"],
                    "repository": {"url": f"https://github.com/{f['owner']}/{f['repo']}", "source": "github"},
                },
                "_meta": {LISTING: {"sources": [{"id": sid, "url": url} for sid, url in sorted(f["sources"].items())]}},
            }
        )
    return out


def sync_times(src_dir):
    """{source id: last time its list was read in full}."""
    out = {}
    lp, mp = os.path.join(src_dir, "lists.json"), os.path.join(src_dir, "mcpso.json")
    out.update(_load(lp, {}).get("synced_at") or {})
    if _load(mp, {}).get("synced_at"):
        out["mcp.so"] = _load(mp, {})["synced_at"]  # only when every page has been read
    return out


def merge(reg_path, src_dir, previous=None, expect=None):
    """Add the servers found only in other directories to REGISTRY.json (merging twice gives the same file).
    previous: the last merged Registry file (a fresh Registry download has no directory servers of its own).
    When the directory lists are missing (a lost cache), or would give less than half the servers found before,
    the servers found before are kept as they are. expect: the live site's mcp/directories.json (see published);
    ending with less than half of it stops the run before anything is published, so a lost cache never removes pages."""
    cur = _load(reg_path, [])
    reg = [e for e in cur if not listing(e)]
    prev = [e for e in cur if listing(e)]
    if not prev and previous:
        prev = [e for e in _load(previous, []) if listing(e)]
    have = any(os.path.exists(os.path.join(src_dir, f)) for f in ("lists.json", "mcpso.json"))
    ext = external_entries(reg, src_dir) if have else []
    if prev and len(ext) < len(prev) / 2:
        print(
            f"directory lists {'give ' + str(len(ext)) if have else 'are missing'}; keeping the {len(prev)} servers already found",
            flush=True,
        )
        in_reg = {_norm((e["server"].get("repository") or {}).get("url")) for e in reg}
        ext = [e for e in prev if _norm(e["server"]["repository"]["url"]) not in in_reg]  # now in the Registry: drop
    by = {}
    for e in ext:
        for s in listing(e)["sources"]:
            by[s["id"]] = by.get(s["id"], 0) + 1
    want = published(expect) or 0
    if want >= 100 and len(ext) < want / 2:
        raise SystemExit(
            f"only {len(ext)} servers from other directories, {want} last time: stopping before anything is published"
        )
    SC._save(reg + ext, reg_path)
    print(
        f"Registry entries: {len(reg)}; added from other directories: {len(ext)} {json.dumps(by, sort_keys=True)}",
        flush=True,
    )
    return len(ext)


def site_pages(site):
    """How many directory servers have a page in a built site (mcp/api/github.com/<owner>/<repo>.json)."""
    root = os.path.join(site, "mcp", "api", PREFIX.rstrip("/"))
    return sum(len([f for f in fs if f.endswith(".json")]) for _, _, fs in os.walk(root)) if os.path.isdir(root) else 0


LIVE = "https://synthfide.com/mcp/directories.json"  # written into every built site by stamp()


def published(src):
    """How many directory server pages are published: from mcp/directories.json of the live site (a URL) or a file.
    0 when nothing was published yet (404 or no file); None when it cannot be read now."""
    if not src:
        return 0
    if not src.startswith(("https://", "http://")):
        return (_load(src, {}) or {}).get("count", 0)
    try:
        with urllib.request.urlopen(
            urllib.request.Request(src, headers={"User-Agent": "synthfide-mcp-score"}), timeout=30
        ) as r:
            n = json.load(r).get("count")
        return n if type(n) is int and n >= 0 else None  # a page without a valid count is not a count of 0
    except urllib.error.HTTPError as e:
        return 0 if e.code == 404 else None
    except (OSError, ValueError, AttributeError):
        return None


def check_pages(site, expect, strict=False):
    """Stop before publishing when SITE has less than half the directory pages that are published now (at least 100
    then). expect is the live site's mcp/directories.json, so only a build that really went live moves the baseline.
    When the live count cannot be read, the build goes on (strict=False) and the deploy, which runs strict, stops."""
    n, want = site_pages(site), published(expect)
    if want is None and strict:
        raise SystemExit(f"cannot read {expect}: not publishing a site whose page count cannot be checked")
    if want is None:
        print(f"directory server pages: {n} (published count not readable now)")
        return n
    if want >= 100 and n < want / 2:
        raise SystemExit(
            f"the site has {n} pages of directory servers, {want} published now: stopping before anything is published"
        )
    print(f"directory server pages: {n} (published now: {want})")
    return n


def stamp(site):
    """mcp/directories.json in the built site: its count of directory server pages. Once live, it is the baseline
    for the next build and deploy."""
    n = site_pages(site)
    os.makedirs(os.path.join(site, "mcp"), exist_ok=True)
    SC._save({"count": n}, os.path.join(site, "mcp", "directories.json"))
    print("directory server pages in this build:", n)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "fetch":
        d = sys.argv[2]
        os.makedirs(d, exist_ok=True)
        budget = float(sys.argv[sys.argv.index("--budget-minutes") + 1]) if "--budget-minutes" in sys.argv else 60
        fetch_lists(os.path.join(d, "lists.json"))
        reserved = os.environ.get("DIRECTORY_DAY")
        if reserved and reserved != time.strftime("%Y-%m-%d", time.gmtime()):
            sys.exit("directory slot expired")
        fetch_mcpso(os.path.join(d, "mcpso.json"), budget_s=min(60, budget) * 60)
    elif cmd == "lists":  # the open lists only (a dry run never reads mcp.so)
        os.makedirs(sys.argv[2], exist_ok=True)
        fetch_lists(os.path.join(sys.argv[2], "lists.json"))
    elif cmd == "merge":
        a = sys.argv
        merge(
            a[2],
            a[3],
            a[a.index("--previous") + 1] if "--previous" in a else None,
            a[a.index("--expect") + 1] if "--expect" in a else None,
        )
    elif cmd == "check-pages":
        check_pages(sys.argv[2], sys.argv[3], "--strict" in sys.argv)
    elif cmd == "stamp":
        stamp(sys.argv[2])
