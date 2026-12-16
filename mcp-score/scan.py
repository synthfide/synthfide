"""Collect public, verifiable signals for MCP servers in the official MCP Registry.

Stdlib only. Usage:
  python scan.py registry  OUT/registry.json
  python scan.py signals   OUT/registry.json OUT/signals.json [--names FILE] [--github-api] [--refresh]

Every network check records a value, None (checked, not found) or "unknown"
(timeout, rate limit, host not reachable). Unknown is never treated as a failure.
"""
import json, os, re, sys, time, threading, urllib.request, urllib.parse, urllib.error
from concurrent.futures import ThreadPoolExecutor

UA = {"User-Agent": "synthfide-mcp-score/1 (+https://synthfide.com/mcp/)"}
REGISTRY = "https://registry.modelcontextprotocol.io/v0/servers"
UNKNOWN = "unknown"
_cache, _lock = {}, threading.Lock()
_api = {"left": int(os.environ.get("GITHUB_API_MAX", "900"))}  # stay inside the hourly GITHUB_TOKEN limit


def take_api(n):
    with _lock:
        if _api["left"] < n:
            return False
        _api["left"] -= n
        return True


# Hosts we query as APIs. Any other host comes from Registry data and is treated as untrusted input.
TRUSTED_HOSTS = {"registry.modelcontextprotocol.io", "raw.githubusercontent.com", "api.github.com", "github.com",
                 "registry.npmjs.org", "pypi.org", "ghcr.io"}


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


def http(url, method="GET", headers=None, limit=400_000, retries=2):
    """Return (status, body). status 0 = unknown (network problem), 404 = not found, 403 = refused."""
    key = (method, url)
    with _lock:
        if key in _cache:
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
    res = (0, b"")
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, method=method, headers=h)
            with _opener.open(req, timeout=25) as r:
                res = (r.status, r.read(limit) if method == "GET" else b"")
            break
        except urllib.error.HTTPError as e:
            if e.code in (404, 410, 451):
                res = (404, b"")
                break
            if e.code in (403, 429, 500, 502, 503, 504) and i < retries:
                time.sleep(2 + 3 * i)
                continue
            break
        except Exception:
            if i < retries:
                time.sleep(1 + i)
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
                p = subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout",
                                    f"https://github.com/{owner}/{repo}.git", d], capture_output=True, text=True, timeout=120, env=env)
                if p.returncode == 0:
                    t = subprocess.run(["git", "-C", d, "ls-tree", "-r", "--name-only", "HEAD"], capture_output=True, text=True, timeout=60)
                    h = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20)
                    if t.returncode == 0:
                        res = (h.stdout.strip(), set(t.stdout.splitlines()))
                    elif "does not have any commits" in (t.stderr + h.stderr) or "unknown revision" in t.stderr:
                        res = ("", set())  # empty repository
                else:
                    err = p.stderr.lower()
                    if "not found" in err or "could not read username" in err or "authentication" in err or "terminal prompts disabled" in err:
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


DOC_HINTS = re.compile(r"(npx |uvx |pip install|npm install|docker run|\"mcpServers\"|claude mcp add|mcp\.json|"
                       r"#+ *install|#+ *usage|#+ *configuration|#+ *setup|#+ *quick ?start|#+ *getting started)", re.I)


