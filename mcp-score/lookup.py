"""Small static lookup files so an agent can find any Registry server from what it already has.

    python lookup.py <registry.json> <site dir> [signals.json]

Writes, next to the score data built by build.py:
  mcp/api/find/<xxx>.json   key -> Registry names; the shard of a name key also holds that server's basic facts.
                           Keys: the Registry name, npm / PyPI / OCI package, GitHub repository, remote URL and host.
  mcp/api/words/<xxx>.json  word -> best-matching servers, for searches across names, titles and descriptions.
<xxx> is the shard of the key (FNV-1a, 1024 shards), so one lookup reads one small file.
Every server in the Registry is included, scored or not; a server without a score yet is marked as such.

把智能体手里已有的东西（包名、仓库地址、远程地址、名称、关键词）对应到 Registry 名称的静态分片文件。
未评分的服务器也收录，并标明“尚未评分”。规范化规则与 mcp-server/src/lookup.ts 相同，由 tests/lookup_vectors.json 双方共同测试。
"""

import json
import os
import re
import sys

SHARDS = 1024
WS = " \t\r\n"  # the only characters trimmed from identifiers, here and in lookup.ts (str.strip() and String.trim() differ)
MAX_POSTINGS = 300  # per word: enough for any real query; common words are cut to the best-ranked servers
MAX_NAMES = 20  # per key: a shared host (one hosting service, thousands of servers) lists its best 20 and the total;
#               name keys are never cut, so an exact name is always found even among many case-only twins
STOP = {
    "mcp",
    "server",
    "servers",
    "the",
    "and",
    "for",
    "with",
    "to",
    "of",
    "a",
    "an",
    "your",
    "via",
    "model",
    "context",
    "protocol",
    "in",
    "on",
    "by",
    "from",
    "using",
    "use",
    "is",
    "it",
    "that",
    "this",
    "or",
    "as",
    "at",
    "be",
    "you",
}
TLDS_TWO = {"io.github", "io.gitlab"}  # namespaces whose third part is the publisher


def shard(key):
    """FNV-1a 32-bit over the UTF-8 bytes, low 10 bits as three hex digits. Same as shard() in lookup.ts."""
    h = 0x811C9DC5
    for b in key.encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return format(h & (SHARDS - 1), "03x")


def norm(kind, raw):
    """Canonical lookup key for one kind of identifier, or None. Same rules as norm() in lookup.ts."""
    s = (raw or "").strip(WS)
    if not s:
        return None
    if kind == "name":
        return "name:" + s.lower()
    if kind == "npm":
        s = s.lower()
        if "@npm:" in s:
            return None
        # [ \t\r\n], not \s: the two languages disagree on what \s matches (JavaScript includes U+FEFF)
        m = re.match(
            r"^(@[^/@ \t\r\n]+/[^@ \t\r\n]+|[^@ \t\r\n/][^@ \t\r\n]*)(@.*)?\Z", s, re.S
        )  # drop a version or tag
        if m and (
            (not m.group(1).startswith("@") and NPM_ARCHIVE.search(m.group(1))) or NPM_ARCHIVE.search(m.group(2) or "")
        ):
            return None
        if (
            not m or not NPM_NAME.match(m.group(1)) or not NPM_VERSION.match(m.group(2) or "")
        ):  # fetch@https://... installs from that URL
            return None
        return "npm:" + m.group(1)  # a URL, path or git spec is not a registry package
    if kind == "pypi":
        name = re.split(r"[=<>!~\[ ;@]", s, maxsplit=1)[0]
        rest = s[len(name) :]
        if (
            not PYPI_NAME.match(name) or "@" in rest or "://" in rest
        ):  # name @ URL installs from that URL, not from PyPI
            return None
        return "pypi:" + re.sub(r"[-_.]+", "-", name).lower()
    if kind == "oci":
        s = s.lower().split("@", 1)[0]
        last = s.rsplit("/", 1)
        if ":" in last[-1]:
            s = s[: len(s) - len(last[-1])] + last[-1].split(":", 1)[0]
        for p in ("docker.io/library/", "docker.io/", "index.docker.io/library/", "index.docker.io/"):
            if s.startswith(p):
                rest = s[len(p) :]
                first = rest.split("/", 1)[0]
                if not (
                    "/" in rest and ("." in first or ":" in first or first == "localhost")
                ):  # docker.io/ghcr.io/x is on Docker Hub, not ghcr.io
                    s = rest
                break
        return "oci:" + s if OCI_NAME.match(s) else None
    if kind == "gh":
        low = s.lower()
        m = re.match(r"^(?:ssh://)?git@github\.com[:/]([a-z0-9][a-z0-9-]*)/([a-z0-9._-]+?)(?:\.git)?/?\Z", low, re.S)
        if not m:
            u = split_url(s)
            if u and u[1] in ("github.com", "www.github.com") and not u[2]:  # github.com:8443 is not GitHub
                m = re.match(r"^/([a-z0-9][a-z0-9-]*)/([a-z0-9._-]+?)(?:\.git)?(?:/.*)?\Z", u[3].lower(), re.S)
            elif not u or "://" not in s:
                m = re.match(r"^([a-z0-9][a-z0-9-]*)/([a-z0-9._-]+)\Z", low)
        return f"gh:{m.group(1)}/{m.group(2)}" if m else None
    if kind in ("url", "host"):
        u = split_url(s)
        if not u:
            return None
        scheme, host, port, path = u
        if kind == "host":
            return "host:" + (host[4:] if host.startswith("www.") else host)
        default = "443" if scheme == "https" else "80"
        return f"url:{'' if scheme == 'https' else scheme + '://'}{host}{':' + port if port and port != default else ''}{path.rstrip('/')}"
    raise ValueError(kind)


