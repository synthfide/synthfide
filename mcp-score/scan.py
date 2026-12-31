"""Collect public, verifiable signals for MCP servers in the official MCP Registry.

Stdlib only. Usage:
  python scan.py registry  OUT/registry.json
  python scan.py signals   OUT/registry.json OUT/signals.json [--names FILE] [--github-api] [--refresh]

Every network check records a value, None (checked, not found) or "unknown"
(timeout, rate limit, host not reachable). Unknown is never treated as a failure.
"""

import json, os, re, sys, time, threading, urllib.request, urllib.parse, urllib.error
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import score as S

UA = {"User-Agent": "synthfide-mcp-score/1 (+https://synthfide.com/mcp/)"}
REGISTRY = "https://registry.modelcontextprotocol.io/v0/servers"
UNKNOWN = "unknown"
_cache, _lock = {}, threading.Lock()
# Repository metadata (archived, last push, releases, fork, stable ids). It comes from one GraphQL query
# per 100 repositories for every server alike, so no server's evidence depends on a budget or on claiming.
META = (
    "archived",
    "pushed_at",
    "stars",
    "releases",
    "fork",
    "repo_id",
    "owner_id",
    "full_name",
    "head_oid",
    "default_branch",
)
# Servers named on our own pages and prompts: scanned first when they are new.
FIRST = {"io.github.github/github-mcp-server", "io.github.synthfide/synthfide-mcp"}
GQL_BATCH = 50  # one rate-limit point per request; 100 per request timed out on GitHub's side about one time in four


def _gql_query(repos):
    parts = []
    for i, (o, r) in enumerate(repos):
        parts.append(
            f"r{i}: repository(owner: {json.dumps(o)}, name: {json.dumps(r)}) {{ databaseId nameWithOwner isArchived "
            f"isFork pushedAt stargazerCount releases(first: 1) {{ totalCount }} defaultBranchRef {{ name target {{ oid }} }} owner {{ __typename "
            f"... on User {{ databaseId }} ... on Organization {{ databaseId }} }} }}"
        )
    return "query { rateLimit { cost remaining } " + " ".join(parts) + " }"


def github_meta(signals, token=None, post=None, limit_s=1800, workers=4, fresh_h=0, recheck=(), refreshed=None):
    """Fill META in batches. Servers in recheck bypass the age filter in the same request budget.
    A repository GitHub reports as missing gets archived/pushed_at None and repo_missing; a request that
    fails leaves the fields as they are (unknown, or last run's values). A failed batch is retried once as
    two halves. Stops after limit_s seconds or when the hourly allowance runs low. Returns the number filled
    and adds their (owner, repo) keys to refreshed when supplied."""
    token = token or os.environ.get("GITHUB_TOKEN")
    if not token and post is None:
        return 0
    post = post or (lambda q: get_json_post("https://api.github.com/graphql", {"query": q}, token))
    want, forced = {}, set()
    for name, sig in signals.items():
        g = sig.get("github")
        if g:
            key = (g["owner"].lower(), g["repo"].lower())
            want.setdefault(key, []).append(g)
            if name in recheck:
                forced.add(key)
    # repositories never filled come first, then the longest ago, so runs that stop at the limit still cover everyone in turn
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if fresh_h:  # skip repositories already read in the last fresh_h hours (a second run on the same day)
        since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - fresh_h * 3600))
        want = {k: v for k, v in want.items() if k in forced or min(g.get("meta_at") or "" for g in v) < since}
    keys = sorted(want, key=lambda k: (min(g.get("meta_at") or "" for g in want[k]), k))
    todo = [(keys[b : b + GQL_BATCH], True) for b in range(0, len(keys), GQL_BATCH)]
    start, stats = time.time(), {"filled": 0, "requests": 0, "failed": 0, "low": False, "streak": 0, "why": ""}

    def one(batch):
        res = post(_gql_query(batch))
        if not isinstance(res, dict) or not isinstance(res.get("data"), dict):
            errs = res.get("errors") if isinstance(res, dict) else None
            why = str((errs or [{}])[0].get("message") or (errs or [{}])[0].get("type") or "no answer")[:160]
            limited = isinstance(res, dict) and (
                res.get("status") in (403, 429)
                or "rate limit" in why.lower()
                or any(e.get("type") == "RATE_LIMITED" for e in errs or [])
            )
            return None, why, limited
        data = res["data"]
        missing = {e.get("path", [None])[0] for e in res.get("errors") or [] if e.get("type") == "NOT_FOUND"}
        filled = []
        for i, k in enumerate(batch):
            j = data.get(f"r{i}")
            if isinstance(j, dict):
                v = {
                    "archived": bool(j.get("isArchived")),
                    "pushed_at": j.get("pushedAt"),
                    "stars": j.get("stargazerCount"),
                    "releases": (j.get("releases") or {}).get("totalCount"),
                    "fork": bool(j.get("isFork")),
                    "repo_id": j.get("databaseId"),
                    "owner_id": (j.get("owner") or {}).get("databaseId"),
                    "full_name": j.get("nameWithOwner"),
                    "repo_missing": False,
                    "meta_at": now,
                    "head_oid": ((j.get("defaultBranchRef") or {}).get("target") or {}).get("oid") or "",
                    "default_branch": (j.get("defaultBranchRef") or {}).get("name") or None,
                }
            elif f"r{i}" in missing:
                v = {"archived": None, "pushed_at": None, "repo_missing": True, "meta_at": now}
            else:
                continue
            for g in want[k]:
                g.update(v)
            filled.append(k)
        rl = data.get("rateLimit") or {}
        return filled, isinstance(rl.get("remaining"), int) and rl["remaining"] < 20, False

    from concurrent.futures import FIRST_COMPLETED, wait

    with ThreadPoolExecutor(workers) as ex:
        running = {}
        while todo or running:
            while todo and len(running) < workers and not stats["low"] and time.time() - start < limit_s:
                batch, split = todo.pop(0)
                running[ex.submit(one, batch)] = (batch, split)
            if not running:
                break
            fin, _ = wait(running, return_when=FIRST_COMPLETED)
            for f in fin:
                batch, split = running.pop(f)
                stats["requests"] += 1
                r = f.result()
                if r[0] is None:
                    stats["failed"] += 1
                    stats["streak"] += 1
                    stats["why"] = stats["why"] or r[1]
                    # out of allowance, or failing every time: stop and leave the rest for the next run
                    stats["low"] = stats["low"] or r[2] or stats["streak"] >= 8
                    if (
                        split and len(batch) > 1 and not stats["low"]
                    ):  # a large batch can time out on GitHub's side; try it as two halves
                        h = len(batch) // 2
                        todo[:0] = [(batch[:h], False), (batch[h:], False)]
                    continue
                stats["filled"] += len(r[0])
                if refreshed is not None:
                    refreshed.update(r[0])
                stats["streak"] = 0
                stats["low"] = stats["low"] or r[1]  # leave the rest for the next run rather than hit the hourly limit
    print(
        f"repository metadata: {stats['requests']} requests, {stats['failed']} failed, {len(todo)} batches left, "
        f"{time.time() - start:.0f} s" + (f"; first failure: {stats['why']}" if stats["why"] else ""),
        flush=True,
    )
    return stats["filled"]