def declares_name(owner, repo, pre, name, readme_text):
    """Where the repository itself declares this exact Registry name: server.json "name",
    package.json "mcpName" (npm ownership proof) or "mcp-name: <name>" in the README (PyPI proof)."""
    unknown = False
    tree = repo_tree(owner, repo)
    for path, key in ((pre + "server.json", "name"), ("server.json", "name"), (pre + "package.json", "mcpName"), ("package.json", "mcpName")):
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
    s = {"owner": owner, "repo": repo, "subfolder": sub or None,
         "public": True if isinstance(tree, tuple) else False if tree is None else UNKNOWN}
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
    lic = ["LICENSE", "LICENSE.md", "LICENSE.txt", "LICENCE", "COPYING", "license", "License", "LICENSE-MIT",
           "LICENSE-APACHE", "LICENSE.rst", "license.md", "License.md", "LICENCE.md", "COPYING.md", "UNLICENSE"]
    s["license_file"] = first_present(owner, repo, ([pre + n for n in lic[:3]] if sub else []) + lic)
    sec = ["SECURITY.md", ".github/SECURITY.md", "docs/SECURITY.md", "security.md", "SECURITY.MD", "Security.md", ".github/security.md"]
    s["security_file"] = first_present(owner, repo, ([pre + "SECURITY.md"] if sub else []) + sec)
    if s["security_file"] is None:  # organization-wide default policy in <owner>/.github
        org = first_present(owner, ".github", ["SECURITY.md", ".github/SECURITY.md", "docs/SECURITY.md"])
        if org not in (None, UNKNOWN):
            s["security_file"] = f"{owner}/.github/{org}"
        elif org == UNKNOWN:
            s["security_file"] = UNKNOWN
    s["changelog_file"] = first_present(owner, repo, ([pre + "CHANGELOG.md"] if sub else []) + ["CHANGELOG.md", "CHANGELOG", "changelog.md", "CHANGES.md", "CHANGES.rst", "HISTORY.md", "RELEASES.md", "NEWS.md", "CHANGELOG.rst"])
    s["declares"] = declares_name(owner, repo, pre, name, readme_text)
    tree = repo_tree(owner, repo)
    has_claim = isinstance(tree, tuple) and ".github/synthfide.json" in tree[1]
    claim = get_json(raw(owner, repo, ".github/synthfide.json"), limit=20_000) if has_claim else (UNKNOWN if tree == UNKNOWN else None)
    s["claim"] = claim if isinstance(claim, (dict, list)) else (UNKNOWN if claim == UNKNOWN else None)
    s["archived"] = UNKNOWN
    s["pushed_at"] = UNKNOWN
    want_ids = isinstance(s["claim"], (dict, list))  # claims are bound to stable repository and owner ids
    # Repository metadata needs the GitHub API, which has an hourly budget. Claims always get the
    # repository and owner ids, but only servers inside the budget get the fields that score
    # (archived, last push, releases), so a claim can never change a score.
    full = use_api and take_api(2)
    if full or (use_api and want_ids):
        h = {"Accept": "application/vnd.github+json"}
        if os.environ.get("GITHUB_TOKEN"):
            h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
        j = get_json(f"https://api.github.com/repos/{owner}/{repo}", headers=h)
        if isinstance(j, dict):
            s["fork"] = bool(j.get("fork"))
            s["repo_id"] = j.get("id")
            s["owner_id"] = (j.get("owner") or {}).get("id")
            s["full_name"] = j.get("full_name")
            if full:
                s["archived"] = bool(j.get("archived"))
                s["pushed_at"] = j.get("pushed_at")
                s["stars"] = j.get("stargazers_count")
                rel = get_json(f"https://api.github.com/repos/{owner}/{repo}/releases?per_page=2", headers=h)
                if isinstance(rel, list):
                    s["releases"] = len(rel)
        elif j is None and full:
            s["archived"] = s["pushed_at"] = None
            s["repo_missing"] = True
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
    return {"exists": True, "version_found": version in vers, "versions": len(vers), "license": lic,
            "repository": repo, "homepage": meta.get("homepage"), "last_release": times.get(latest) or times.get("modified")}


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
    return {"exists": True, "version_found": version in rel, "versions": len(rel), "license": lic,
            "repository": urls, "last_release": last}


def ghcr_signals(ident):
    m = re.match(r"ghcr\.io/([^:@]+)(?::([^@]+))?", ident)
    if not m:
        return {"exists": UNKNOWN}
    repo, tag = m.group(1).lower(), m.group(2) or "latest"
    tok = get_json(f"https://ghcr.io/token?scope=repository:{repo}:pull")
    if not isinstance(tok, dict) or "token" not in tok:
        return {"exists": UNKNOWN}
    h = {"Authorization": "Bearer " + tok["token"], "Accept": "application/vnd.oci.image.index.v1+json, "
         "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, "
         "application/vnd.docker.distribution.manifest.v2+json"}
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