NPM_NAME = re.compile(
    r"^(?:@[a-z0-9._~!'()*-]+/[a-z0-9_~-]|[a-z0-9~])[a-z0-9._~-]*\Z"
)  # npm's own rules for a package name
NPM_ARCHIVE = re.compile(r"\.(?:tgz|tar\.gz|tar)\Z")
NPM_VERSION = re.compile(r"^(?:@[a-z0-9._^~<>=*+-]*)?\Z")  # a version, range or tag; not a URL, path or git spec
PYPI_NAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?\Z")  # PEP 508 project name
OCI_NAME = re.compile(
    r"^[a-z0-9][a-z0-9._-]*(?::[0-9]+)?(?:/[a-z0-9][a-z0-9._-]*)*\Z"
)  # registry host[:port] and path, after tag and digest are removed
URL_RE = re.compile(
    r"^(?:([a-z][a-z0-9+.-]*)://)?(?:[^@/?#\s]*@)?([a-z0-9.-]+)(?::([0-9]{1,5}))?(/[^?#\s]*)?(?:[?#]\S*)?$", re.I
)
PATH_OK = re.compile(r"^[A-Za-z0-9\-._~/%!$&'()*+,;=:@]*$")
DOT_SEG = re.compile(
    r"/(?:\.|%2e){1,2}(?:/|$)", re.I
)  # /./ and /../ change which path a URL means: such URLs are not read


def split_url(s):
    """(scheme, host, port, path) for an ASCII http(s) URL, with or without the scheme; None for anything else.
    Written without a URL library so that lookup.ts gives exactly the same answer."""
    s = (s or "").strip(WS)
    if (
        not all(" " <= c <= "~" for c in s) or "\\" in s
    ):  # printable ASCII only: the languages agree on every regex class there  # a backslash is a path separator to browsers: http://evil.test\\@github.com is evil.test
        return None
    m = URL_RE.match(s)
    if not m:
        return None
    scheme = (m.group(1) or "https").lower()
    host, port, path = m.group(2).lower(), m.group(3) or "", m.group(4) or ""
    if (
        scheme not in ("http", "https")
        or "." not in host
        or host.startswith(".")
        or host.endswith(".")
        or ".." in host
        or not PATH_OK.match(path)
        or DOT_SEG.search(path)
    ):
        return None
    return scheme, host, port, path


def words(text):
    """Lower-case words of two or more letters or digits, without common filler words."""
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 1 and w not in STOP]


def publisher(name):
    """The publisher part of a Registry namespace: io.github.github/x -> github, com.notion/mcp -> notion."""
    if name.lower().startswith("github.com/"):  # a server from another directory: github.com/<owner>/<repo>
        return name.split("/")[1].lower()
    ns = name.split("/", 1)[0].lower().split(".")
    if ".".join(ns[:2]) in TLDS_TWO and len(ns) > 2:
        return ns[2]
    return ns[1] if len(ns) > 1 else ns[0]


def keys_of(server):
    """Every lookup key for one Registry server.json."""
    out = [norm("name", server["name"])]
    for p in server.get("packages") or []:
        t = (p.get("registryType") or "").lower()
        kind = {"npm": "npm", "pypi": "pypi", "oci": "oci"}.get(t)
        if kind:
            out.append(norm(kind, p.get("identifier")))
    repo = (server.get("repository") or {}).get("url")
    if repo:
        out.append(norm("gh", repo))
    for r in server.get("remotes") or []:
        out += [norm("url", r.get("url")), norm("host", r.get("url"))]
    return [k for k in dict.fromkeys(out) if k]