def get_json_post(url, payload, token):
    st, body = http(
        url,
        method="POST",
        data=json.dumps(payload).encode(),
        limit=20_000_000,
        retries=1,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    try:
        res = json.loads(body) if body else None
    except Exception:
        res = None
    if st == 200:
        return res if isinstance(res, dict) else UNKNOWN
    return {
        "status": st,
        "errors": (res or {}).get("errors") or [{"message": (res or {}).get("message") or f"HTTP {st}"}],
    }


# Hosts we query as APIs. Any other host comes from Registry data and is treated as untrusted input.
TRUSTED_HOSTS = {
    "registry.modelcontextprotocol.io",
    "raw.githubusercontent.com",
    "api.github.com",
    "github.com",
    "registry.npmjs.org",
    "pypi.org",
    "ghcr.io",
}


def _global_ip(addr):
    import ipaddress

    ip = ipaddress.ip_address(addr.split("%")[0])
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def public_host(host):
    """True if every address the host resolves to is a public unicast address (no loopback, private,
    link-local, cloud metadata, reserved or IPv4-mapped private ranges)."""
    import socket

    if not host:
        return False
    try:
        return _global_ip(host)
    except ValueError:
        pass
    if os.environ.get("SYNTHFIDE_PROXY_RESOLVES") == "1":  # sandbox where an egress proxy resolves names
        return not host.endswith((".local", ".internal", ".localhost")) and host != "localhost"
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except Exception:
        return None  # could not resolve: unknown, not refused
    return bool(infos) and all(_global_ip(i[4][0]) for i in infos)


import http.client, socket as _socket, ssl as _ssl


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Resolve once, refuse non-public addresses, and connect to exactly the address that was checked
    (closes the DNS-rebinding gap between validation and connection). TLS still verifies the host name."""

    def connect(self):
        if self._tunnel_host or os.environ.get("SYNTHFIDE_PROXY_RESOLVES") == "1":
            return super().connect()
        infos = _socket.getaddrinfo(self.host, self.port or 443, proto=_socket.IPPROTO_TCP)
        good = [i for i in infos if _global_ip(i[4][0])]
        if not infos or len(good) != len(infos):
            raise OSError(f"refused non-public address for {self.host}")
        fam, _, _, _, addr = good[0]
        sock = _socket.socket(fam, _socket.SOCK_STREAM)
        sock.settimeout(self.timeout if isinstance(self.timeout, (int, float)) else 25)
        sock.connect(addr)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_PinnedHTTPSConnection, req, context=_ssl.create_default_context())


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlparse(newurl)
        if u.scheme != "https" or (u.hostname not in TRUSTED_HOSTS and not public_host(u.hostname)):
            raise urllib.error.HTTPError(newurl, 403, "redirect target refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and u.hostname not in TRUSTED_HOSTS:
            new.headers.pop("Authorization", None)
            new.unredirected_hdrs.pop("Authorization", None)
        return new


_opener = urllib.request.build_opener(_SafeRedirect, _PinnedHTTPSHandler)


def http(url, method="GET", headers=None, limit=400_000, retries=2, data=None, timeout=None, raw=False):
    """Return (status, body). status 0 = unknown (network problem), 404 = not found (404 or 410), 403 = refused.
    With raw=True a host that answered keeps the last status it sent (599 when the answer was cut off) instead
    of 0, so 0 means only that no answer came at all."""
    key = (method, url, limit, raw, tuple(sorted((headers or {}).items())))  # everything that shapes the response
    with _lock:
        if data is None and key in _cache:
            return _cache[key]
    u = urllib.parse.urlparse(url)
    if u.scheme != "https":
        return (403, b"")
    if u.hostname not in TRUSTED_HOSTS:
        ok = public_host(u.hostname)
        if ok is None:
            return (0, b"")
        if not ok:
            return (403, b"")
    h = dict(UA, **(headers or {}))
    res, answered = (0, b""), None  # answered: the last HTTP status the host sent, even if nothing usable followed
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, method=method, headers=h, data=data)
            with _opener.open(req, timeout=timeout or (30 if data else 25)) as r:
                answered = 599  # headers arrived; if the body does not, the answer was cut off
                body = r.read(limit) if method != "HEAD" else b""
                cl = (getattr(r, "headers", None) or {}).get("Content-Length") or ""
                if method != "HEAD" and cl.strip().isdigit() and len(body) < min(int(cl), limit):
                    raise IOError(
                        "answer shorter than its Content-Length"
                    )  # a short read without an error is still cut off
                res = (r.status, body)
            break
        except urllib.error.HTTPError as e:
            answered = e.code
            if e.code in (404, 410):  # 451 (blocked for legal reasons) is not evidence that nothing is there
                res = (404, b"")
                break
            if e.code in (403, 429, 500, 502, 503, 504) and i < retries:
                time.sleep(2 + 3 * i)
                continue
            break
        except Exception:
            if i < retries:
                time.sleep(1 + i)
    if raw and res[0] == 0 and answered:
        res = (answered, b"")  # the host did answer: 0 stays for no answer at all
    if data is None:
        with _lock:
            _cache[key] = res
    return res


def get_json(url, headers=None, limit=8_000_000):
    st, body = http(url, headers=headers, limit=limit)
    if st == 200:
        try:
            return json.loads(body)
        except Exception:
            return UNKNOWN
    return None if st == 404 else UNKNOWN


# ---------------------------------------------------------------- registry
def fetch_registry(out):
    servers, cursor = [], None
    while True:
        q = {"limit": "100", "version": "latest"}
        if cursor:
            q["cursor"] = cursor
        d = get_json(REGISTRY + "?" + urllib.parse.urlencode(q))
        if d in (None, UNKNOWN):
            raise SystemExit("registry fetch failed")
        servers += d["servers"]
        cursor = d.get("metadata", {}).get("nextCursor")
        if not cursor or not d["servers"]:
            break
    json.dump(servers, open(out, "w"))
    print("registry entries:", len(servers))


# ---------------------------------------------------------------- github
GH = re.compile(r"https?://(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+)", re.I)


def parse_github(url):
    m = GH.match(url or "")
    if not m:
        return None
    return m.group(1), re.sub(r"\.git$", "", m.group(2))


def raw(owner, repo, path):
    return f"https://raw.githubusercontent.com/{owner}/{repo}/HEAD/{urllib.parse.quote(path)}"


_trees, _tree_locks = {}, {}


def repo_tree(owner, repo):
    """(commit, set of file paths) of the default branch from one shallow, blob-less clone; None when
    the repository cannot be read anonymously (missing or private); UNKNOWN on network trouble.
    One request replaces dozens of per-file probes. Cached per repository for the run."""
    import subprocess
    import tempfile

    key = (owner.lower(), repo.lower())
    with _lock:
        lk = _tree_locks.setdefault(key, threading.Lock())
    with lk:
        if key in _trees:
            return _trees[key]
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="true")
        res = UNKNOWN
        with tempfile.TemporaryDirectory() as d:
            try:
                p = subprocess.run(
                    [
                        "git",
                        "clone",
                        "-q",
                        "--depth",
                        "1",
                        "--filter=blob:none",
                        "--no-checkout",
                        f"https://github.com/{owner}/{repo}.git",
                        d,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120,
                    env=env,
                )
                if p.returncode == 0:
                    t = subprocess.run(
                        ["git", "-C", d, "ls-tree", "-r", "--name-only", "HEAD"],
                        capture_output=True,
                        text=True,
                        timeout=60,
                    )
                    h = subprocess.run(
                        ["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20
                    )
                    if t.returncode == 0:
                        res = (h.stdout.strip(), set(t.stdout.splitlines()))
                    elif "does not have any commits" in (t.stderr + h.stderr) or "unknown revision" in t.stderr:
                        res = ("", set())  # empty repository
                else:
                    err = p.stderr.lower()
                    if (
                        "not found" in err
                        or "could not read username" in err
                        or "authentication" in err
                        or "terminal prompts disabled" in err
                    ):
                        res = None
            except Exception:
                res = UNKNOWN
        _trees[key] = res
        return res


def first_present(owner, repo, paths):
    """First path that exists; None if none exist; UNKNOWN if a check could not complete."""
    tree = repo_tree(owner, repo)
    if isinstance(tree, tuple):
        return next((p for p in dict.fromkeys(paths) if p in tree[1]), None)
    return None if tree is None else UNKNOWN  # missing/private repository: nothing to read


DOC_HINTS = re.compile(
    r"(npx |uvx |pip install|npm install|docker run|\"mcpServers\"|claude mcp add|mcp\.json|"
    r"#+ *install|#+ *usage|#+ *configuration|#+ *setup|#+ *quick ?start|#+ *getting started)",
    re.I,
)


def declares_name(owner, repo, pre, name, readme_text):
    """Where the repository itself declares this exact Registry name: server.json "name",
    package.json "mcpName" (npm ownership proof) or "mcp-name: <name>" in the README (PyPI proof)."""
    unknown = False
    tree = repo_tree(owner, repo)
    for path, key in (
        (pre + "server.json", "name"),
        ("server.json", "name"),
        (pre + "package.json", "mcpName"),
        ("package.json", "mcpName"),
    ):
        if not isinstance(tree, tuple) or path not in tree[1]:
            unknown = unknown or tree == UNKNOWN
            continue
        d = get_json(raw(owner, repo, path), limit=500_000)
        if isinstance(d, dict) and d.get(key) == name:
            return path
        if d == UNKNOWN:
            unknown = True
    if readme_text and re.search(r"mcp-name:\s*" + re.escape(name) + r"(?![\w./-])", readme_text):
        return "README (mcp-name)"
    return UNKNOWN if unknown else None


def github_signals(owner, repo, sub, use_api, name=""):
    sub = (sub or "").strip("/")
    pre = sub + "/" if sub else ""
    tree = repo_tree(owner, repo)
    s = {
        "owner": owner,
        "repo": repo,
        "subfolder": sub or None,
        "public": True if isinstance(tree, tuple) else False if tree is None else UNKNOWN,
    }
    if isinstance(tree, tuple):
        s["commit"] = tree[0]
    names = ("README.md", "readme.md", "Readme.md", "README.rst", "README")
    s["readme"] = first_present(owner, repo, [pre + n for n in names] + (list(names) if sub else []))
    s["readme_has_setup"] = None
    readme_text = ""
    if s["readme"] not in (None, UNKNOWN):
        st, body = http(raw(owner, repo, s["readme"]))
        if st == 200:
            text = readme_text = body.decode("utf-8", "ignore")
            s["readme_bytes"] = len(body)
            s["readme_has_setup"] = bool(DOC_HINTS.search(text)) or text.count("```") >= 2
        else:
            s["readme_has_setup"] = UNKNOWN
    lic = [
        "LICENSE",
        "LICENSE.md",
        "LICENSE.txt",
        "LICENCE",
        "COPYING",
        "license",
        "License",
        "LICENSE-MIT",
        "LICENSE-APACHE",
        "LICENSE.rst",
        "license.md",
        "License.md",
        "LICENCE.md",
        "COPYING.md",
        "UNLICENSE",
    ]
    s["license_file"] = first_present(owner, repo, ([pre + n for n in lic[:3]] if sub else []) + lic)
    sec = [
        "SECURITY.md",
        ".github/SECURITY.md",
        "docs/SECURITY.md",
        "security.md",
        "SECURITY.MD",
        "Security.md",
        ".github/security.md",
    ]
    s["security_file"] = first_present(owner, repo, ([pre + "SECURITY.md"] if sub else []) + sec)
    if s["security_file"] is None:  # organization-wide default policy in <owner>/.github
        org = first_present(owner, ".github", ["SECURITY.md", ".github/SECURITY.md", "docs/SECURITY.md"])
        if org not in (None, UNKNOWN):
            s["security_file"] = f"{owner}/.github/{org}"
        elif org == UNKNOWN:
            s["security_file"] = UNKNOWN
    s["changelog_file"] = first_present(
        owner,
        repo,
        ([pre + "CHANGELOG.md"] if sub else [])
        + [
            "CHANGELOG.md",
            "CHANGELOG",
            "changelog.md",
            "CHANGES.md",
            "CHANGES.rst",
            "HISTORY.md",
            "RELEASES.md",
            "NEWS.md",
            "CHANGELOG.rst",
        ],
    )
    s["declares"] = declares_name(owner, repo, pre, name, readme_text)
    if s["declares"] is None and s["readme_has_setup"] == UNKNOWN:
        s["declares"] = UNKNOWN  # the README could still declare the name: pending until its text is read
    # where a server.json already sits: a ready-made one is then offered as an edit, never as a second new file
    s["server_json"] = (
        [p for p in dict.fromkeys((pre + "server.json", "server.json")) if p in tree[1]]
        if isinstance(tree, tuple)
        else UNKNOWN
    )
    tree = repo_tree(owner, repo)
    has_claim = isinstance(tree, tuple) and ".github/synthfide.json" in tree[1]
    claim = (
        get_json(raw(owner, repo, ".github/synthfide.json"), limit=20_000)
        if has_claim
        else (UNKNOWN if tree == UNKNOWN else None)
    )
    s["claim"] = claim if isinstance(claim, (dict, list)) else (UNKNOWN if claim == UNKNOWN else None)
    for k in META:
        s[k] = UNKNOWN  # filled for every repository alike by github_meta()
    return s


# ---------------------------------------------------------------- packages
def npm_signals(name, version):
    d = get_json("https://registry.npmjs.org/" + urllib.parse.quote(name, safe="@"))
    if d == UNKNOWN:
        return {"exists": UNKNOWN}
    if d is None:
        return {"exists": False}
    vers, times = d.get("versions", {}), d.get("time", {})
    latest = (d.get("dist-tags") or {}).get("latest")
    meta = vers.get(version) or vers.get(latest) or {}
    repo = meta.get("repository") or d.get("repository")
    repo = repo.get("url") if isinstance(repo, dict) else repo
    lic = meta.get("license") or d.get("license")
    lic = lic.get("type") if isinstance(lic, dict) else lic
    return {
        "exists": True,
        "version_found": version in vers,
        "versions": len(vers),
        "license": lic,
        "repository": repo,
        "homepage": meta.get("homepage"),
        "last_release": times.get(latest) or times.get("modified"),
        "install_scripts": npm_install_scripts(vers.get(version)) if version in vers else None,
    }


INSTALL_PHASES = ("preinstall", "install", "postinstall")


def npm_install_scripts(meta):
    """Install-time scripts a version of an npm package declares: {"phases": [...], "marked": bool}. phases are the
    preinstall/install/postinstall scripts it names; marked says the metadata flags an install step without naming it
    (gypfile, hasInstallScript). This is what is declared, not proof that a script runs (npm can be told to skip them)."""
    if not isinstance(meta, dict):
        return None
    scripts = meta.get("scripts") if isinstance(meta.get("scripts"), dict) else {}
    phases = [p for p in INSTALL_PHASES if isinstance(scripts.get(p), str) and scripts[p].strip()]
    return {"phases": phases, "marked": meta.get("gypfile") is True or meta.get("hasInstallScript") is True}


def pypi_signals(name, version):
    d = get_json(f"https://pypi.org/pypi/{urllib.parse.quote(name)}/json")
    if d == UNKNOWN:
        return {"exists": UNKNOWN}
    if d is None:
        return {"exists": False}
    info, rel = d.get("info", {}), d.get("releases", {})
    urls = " ".join(filter(None, [info.get("home_page") or ""] + list((info.get("project_urls") or {}).values())))
    last = None
    for files in rel.values():
        for f in files:
            t = f.get("upload_time_iso_8601")
            if t and (not last or t > last):
                last = t
    lic = info.get("license_expression") or info.get("license")
    if lic and len(lic) > 60:
        lic = "custom"
    if not lic:
        for c in info.get("classifiers") or []:
            if c.startswith("License ::"):
                lic = c.split("::")[-1].strip()
    return {
        "exists": True,
        "version_found": version in rel,
        "versions": len(rel),
        "license": lic,
        "repository": urls,
        "last_release": last,
    }


def ghcr_signals(ident):
    m = re.match(r"ghcr\.io/([^:@]+)(?::([^@]+))?(?:@(sha256:[0-9a-f]{64}))?$", ident)
    if not m:
        return {"exists": UNKNOWN}
    repo, tag = m.group(1).lower(), m.group(3) or m.group(2) or "latest"  # a pinned digest is checked exactly
    tok = get_json(f"https://ghcr.io/token?scope=repository:{repo}:pull")
    if not isinstance(tok, dict) or "token" not in tok:
        return {"exists": UNKNOWN}
    h = {
        "Authorization": "Bearer " + tok["token"],
        "Accept": "application/vnd.oci.image.index.v1+json, "
        "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, "
        "application/vnd.docker.distribution.manifest.v2+json",
    }
    st, _ = http(f"https://ghcr.io/v2/{repo}/manifests/{tag}", method="HEAD", headers=h)
    if st == 0:
        return {"exists": UNKNOWN}
    return {"exists": st == 200, "version_found": st == 200}


def package_signals(pkgs):
    out = []
    for p in pkgs or []:
        t, ident, ver = p.get("registryType"), p.get("identifier"), p.get("version")
        e = {"type": t, "identifier": ident, "version": ver}
        if t == "npm" and ident:
            e.update(npm_signals(ident, ver))
        elif t == "pypi" and ident:
            e.update(pypi_signals(ident, ver))
        elif t == "oci" and ident and ident.startswith("ghcr.io/"):
            e.update(ghcr_signals(ident))
        else:
            e["exists"] = UNKNOWN  # other OCI hosts, MCPB, NuGet, Cargo: not checked in v1
        out.append(e)
    return out


# ---------------------------------------------------------------- hosted services
MCP_WORDS = re.compile(rb"\bmcp\b|model context protocol|mcpServers", re.I)


def security_txt_expires(body):
    """The Expires value of a security.txt (RFC 9116), as an ISO time, or None."""
    m = re.search(r"(?im)^expires:[ \t]*(\S+)", body.decode("utf-8", "ignore"))
    try:
        from datetime import datetime, timezone

        return (
            datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
            .astimezone(timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        )
    except Exception:
        return None


def security_txt_ok(body, now=None):
    """RFC 9116: needs a Contact field and an Expires field that is not in the past."""
    text = body.decode("utf-8", "ignore")
    if not re.search(r"(?im)^contact:[ \t]*\S+", text):
        return False
    m = re.search(r"(?im)^expires:[ \t]*(\S+)", text)
    if not m:
        return False
    try:
        from datetime import datetime, timezone

        exp = datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
        return exp > (now or datetime.now(timezone.utc))
    except Exception:
        return False


def site_signals(s):
    """Hosted servers: does the documentation page mention MCP, is there a valid security.txt (RFC 9116)."""
    out = {"docs_ok": None, "security_txt": None}
    if s.get("websiteUrl") and s["websiteUrl"].rstrip("/") in {
        (r.get("url") or "").rstrip("/") for r in s.get("remotes") or []
    }:
        out["docs_ok"] = False  # the website is the MCP endpoint itself: not a documentation page, and never fetched
    elif s.get("websiteUrl"):
        st, body = http(s["websiteUrl"], limit=600_000)
        out["docs_ok"] = UNKNOWN if st == 0 else (st == 200 and bool(MCP_WORDS.search(body)))
    hosts = {
        urllib.parse.urlparse(u).hostname
        for u in [s.get("websiteUrl")] + [r.get("url") for r in s.get("remotes") or []]
        if u
    }
    unknown = False
    for h in sorted(h for h in hosts if h):
        st, body = http(f"https://{h}/.well-known/security.txt", limit=20_000)
        if st == 200 and security_txt_ok(body):
            out["security_txt"] = f"https://{h}/.well-known/security.txt"
            out["security_txt_expires"] = security_txt_expires(body)  # scoring stops counting it on this date
            break
        if st == 0:
            unknown = True
    if not out["security_txt"] and unknown:
        out["security_txt"] = UNKNOWN
    return out


# ---------------------------------------------------------------- servers from other directories
LISTING = "com.synthfide/listing"  # same key as sources.LISTING
EXT_NEW_PER_DAY = 4000


def _points_back(repo_field, owner, repo):
    """True when a package's own metadata names exactly this GitHub repository: an address whose host is
    github.com itself (git+https, ssh, git@github.com:owner/repo or github:owner/repo), never a page elsewhere
    that merely contains "github.com/owner/repo" in its path."""
    want = (owner.lower(), repo.lower())
    field = str(repo_field or "").strip()
    if any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in field):
        return False  # one address only: browsers drop tabs and line breaks, and read "x/ /../../y" as y
    for t in (field,):
        t = t.strip("<>()\"'")
        if t.startswith("git+"):
            t = t[4:]
        for pre in ("ssh://git@github.com:", "git@github.com:"):  # scp-style addresses
            if t.startswith(pre):
                t = "https://github.com/" + t[len(pre) :]
        if t.startswith("github:"):
            t = "https://github.com/" + t[len("github:") :]
        if "\\" in t or "%5c" in t.lower():
            continue  # browsers read a backslash as "/", so ..\..\ climbs out of the repository too
        try:
            u = urllib.parse.urlparse(t)
        except ValueError:
            continue
        if u.scheme not in ("https", "http", "git", "ssh") or (u.hostname or "").lower() not in (
            "github.com",
            "www.github.com",
        ):
            continue
        parts = [x for x in u.path.split("/") if x]
        if any(x in (".", "..") or "%2e" in x.lower() for x in parts):
            continue  # a path that climbs out of the repository names another one
        if len(parts) >= 2 and (parts[0].lower(), re.sub(r"\.git$", "", parts[1]).lower()) == want:
            return True
    return False


def _pyproject_name(text):
    """[project] name of a pyproject.toml, or None."""
    try:
        import tomllib

        name = (tomllib.loads(text).get("project") or {}).get("name")
        return name if isinstance(name, str) else None
    except ImportError:  # Python 3.10
        m = re.search(r"(?ms)^\[project\]\s*$(.*?)(?=^\[|\Z)", text)
        n = re.search(r'(?m)^name\s*=\s*["\']([^"\']+)["\']', m.group(1)) if m else None
        return n.group(1) if n else None
    except Exception:
        return None


def detect_packages(owner, repo, npm=None, pypi=None):
    """npm and PyPI packages named in the repository's root package.json and pyproject.toml whose own metadata
    points back to this repository. Each is returned in the same shape as package_signals().
    A check that could not complete (GitHub, npm or PyPI did not answer) is returned with exists UNKNOWN, so the
    score shows it as pending and the next run reads it again: a network problem is never taken as "no package"."""
    npm, pypi = npm or npm_signals, pypi or pypi_signals
    tree = repo_tree(owner, repo)
    if tree == UNKNOWN:
        return [{"type": "repository", "identifier": None, "version": None, "exists": UNKNOWN}]
    if not isinstance(tree, tuple):
        return []
    out = []

    def found(kind, name, sig):
        if sig.get("exists") == UNKNOWN:
            out.append({"type": kind, "identifier": name, "version": None, "exists": UNKNOWN})
        elif sig.get("exists") is True and _points_back(sig.get("repository"), owner, repo):
            out.append(dict({"type": kind, "identifier": name, "version": None}, **sig))

    if "package.json" in tree[1]:
        d = get_json(raw(owner, repo, "package.json"), limit=500_000)
        if d == UNKNOWN:
            out.append({"type": "npm", "identifier": None, "version": None, "exists": UNKNOWN})
        name = d.get("name") if isinstance(d, dict) and not d.get("private") else None
        if isinstance(name, str) and re.fullmatch(r"(@[a-z0-9][\w.-]*/)?[a-z0-9][\w.-]*", name):
            found("npm", name, npm(name, None))
    if "pyproject.toml" in tree[1]:
        st, body = http(raw(owner, repo, "pyproject.toml"), limit=200_000)
        if st == 200:
            name = _pyproject_name(body.decode("utf-8", "ignore"))
            if name and re.fullmatch(r"[A-Za-z0-9._-]+", name):
                found("pypi", name, pypi(name, None))
        elif st != 404:
            out.append({"type": "pypi", "identifier": None, "version": None, "exists": UNKNOWN})
    return out


# ---------------------------------------------------------------- driver
def server_signals(entry, use_api):
    s = entry["server"]
    repo = s.get("repository") or {}
    gh = parse_github(repo.get("url"))
    sig = {"name": s["name"], "packages": package_signals(s.get("packages"))}
    via = None
    if not gh:  # no repository in the Registry entry: use the one the package itself declares
        for p in sig["packages"]:
            for u in re.findall(
                r"https?://(?:www\.)?github\.com/[^\s#?]+", str(p.get("repository") or "").replace("git+", "")
            ):
                gh = parse_github(u)
                if gh:
                    via = p["type"]
                    break
            if gh:
                break
    if gh:
        g = github_signals(gh[0], gh[1], repo.get("subfolder") if not via else None, use_api, s["name"])
        if via:
            g["via"] = via
            if g.get("declares") in (None, UNKNOWN):
                # Only a repository that itself declares this Registry name may stand in for a missing one.
                sig["github_candidate"] = {"owner": gh[0], "repo": gh[1], "via": via, "declares": g.get("declares")}
                g = None
        if g:
            sig["github"] = g
    if sig.get("github") and LISTING in (entry.get("_meta") or {}):
        # listed in another directory, with no server.json: the package counts only when it points back to this repository
        sig["packages"] = detect_packages(sig["github"]["owner"], sig["github"]["repo"])
    if (not s.get("packages") and s.get("remotes")) or (not sig.get("github") and s.get("websiteUrl")):
        sig["site"] = site_signals(s)
    ns = s["name"].split("/")[0]
    if not ns.startswith("io.github.") and "." in ns and LISTING not in (entry.get("_meta") or {}):
        domain = ".".join(reversed(ns.split(".")))
        url = f"https://{domain}/.well-known/synthfide.json"
        doc = get_json(url, limit=20_000)
        site = sig.setdefault("site", {})
        site["claim_domain"], site["claim_url"] = domain, url
        site["claim"] = doc if isinstance(doc, (dict, list)) else (UNKNOWN if doc == UNKNOWN else None)
    sig["checked_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    sig["entry_fp"] = S.entry_fingerprint(entry)
    return sig


def _save(data, path):
    """Write to a temporary file and rename, so a crash never leaves a half-written signals file."""
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, sort_keys=True)  # the same data always gives the same bytes, whatever the scan order
    os.replace(tmp, path)


def _domain_claim(domain):
    """Quick daily probe: one try, 8 s. A slow or failing host counts as unknown (no change assumed)."""
    st, body = http(f"https://{domain}/.well-known/synthfide.json", limit=20_000, retries=0, timeout=8)
    if st == 404:
        return None
    if st != 200:
        return UNKNOWN
    try:
        doc = json.loads(body)
    except Exception:
        return UNKNOWN
    return doc if isinstance(doc, (dict, list)) else UNKNOWN


def _bucket(name, days=7):
    """Stable day-of-week slot for the weekly re-check, so the weekly work is spread evenly."""
    import hashlib

    return int(hashlib.sha256(name.encode()).hexdigest(), 16) % days


@contextmanager
def _phase(label):
    """Elapsed wall time and transmitted HTTP requests, including worker threads."""
    metrics = sys.modules.get("sitecustomize")
    start, before = time.monotonic(), getattr(metrics, "count", None)
    try:
        yield
    finally:
        requests = metrics.count - before if isinstance(before, int) else "unmeasured"
        message = f"Scan / {label} · {time.monotonic() - start:.2f}s · HTTP requests {requests}"
        print(message, flush=True)
        if __name__ == "__main__" and os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
                print(message, file=out)


def changed_servers(old, use_api, workers=96, *, recheck=(), refreshed=None):
    """Servers whose evidence may have changed since their last check, found with cheap requests:
    - the repository's default-branch commit, id, owner or name differs from what the last check saw
      (one GraphQL request per 50 repositories, run before the queue is built);
    - the /.well-known/synthfide.json of a domain namespace answers differently (one request per domain).
    Returns the set of server names to re-check today."""
    changed = set()
    if use_api:
        before = {
            n: {
                k: (s.get("github") or {}).get(k)
                for k in ("repo_id", "owner_id", "full_name", "archived", "repo_missing")
            }
            for n, s in old.items()
            if s.get("github")
        }
        with _phase("initial GitHub metadata"):
            count = github_meta(old, fresh_h=20, recheck=recheck, refreshed=refreshed)
        print("repository metadata:", count, "repositories", flush=True)
        for n, s in old.items():
            g = s.get("github")
            if not g:
                continue
            commit, head = g.get("commit"), g.get("head_oid")
            if head and commit not in (None, UNKNOWN) and head != commit:
                changed.add(n)  # new commit on the default branch (a new claim file arrives this way too)
            b = before.get(n) or {}
            if any(
                b.get(k) not in (None, UNKNOWN) and g.get(k) not in (None, UNKNOWN) and b[k] != g[k]
                for k in ("repo_id", "owner_id", "full_name", "archived")
            ):
                changed.add(n)  # renamed, transferred, re-created or archived
            if g.get("repo_missing") and not b.get("repo_missing"):
                changed.add(n)  # deleted or made private
    doms = {}
    for n, s in old.items():
        d = (s.get("site") or {}).get("claim_domain")
        if d:
            doms.setdefault(d, []).append(n)
    with _phase("domain changes"), ThreadPoolExecutor(workers) as ex:
        for d, doc in zip(doms, ex.map(_domain_claim, doms)):
            if doc == UNKNOWN:
                continue
            for n in doms[d]:
                if (old[n].get("site") or {}).get("claim") != doc:
                    changed.add(n)
    print("changed since last check:", len(changed), "of", len(old), f"({len(doms)} claim domains)", flush=True)
    return changed


def _incomplete(sig):
    """Evidence a check could not finish (GitHub or a website did not answer): read again after 6 hours."""
    g, site = (sig or {}).get("github") or {}, (sig or {}).get("site") or {}
    return (
        g.get("public") == UNKNOWN
        or g.get("claim") == UNKNOWN
        or site.get("docs_ok") == UNKNOWN
        or site.get("security_txt") == UNKNOWN
        or any(p.get("exists") == UNKNOWN for p in (sig or {}).get("packages") or [])
    )


def _claimed(sig):
    docs = [((sig or {}).get("github") or {}).get("claim"), ((sig or {}).get("site") or {}).get("claim")]
    return any(isinstance(d, (dict, list)) for d in docs)


def collect(
    reg_path,
    out,
    names=None,
    use_api=False,
    refresh=False,
    workers=24,
    max_age_days=7,
    budget_min=None,
    claims_path=None,
):
    """Incremental. Scores are recomputed every day from the evidence kept here; evidence is re-read when it may
    have changed. Order: waiting claims, possible fixes on the default branch or a Registry update, new servers,
    then other claims and repository or domain changes due after 20 hours, evidence older than max_age_days, then
    the seventh of servers whose weekly slot is today. Stops after budget_min minutes; the next run continues."""
    reg = json.load(open(reg_path))
    if names:
        reg = [e for e in reg if e["server"]["name"] in names]
    old = json.load(open(out)) if os.path.exists(out) else {}
    live = {e["server"]["name"] for e in json.load(open(reg_path))}
    day0 = time.strftime("%Y-%m-%d", time.gmtime())
    # drop servers no longer listed; a directory server first checked today is kept until tomorrow, so the daily
    # limit on new directory servers still counts it after it leaves its directory
    old = {k: v for k, v in old.items() if k in live or (v.get("first_checked") or "")[:10] == day0}
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - max_age_days * 86400))
    claim_cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 20 * 3600))
    retry_cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 6 * 3600))
    ledger = json.load(open(claims_path)) if claims_path and os.path.exists(claims_path) else {}
    # every claim the ledger still tracks is re-checked daily, also while its file is missing or unreadable
    tracked = {n for n, r in ledger.items() if r.get("active") or r.get("missing")}
    # active claims still waiting for an Early Claim place are re-read in every full run (also a second run on the
    # same day), so a place can only go to claims verified in that run and none waiting is passed over
    pending = {n for n, r in ledger.items() if r.get("active") and not r.get("early_awarded")}
    # A full run can follow the previous one by only a few hours. Include fresh
    # heads for file fixes in the usual batch, without re-reading unchanged trees.
    recheck = set()
    if use_api and not names:
        for e in reg:
            n = e["server"]["name"]
            g = (old.get(n) or {}).get("github") or {}
            if (g.get("meta_at") or "") < claim_cutoff or g.get("commit") in (None, UNKNOWN):
                continue
            status = S.evaluate(e, old[n])["status"]
            if any(status[k] == "miss" for k in ("security", "license", "versions", "docs", "setup", "ownership")):
                recheck.add(n)
    refreshed = set()
    changed = changed_servers(old, use_api, recheck=recheck, refreshed=refreshed)
    today = int(time.time() // 86400) % 7
    now_s = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def prio(e):
        p = _prio(e)
        if p is not None and LISTING in (e.get("_meta") or {}):
            return (10 + p[0], p[1])  # servers from other directories: after all of the Registry's own work
        return p

    def _prio(e):
        n = e["server"]["name"]
        if n in pending:
            return (-2, "")  # before everything else, so no time budget can leave them unread
        if n not in old:  # new servers: the ones our own pages name first, then those with a source to read
            s = e["server"]
            return (
                0,
                "0"
                if n in FIRST
                else "1"
                if parse_github((s.get("repository") or {}).get("url"))
                else "2"
                if s.get("remotes")
                else "3",
            )
        c = old[n].get("checked_at", "")
        upd = (e.get("_meta") or {}).get("io.modelcontextprotocol.registry/official", {}).get("updatedAt", "")
        if upd > c or old[n].get("entry_fp") != S.entry_fingerprint(e):
            return (-1, c)
        # A new default-branch commit may fill a missing item. Reuse the metadata already read above.
        if n in changed:
            g = old[n].get("github") or {}
            if (
                g.get("head_oid") not in (None, "", UNKNOWN, g.get("commit"))
                and g.get("commit") not in (None, UNKNOWN)
                and "miss" in S.evaluate(e, old[n])["status"].values()
            ):
                return (-1, c)
        if refresh:
            return (1, c)
        if _incomplete(old[n]) and c < retry_cutoff:
            return (1, c)  # finish what could not be read last time before re-reading anything else
        exp = (old[n].get("site") or {}).get("security_txt_expires")
        if (_claimed(old[n]) or n in tracked or n in changed or (exp and exp <= now_s)) and c < claim_cutoff:
            return (1, c)  # claims are re-verified every day, so a claim stays shown and a new one appears the next day
        if c < cutoff:
            return (2, c)
        return (3, c) if _bucket(n) == today and c < claim_cutoff else None

    by_name = {e["server"]["name"]: e for e in reg}
    ranked = [(p, i, e) for i, (p, e) in enumerate((prio(e), e) for e in reg) if p is not None]
    todo = [e for p, i, e in sorted(ranked, key=lambda t: (t[0], t[1]))]
    # servers new from other directories: at most EXT_NEW_PER_DAY a day (counted from the first_checked dates kept
    # in the signals, so a second run on the same day adds no more); the rest follow on the next days
    day = now_s[:10]
    room = max(0, EXT_NEW_PER_DAY - sum(1 for v in old.values() if (v.get("first_checked") or "")[:10] == day))
    new_ext = [e for e in todo if e["server"]["name"] not in old and LISTING in (e.get("_meta") or {})]
    if len(new_ext) > room:
        later = {id(e) for e in new_ext[room:]}
        todo = [e for e in todo if id(e) not in later]
        print("new servers from other directories:", len(new_ext), "- today's room:", room, flush=True)
    print("to scan:", len(todo), flush=True)
    start, done = time.time(), 0
    last_save = start
    from concurrent.futures import FIRST_COMPLETED, wait

    with _phase("deep evidence"), ThreadPoolExecutor(workers) as ex:
        it, running = iter(todo), set()
        while True:
            # keep every worker busy (no waiting for the slowest server of a batch)
            while len(running) < workers * 2 and not (budget_min and time.time() - start > budget_min * 60):
                e = next(it, None)
                if e is None:
                    break
                running.add(ex.submit(server_signals, e, use_api))
            if not running:
                break
            fin, running = wait(running, return_when=FIRST_COMPLETED)
            for f in fin:
                sig = f.result()
                prev = (old.get(sig["name"]) or {}).get("github") or {}
                g = sig.get("github")
                key = (g["owner"].lower(), g["repo"].lower()) if g else None
                if key and key == (prev.get("owner", "").lower(), prev.get("repo", "").lower()):
                    for k in META + ("repo_missing",):
                        if g.get(k, UNKNOWN) == UNKNOWN and k in prev:
                            g[k] = prev[k]
                    # Only a successful lookup in this run can skip the final metadata request.
                    if key in refreshed:
                        g["meta_at"] = prev["meta_at"]
                if LISTING in (by_name[sig["name"]].get("_meta") or {}):
                    sig["first_checked"] = (old.get(sig["name"]) or {}).get("first_checked") or sig["checked_at"]
                old[sig["name"]] = sig
                done += 1
            if time.time() - last_save > 300:  # checkpoint every 5 minutes, not after every batch
                print(done, flush=True)
                _save(old, out)
                last_save = time.time()
        if budget_min and time.time() - start > budget_min * 60:
            print("time budget reached", flush=True)
    if use_api:  # new repositories and file reads still awaiting metadata
        with _phase("new GitHub metadata"):
            print("repository metadata (new):", github_meta(old, fresh_h=20), "repositories", flush=True)
        # the ids of claims waiting for a place are read again now: a place is bound to this run's identity
        waiting = {n: old[n] for n in pending if n in old and old[n].get("github")}
        if waiting:
            with _phase("pending claims"):
                print(
                    "repository metadata (claims waiting for a place):",
                    github_meta(waiting),
                    "repositories",
                    flush=True,
                )
    _save(old, out)
    print("scanned:", done, "signals:", len(old))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "registry":
        fetch_registry(sys.argv[2])
    elif cmd == "signals":
        names = None
        if "--names" in sys.argv:
            names = set(open(sys.argv[sys.argv.index("--names") + 1]).read().split())
        budget = float(sys.argv[sys.argv.index("--budget-minutes") + 1]) if "--budget-minutes" in sys.argv else None
        claims = sys.argv[sys.argv.index("--claims") + 1] if "--claims" in sys.argv else None
        collect(
            sys.argv[2],
            sys.argv[3],
            names,
            "--github-api" in sys.argv,
            "--refresh" in sys.argv,
            budget_min=budget,
            claims_path=claims,
        )