def security_txt_ok(body, now=None):
    """RFC 9116: needs a Contact field and an Expires field that is not in the past."""
    text = body.decode("utf-8", "ignore")
    if not re.search(r"(?im)^contact:\s*\S+", text):
        return False
    m = re.search(r"(?im)^expires:\s*(\S+)", text)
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
    if s.get("websiteUrl"):
        st, body = http(s["websiteUrl"], limit=600_000)
        out["docs_ok"] = UNKNOWN if st == 0 else (st == 200 and bool(MCP_WORDS.search(body)))
    hosts = {urllib.parse.urlparse(u).hostname for u in [s.get("websiteUrl")] + [r.get("url") for r in s["remotes"]] if u}
    unknown = False
    for h in sorted(h for h in hosts if h):
        st, body = http(f"https://{h}/.well-known/security.txt", limit=20_000)
        if st == 200 and security_txt_ok(body):
            out["security_txt"] = f"https://{h}/.well-known/security.txt"
            break
        if st == 0:
            unknown = True
    if not out["security_txt"] and unknown:
        out["security_txt"] = UNKNOWN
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
            for u in re.findall(r"https?://(?:www\.)?github\.com/[^\s#?]+", str(p.get("repository") or "").replace("git+", "")):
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
    if not s.get("packages") and s.get("remotes"):
        sig["site"] = site_signals(s)
    ns = s["name"].split("/")[0]
    if not ns.startswith("io.github.") and "." in ns:
        domain = ".".join(reversed(ns.split(".")))
        url = f"https://{domain}/.well-known/synthfide.json"
        doc = get_json(url, limit=20_000)
        site = sig.setdefault("site", {})
        site["claim_domain"], site["claim_url"] = domain, url
        site["claim"] = doc if isinstance(doc, (dict, list)) else (UNKNOWN if doc == UNKNOWN else None)
    sig["checked_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return sig


def _save(data, path):
    """Write to a temporary file and rename, so a crash never leaves a half-written signals file."""
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def collect(reg_path, out, names=None, use_api=False, refresh=False, workers=24, max_age_days=7, budget_min=None):
    """Incremental: scan new servers first, then entries updated in the Registry since their last
    check, then the oldest checks beyond max_age_days. Stops after budget_min minutes."""
    reg = json.load(open(reg_path))
    if names:
        reg = [e for e in reg if e["server"]["name"] in names]
    old = json.load(open(out)) if os.path.exists(out) else {}
    live = {e["server"]["name"] for e in json.load(open(reg_path))}
    old = {k: v for k, v in old.items() if k in live}  # drop servers removed from the Registry
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - max_age_days * 86400))

    def prio(e):
        n = e["server"]["name"]
        if n not in old:
            return (0, "")
        c = old[n].get("checked_at", "")
        upd = e["_meta"].get("io.modelcontextprotocol.registry/official", {}).get("updatedAt", "")
        if refresh or upd > c:
            return (1, c)
        return (2, c) if c < cutoff else None

    ranked = [(p, i, e) for i, (p, e) in enumerate((prio(e), e) for e in reg) if p is not None]
    todo = [e for p, i, e in sorted(ranked, key=lambda t: (t[0], t[1]))]
    print("to scan:", len(todo), flush=True)
    start, done = time.time(), 0
    last_save = start
    from concurrent.futures import FIRST_COMPLETED, wait
    with ThreadPoolExecutor(workers) as ex:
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
                old[sig["name"]] = sig
                done += 1
            if time.time() - last_save > 300:  # checkpoint every 5 minutes, not after every batch
                print(done, flush=True)
                _save(old, out)
                last_save = time.time()
        if budget_min and time.time() - start > budget_min * 60:
            print("time budget reached", flush=True)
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
        collect(sys.argv[2], sys.argv[3], names, "--github-api" in sys.argv, "--refresh" in sys.argv, budget_min=budget)