def facts(e, scored, stars):
    """[title, score or null, scored?, kind, registry status, stars or null, description (first 160 characters)]."""
    s = e["server"]
    meta = (e.get("_meta") or {}).get("io.modelcontextprotocol.registry/official") or {}
    kind = "remote" if s.get("remotes") and not s.get("packages") else "package" if s.get("packages") else "unknown"
    n = s["name"]
    desc = re.sub(r"\s+", " ", s.get("description") or "").strip()
    return [s.get("title") or "", scored.get(n), n in scored, kind, meta.get("status") or "", stars.get(n), desc[:160]]


def word_postings(e):
    """word -> weight for one server: the publisher 4, the name 3, the title 2, the description 1."""
    s = e["server"]
    n = s["name"]
    w = {}
    for t in words(s.get("description")):
        w[t] = max(w.get(t, 0), 1)
    for t in words(s.get("title")):
        w[t] = max(w.get(t, 0), 2)
    ns, _, rest = n.lower().partition("/")
    for t in words(rest) + ([] if ns == "github.com" else words(" ".join(ns.split(".")[1:]))):
        w[t] = max(w.get(t, 0), 3)
    for t in words(publisher(n)):  # "acme-labs" counts for "acme" and "labs"
        w[t] = 4
    return w


def build(reg, scored, stars=None):
    """Returns ({shard: {"k": {key: [names..., total if cut]}, "s": {name: facts}}}, {shard: {word: [[name, weight, score], ...]}})."""
    stars = stars or {}
    by_name = {e["server"]["name"]: e for e in reg}
    find, post = {}, {}
    for n, e in by_name.items():
        for k in keys_of(e["server"]):
            find.setdefault(k, []).append(n)
        for t, wt in word_postings(e).items():
            post.setdefault(t, []).append((wt, n))
    fshards = {}
    for k, names in find.items():
        sh = fshards.setdefault(shard(k), {"k": {}, "s": {}})
        names = sorted(set(names), key=lambda x: (-(stars.get(x) or 0), x))
        sh["k"][k] = names if len(names) <= MAX_NAMES or k.startswith("name:") else names[:MAX_NAMES] + [len(names)]
    for n, e in by_name.items():  # a server's facts sit once, in the shard of its name key
        fshards[shard(norm("name", n))]["s"][n] = facts(e, scored, stars)
    wshards = {}
    for t, lst in post.items():
        # best first: weight, then repository stars, then scored servers, then name; so a cut list keeps the best
        lst.sort(key=lambda p: (-p[0], -(stars.get(p[1]) or 0), p[1] not in scored or scored[p[1]] is None, p[1]))
        # the title travels with each hit, so a search needs no further request per result
        wshards.setdefault(shard("w:" + t), {})[t] = [
            [n, wt, scored.get(n), by_name[n]["server"].get("title") or ""] for wt, n in lst[:MAX_POSTINGS]
        ]
    return fshards, wshards


def write_all(out, fshards, wshards):
    for sub, shards in (("find", fshards), ("words", wshards)):
        d = os.path.join(out, sub)
        os.makedirs(d, exist_ok=True)
        for i in range(SHARDS):  # every shard exists, so a missing file always means a problem, never "no match"
            sh = format(i, "03x")
            with open(os.path.join(d, sh + ".json"), "w", encoding="utf-8") as f:
                json.dump(
                    shards.get(sh, {"k": {}, "s": {}} if sub == "find" else {}),
                    f,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )


def main(reg_path, idx_path, out, sig_path=None):
    reg = json.load(open(reg_path, encoding="utf-8"))
    idx = json.load(open(idx_path, encoding="utf-8"))
    fields = idx["fields"]
    scored = {row[fields.index("name")]: row[fields.index("score")] for row in idx["servers"]}
    stars = {}
    if sig_path and os.path.exists(sig_path):
        for n, g in json.load(open(sig_path, encoding="utf-8")).items():
            v = (
                (g.get("github") or {}).get("stars")
                if isinstance(g, dict) and isinstance(g.get("github"), dict)
                else None
            )
            if isinstance(v, int):
                stars[n] = v
    fshards, wshards = build(reg, scored, stars)
    write_all(out, fshards, wshards)
    print(
        f"lookup: {len(reg)} servers, {sum(len(s['k']) for s in fshards.values())} keys, "
        f"{sum(len(s) for s in wshards.values())} words"
    )


if __name__ == "__main__":
    a = sys.argv
    main(a[1], a[2], a[3], a[4] if len(a) > 4 else None)
