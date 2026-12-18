"""What installing an MCP server asks of you, from public facts only, for each way to install it: the secrets the
Registry entry declares, public vulnerability records (OSV) for the exact package version it declares, and whether
installing runs scripts. None of it changes a transparency score, a tier or any ranking.

  python before_install.py osv REGISTRY.json OSV_CACHE.json    # refresh the OSV records of every declared version

Each fact is bound to one way to install (a package at a version, or a remote endpoint). Only names and structured
facts leave this module: never an input's value or default (they can hold example keys), and never advisory text.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request

OSV = "https://api.osv.dev/v1"
UA = {"User-Agent": "synthfide-mcp-score/1 (+https://synthfide.com/mcp/)", "Content-Type": "application/json"}
NAME = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
ECOSYSTEM = {"npm": "npm", "pypi": "PyPI"}


# ------------------------------------------------------------------ 1. secrets you are asked to provide
TEMPLATE = re.compile(r"\{([A-Za-z0-9_.\-]+)\}")


class Unreadable(Exception):
    """A declaration shaped in a way this module does not read: the answer is unknown, never 'none declared'."""


def _bound(value, vars_):
    """The placeholders of a value that name a declared variable (an unbound {x} stays as written, per server.json)."""
    return [u for u in TEMPLATE.findall(value) if u in vars_] if isinstance(value, str) else []


def _flag(d, key):
    v = d.get(key)
    if v is not None and not isinstance(v, bool):
        raise Unreadable(key)
    return v is True


def _shown(inp, where, var=None, single=True):
    """The name a person would recognise, or None (shown as 'a key').
    env and header: their own name; url: the variable's name. arg: NAME from a NAME={var} value, else a long option
    (--api-key -> api-key), else the positional hint. A nested variable takes the name of what it fills in when it is
    the only variable there, else its own name."""
    name = inp.get("name") if isinstance(inp.get("name"), str) else None
    if where == "url":
        return var or name
    if where in ("env", "header"):
        return name if single or var is None else var
    v = inp.get("value") if isinstance(inp.get("value"), str) else ""
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]{0,63})=\{([^}]+)\}$", v)
    if m and (var is None or m.group(2) == var):
        return m.group(1)
    if var is not None and not single:
        return var
    if name and name.startswith("--") and len(name) > 3:
        return name[2:]
    if inp.get("type") == "positional" and isinstance(inp.get("valueHint"), str):
        return inp["valueHint"]
    return var


def _secret_inputs(inp, where):
    """(name, where, required, id) for each secret value you are asked to provide: the input itself when its value is
    left to you, and each secret variable its value uses. A value the entry sets in full is not asked for."""
    if not isinstance(inp, dict):
        raise Unreadable(where)
    vars_ = inp.get("variables")
    if vars_ is not None and not isinstance(vars_, dict):
        raise Unreadable(where)
    vars_ = vars_ or {}
    value = inp.get("value")
    if value is not None and not isinstance(value, str):
        raise Unreadable(where)
    used = _bound(value, vars_)
    out = []
    if _flag(inp, "isSecret") and not value:  # no value: the user provides it
        out.append((_shown(inp, where), where, _flag(inp, "isRequired"), id(inp)))
    names = sorted(set(used))
    for vname in names:
        v = vars_[vname]
        if not isinstance(v, dict):
            raise Unreadable(where)
        if _flag(v, "isSecret") and not v.get("value"):
            out.append((_shown(inp, where, vname, len(names) == 1), where, _flag(v, "isRequired") or _flag(inp, "isRequired"), (id(inp), vname)))
    return out


def _list(x, where):
    if x is None:
        return []
    if not isinstance(x, list):
        raise Unreadable(where)
    return x


def _clean(items):
    """One entry per declared input (two inputs are never merged); names that fail the format show as None."""
    out, seen = [], set()
    for name, where, req, ident in items:
        if ident in seen:
            continue
        seen.add(ident)
        n = name if isinstance(name, str) and NAME.match(name) and not name.startswith("-") else None
        out.append({"name": n, "where": where, "required": req})
    return sorted(out, key=lambda x: (x["name"] or "~", x["where"]))


def _vars(holder, where):
    """Secret variables of a URL template that the URL really uses."""
    v = holder.get("variables")
    if v is None:
        return []
    if not isinstance(v, dict) or not isinstance(holder.get("url"), str):
        raise Unreadable(where)
    items = []
    for vname in sorted(set(_bound(holder["url"], v))):
        x = v[vname]
        if not isinstance(x, dict):
            raise Unreadable(where)
        if _flag(x, "isSecret") and not x.get("value"):
            items.append((vname, "url", _flag(x, "isRequired"), ("url", vname)))
    return items


def secrets_of(raw, kind):
    """{status, items}: declared (some to provide), none_declared (read in full, none found), unknown (unreadable)."""
    try:
        items = []
        if kind == "package":
            for e in _list(raw.get("environmentVariables"), "env"):
                items += _secret_inputs(e, "env")
            for key in ("runtimeArguments", "packageArguments"):
                for a in _list(raw.get(key), "arg"):
                    items += _secret_inputs(a, "arg")
            t = raw.get("transport") if raw.get("transport") is not None else {}
            if not isinstance(t, dict):
                raise Unreadable("transport")
            for h in _list(t.get("headers"), "header"):
                items += _secret_inputs(h, "header")
            items += _vars(t, "url")
        else:
            for h in _list(raw.get("headers"), "header"):
                items += _secret_inputs(h, "header")
            items += _vars(raw, "url")
    except Unreadable:
        return {"status": "unknown", "items": []}
    out = _clean(items)
    return {"status": "declared" if out else "none_declared", "items": out}


# ------------------------------------------------------------------ how it starts (local packages)
HOST_PORT = re.compile(r"^(?:(?:\[[0-9A-Fa-f:.]+\]|[0-9.]+):)?([0-9]{1,5})(?:-[0-9]{1,5})?:[0-9]{1,5}(?:-[0-9]{1,5})?(?:/(?:tcp|udp|sctp))?$")
DOCKER = ("docker", "podman")


def _host_port(value):
    """8085 from 8085:8085, 127.0.0.1:8085:80, [::1]:8085:80 or 8085:80/tcp; None when it is not a fixed host port."""
    if not isinstance(value, str) or not value.isascii():
        return None
    m = HOST_PORT.match(value.strip())
    if not m:
        return None
    p = int(m.group(1))
    return p if 0 < p < 65536 else None


def _mount(flag, value):
    """'bind' (a folder of your computer), 'other' (a named volume or a memory file system) or None (not sure)."""
    if not isinstance(value, str) or TEMPLATE.search(value):
        return None
    if flag == "--mount":
        kv = dict(x.split("=", 1) for x in value.split(",") if "=" in x)
        t = kv.get("type", "volume")
        return "bind" if t == "bind" else "other" if t in ("volume", "tmpfs") else None
    src = value.split(":", 1)[0] if ":" in value else ""
    if re.match(r"^(/|~|\.|[A-Za-z]:[\\/])", src):
        return "bind"
    return "other" if re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$", src) else None


def startup(raw, via):
    """What the entry's own launch declaration says, read only where its meaning is known (docker or podman): host
    ports it publishes, and whether it mounts a folder of your computer (True), not (False) or cannot be told (None)."""
    hint = raw.get("runtimeHint") if isinstance(raw.get("runtimeHint"), str) and NAME.match(raw.get("runtimeHint") or "") else None
    runtime = hint or {"npm": "npx", "pypi": "uvx", "oci": "docker"}.get(via["type"])
    args = raw.get("runtimeArguments") if isinstance(raw.get("runtimeArguments"), list) else []
    if runtime not in DOCKER:
        return {"runtime": runtime, "ports": [], "mounts": False}
    ports, mounts = set(), False
    flags = []  # (flag, value) pairs, from named arguments and from positional "-p 8080:80" or a flag then its value
    for i, a in enumerate(args):
        if not isinstance(a, dict):
            continue
        n, v = a.get("name"), a.get("value")
        if a.get("type") == "named" and isinstance(n, str):
            if v is None and i + 1 < len(args) and isinstance(args[i + 1], dict) and args[i + 1].get("type") == "positional":
                v = args[i + 1].get("value")
            flags.append((n, v))
        elif a.get("type") == "positional" and isinstance(v, str):
            m = re.match(r"^(-p|--publish|-v|--volume|--mount)(?:=|\s+)(.+)$", v)
            if m:
                flags.append((m.group(1), m.group(2)))
    for n, v in flags:
        if n in ("-p", "--publish"):
            hp = _host_port(v)
            if hp:
                ports.add(hp)
        elif n in ("-v", "--volume", "--mount"):
            k = _mount(n, v)
            if k == "bind":
                mounts = True
            elif k is None and mounts is False:
                mounts = None
    return {"runtime": runtime, "ports": sorted(ports), "mounts": mounts}


def _secretish(seg):
    """A path part that could be a key: long, with letters and digits mixed, and not a {placeholder}."""
    return (len(seg) >= 20 and not TEMPLATE.fullmatch(seg) and re.search(r"[A-Za-z]", seg) and re.search(r"[0-9]", seg)) or \
        bool(re.match(r"^(sk|pk|ghp|gho|xox[abp]|AKIA)[-_]", seg))


def public_url(url):
    """The address as it may be shown: scheme, host, port and path only (no user name, password, query or fragment),
    with any path part that could be a key replaced by '…'. None when the address cannot be read."""
    try:
        u = urllib.parse.urlsplit(url)
        host, port = u.hostname, u.port
    except ValueError:
        return None
    if u.scheme not in ("http", "https") or not host:
        return None
    path = "/".join("…" if _secretish(x) else x for x in u.path.split("/"))
    return f"{u.scheme}://{host}{':' + str(port) if port else ''}{path}"


def ways(server):
    """[(via, kind, package-or-remote)]: every way to install a server, in the entry's order. A remote's address is
    kept only in its public form (public_url)."""
    out = []
    for p in server.get("packages") or []:
        if isinstance(p, dict) and isinstance(p.get("identifier"), str):
            v = p.get("version") if isinstance(p.get("version"), str) else None
            out.append(({"type": p.get("registryType") or "?", "id": p["identifier"], "version": v}, "package", p))
    for r in server.get("remotes") or []:
        if isinstance(r, dict) and isinstance(r.get("url"), str):
            out.append(({"type": "remote", "url": public_url(r["url"]), "transport": r.get("type") if isinstance(r.get("type"), str) else None}, "remote", r))
    return out


# ------------------------------------------------------------------ 2. OSV records for an exact version
def _post(url, body, opener):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=UA, method="POST")
    with opener(req, timeout=60) as r:
        return json.loads(r.read())


def _get(url, opener):
    with opener(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.loads(r.read())


def osv_query(pkgs, opener=urllib.request.urlopen, batch=1000, pages=20):
    """{(ecosystem, name, version): {"ids": {id: modified}, "complete": bool}} for each exact package version.
    A query whose pages could not all be read is marked incomplete; a batch that failed leaves its versions out."""
    out = {}
    pkgs = sorted(set(pkgs))
    for i in range(0, len(pkgs), batch):
        part = pkgs[i:i + batch]
        todo = {k: None for k in part}  # page token per query still open
        for k in part:
            out[k] = {"ids": {}, "complete": True}
        for _ in range(pages):
            ask = [k for k in part if k in todo]
            if not ask:
                break
            qs = [{"package": {"ecosystem": k[0], "name": k[1]}, "version": k[2], **({"page_token": todo[k]} if todo[k] else {})} for k in ask]
            try:
                res = _post(f"{OSV}/querybatch", {"queries": qs}, opener).get("results") or []
            except Exception:
                for k in ask:
                    if out[k]["ids"] or todo[k]:
                        out[k]["complete"] = False  # some pages read, the rest not
                    else:
                        out.pop(k, None)  # nothing read: unknown
                todo.clear()
                break
            for k, r in zip(ask, res + [None] * (len(ask) - len(res))):
                if not isinstance(r, dict):
                    out[k]["complete"] = False
                    todo.pop(k, None)
                    continue
                for v in r.get("vulns") or []:
                    if isinstance(v, dict) and isinstance(v.get("id"), str):
                        out[k]["ids"][v["id"]] = v.get("modified") or ""
                if r.get("next_page_token"):
                    todo[k] = r["next_page_token"]
                else:
                    todo.pop(k, None)
        for k in todo:  # still paging after the last allowed page
            if k in out:
                out[k]["complete"] = False
    return out


def _key(v, eco):
    """A comparable key for plain release versions (1.2.3, with an optional npm -pre part); None for anything else,
    so a range is only matched when the comparison is certain."""
    if not isinstance(v, str):
        return None
    if eco == "npm":
        m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.\-]+))?(?:\+[0-9A-Za-z.\-]+)?$", v)
        if not m:
            return None
        pre = m.group(4)
        if pre is None:
            return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 1, ())
        ids = tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in pre.split("."))
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0, ids)
    if re.match(r"^\d+(\.\d+)*$", v):  # PyPI: release numbers only (no pre, post or dev parts)
        t = [int(x) for x in v.split(".")]
        while len(t) > 1 and t[-1] == 0:
            t.pop()
        return tuple(t)
    return None


def _range(rg, want, eco):
    """Per the OSV schema's evaluation: events sorted by version, then introduced / fixed / last_affected / limit.
    (affected, fix): affected True/False, or None when a version in the range cannot be compared for sure; fix is
    the first fixed version above this one, or None when none is listed."""
    evs = []
    for ev in (rg or {}).get("events") or []:
        if not isinstance(ev, dict) or len(ev) != 1:
            return None, None
        (kind, v), = ev.items()
        if kind not in ("introduced", "fixed", "last_affected", "limit"):
            return None, None
        k = (-1,) if kind == "introduced" and v == "0" else _key(v, eco)
        if k is None:
            return None, None
        evs.append((k, kind, v))
    if not evs:
        return None, None
    ok = lambda a, b: (a == (-1,)) or (b != (-1,) and a <= b)  # noqa: E731  a <= b, with (-1,) below everything
    lt = lambda a, b: a != b and ok(a, b)  # noqa: E731
    limits = [k for k, kind, _ in evs if kind == "limit"]
    if limits and not any(lt(want, k) for k in limits):
        return False, None
    affected = False
    for k, kind, _ in sorted((e for e in evs if e[1] != "limit"), key=lambda e: (e[0] != (-1,), e[0] if e[0] != (-1,) else ())):
        if kind == "introduced" and ok(k, want):
            affected = True
        elif kind == "fixed" and ok(k, want):
            affected = False
        elif kind == "last_affected" and lt(k, want):
            affected = False
    if not affected:
        return False, None
    above = [(k, v) for k, kind, v in evs if kind == "fixed" and lt(want, k)]
    return True, (min(above, key=lambda x: x[0])[1] if above else None)


def match(vuln, ecosystem, name, version):
    """(matched, fixed_in) for one exact version. matched: True (a range or the version list holds it), False (no range
    holds it) or None (not sure). fixed_in: the fixed versions of the ranges that hold it, [] when they list none, None
    when not sure."""
    want = _key(version, ecosystem)
    hit, unsure, fixes, nofix = False, False, set(), False
    for a in vuln.get("affected") or []:
        p = (a or {}).get("package") or {}
        if p.get("ecosystem") != ecosystem or str(p.get("name", "")).lower() != name.lower():
            continue
        if version in (a.get("versions") or []):
            hit = True
        for rg in a.get("ranges") or []:
            if (rg or {}).get("type") not in ("SEMVER", "ECOSYSTEM"):
                continue
            if want is None:
                unsure = True
                continue
            aff, fix = _range(rg, want, ecosystem)
            if aff is None:
                unsure = True
            elif aff:
                hit = True
                if fix:
                    fixes.add(fix)
                else:
                    nofix = True
    if hit:
        return True, (None if unsure else sorted(fixes) if fixes or not nofix else [])
    return (None if unsure or want is None else False), None


def osv_details(ids, cache, opener=urllib.request.urlopen):
    """Fills cache {id: {"modified", "aliases", "withdrawn", "affected"}} for each id whose modified time changed.
    Returns the ids whose current details could not be read."""
    failed = set()
    for vid, modified in ids.items():
        c = cache.get(vid)
        if c and c.get("modified") == modified:
            continue
        try:
            v = _get(f"{OSV}/vulns/{urllib.parse.quote(vid)}", opener)
        except Exception:
            failed.add(vid)
            continue
        cache[vid] = {"modified": modified, "aliases": [a for a in v.get("aliases") or [] if isinstance(a, str)][:10],
                      "withdrawn": v.get("withdrawn") if isinstance(v.get("withdrawn"), str) else None,
                      "affected": [{"package": a.get("package"), "ranges": a.get("ranges"), "versions": a.get("versions")} for a in v.get("affected") or [] if isinstance(a, dict)]}
    return failed


def refresh(registry, cache_path, opener=urllib.request.urlopen, now=None):
    """Reads the OSV records of every npm and PyPI version the Registry declares; writes the cache file. A version
    whose records were not all read, or whose record details could not be read, is marked incomplete."""
    try:
        cache = json.load(open(cache_path))
    except (OSError, ValueError):
        cache = {}
    pkgs = set()
    for e in registry:
        for via, kind, _ in ways(e.get("server") or {}):
            if kind == "package" and via["type"] in ECOSYSTEM and via["version"]:
                pkgs.add((ECOSYSTEM[via["type"]], via["id"], via["version"]))
    res = osv_query(pkgs, opener)
    details = cache.get("details", {}) if isinstance(cache.get("details"), dict) else {}
    ids = {}
    for r in res.values():
        ids.update(r["ids"])
    failed = osv_details(ids, details, opener)
    stamp = now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    versions = {"|".join(k): {"ids": v["ids"], "complete": v["complete"] and not (set(v["ids"]) & failed)} for k, v in res.items()}
    out = {"checked_at": stamp, "versions": versions, "details": {i: details[i] for i in ids if i in details and i not in failed}}
    with open(cache_path + ".tmp", "w") as f:
        json.dump(out, f, separators=(",", ":"))
    import os
    os.replace(cache_path + ".tmp", cache_path)
    return out


# ------------------------------------------------------------------ the facts for one server
def vulnerabilities(via, osv):
    """The OSV fact for one package way to install."""
    eco = ECOSYSTEM.get(via["type"])
    if not eco:
        return None  # not looked up (containers and other package types)
    if not via["version"]:
        return {"status": "version_unknown"}
    if not osv or "versions" not in osv:
        return {"status": "unknown"}
    r = osv["versions"].get("|".join((eco, via["id"], via["version"])))
    if r is None:
        return {"status": "unknown"}
    recs = []
    ids = r["ids"] if isinstance(r.get("ids"), dict) else {}
    for vid, modified in sorted(ids.items()):
        d = (osv.get("details") or {}).get(vid)
        if d and d.get("modified") != modified:
            d = None  # details of an older revision never stand for the current one
        if d and d.get("withdrawn"):
            continue  # the record's publisher withdrew it
        matched, fixes = match(d, eco, via["id"], via["version"]) if d else (None, None)
        recs.append({"id": vid, "url": f"https://osv.dev/vulnerability/{urllib.parse.quote(vid)}", "matched": matched, "fixed_in": fixes})
    complete = r.get("complete") is True and all((osv.get("details") or {}).get(v, {}).get("modified") == m for v, m in ids.items())
    if not complete:
        return {"status": "incomplete", "records": recs, "checked_at": osv.get("checked_at")}
    return {"status": "found" if recs else "none_found", "records": recs, "checked_at": osv.get("checked_at")}


def install_scripts(via, pkg_sig):
    """What the package declares about running code at install time. Declarations only: npm can skip scripts, and
    pip may build or reuse a cached build depending on the computer."""
    if via["type"] == "npm":
        if not via["version"]:
            return {"status": "version_unknown"}
        s = (pkg_sig or {}).get("install_scripts")
        if not isinstance(s, dict):
            return {"status": "unknown"}
        phases = [p for p in s.get("phases") or [] if p in ("preinstall", "install", "postinstall")]
        if phases:
            return {"status": "declared", "phases": phases}
        return {"status": "marked"} if s.get("marked") else {"status": "none_found"}
    if via["type"] == "pypi":
        if not via["version"]:
            return {"status": "version_unknown"}
        k = (pkg_sig or {}).get("dists")  # the kinds of files PyPI lists for this version
        if not isinstance(k, list):
            return {"status": "unknown"}
        if not k:
            return {"status": "no_files"}
        if "bdist_wheel" in k:
            return {"status": "has_wheel"}
        return {"status": "source_only"} if k == ["sdist"] else {"status": "unknown"}
    return None


def facts(entry, sig, osv):
    """[{via, secrets, startup?, vulnerabilities?, install_scripts?}] for each way to install the server. A way whose
    declaration cannot be read gives unknown facts; one bad entry never stops the others."""
    s = entry.get("server") or {}
    pkg_sigs = {(p.get("type"), p.get("identifier"), p.get("version")): p for p in (sig or {}).get("packages") or [] if isinstance(p, dict)}
    out = []
    for via, kind, raw in ways(s):
        try:
            f = {"via": via, "secrets": secrets_of(raw, kind)}
            if kind == "package":
                f["startup"] = startup(raw, via)
                v = vulnerabilities(via, osv)
                if v:
                    f["vulnerabilities"] = v
                i = install_scripts(via, pkg_sigs.get((via["type"], via["id"], via["version"])))
                if i:
                    f["install_scripts"] = i
        except Exception:
            f = {"via": via, "secrets": {"status": "unknown", "items": []}}
        out.append(f)
    return out


# ------------------------------------------------------------------ the server page card
WHERE = {"env": ("an environment variable", "环境变量"), "arg": ("a launch argument", "启动参数"),
         "header": ("a request header", "请求头"), "url": ("part of the address", "地址里的一部分")}


def _way(via, T, esc):
    if via["type"] == "remote":
        u = via.get("url")
        return T(f"Connect to {esc(u)}", f"连接远程地址 {esc(u)}") if u else T("Connect to a remote address", "连接远程地址")
    label = {"npm": "npm", "pypi": "PyPI", "oci": "Docker"}.get(via["type"], esc(via["type"]))
    v = f'@{esc(via["version"])}' if via.get("version") else ""
    return T(f"Install with {label}: {esc(via['id'])}{v}", f"用 {label} 安装：{esc(via['id'])}{v}")


def _secrets_line(s, T, esc):
    if s["status"] == "unknown":
        return T("This part of the Registry entry could not be read, so the keys it asks for are not confirmed.",
                 "Registry 声明里这部分没能读懂，需要哪些密钥未确认。")
    if s["status"] == "none_declared":
        return T("The Registry entry lists no key for you to provide.", "Registry 声明里没有列出需要你提供的密钥。")
    en = ", ".join(f'{esc(i["name"]) if i["name"] else "a key"} ({"required" if i["required"] else "optional"}, as {WHERE[i["where"]][0]})' for i in s["items"])
    zh = "、".join(f'{esc(i["name"]) if i["name"] else "一个密钥"}（{"必填" if i["required"] else "可选"}，填在{WHERE[i["where"]][1]}）' for i in s["items"])
    return T(f"Asks you for: {en}.", f"需要你提供：{zh}。")


def _startup_line(st, T, esc):
    if not st or not (st.get("ports") or st.get("mounts") is not False):
        return ""
    en, zh = [], []
    if st.get("ports"):
        p = ", ".join(str(x) for x in st["ports"])
        en.append(f"publishes port {p} on your computer")
        zh.append(f"会占用本机端口 {p}")
    if st.get("mounts"):
        en.append("mounts a folder of your computer")
        zh.append("会挂载你电脑上的文件夹")
    elif st.get("mounts") is None:
        en.append("mounts something whose kind is not confirmed")
        zh.append("有挂载设置，类型未确认")
    return T(f"Its launch settings say it {' and '.join(en)}.", f"声明的启动参数显示：{'，'.join(zh)}。")


def _fix(r, T, esc):
    if r.get("matched") is not True:
        return T("whether it affects this version is not confirmed", "是否影响这个版本未确认")
    if r.get("fixed_in"):
        f = ", ".join(esc(x) for x in r["fixed_in"])
        return T(f"fixed in {f}", f"已在 {f} 修复")
    if r.get("fixed_in") == []:
        return T("OSV lists no fix it can confirm", "OSV 未列出可确认的修复版本")
    return T("see the record for fixes", "修复情况见原文")


def E(en, zh):
    return en


def Z(en, zh):
    return zh


def _osv_line(v, T, esc):
    st, day = v["status"], esc((v.get("checked_at") or "")[:10])
    if st == "version_unknown":
        return T("The Registry entry does not name a version, so no vulnerability records were looked up.", "Registry 声明没有写明版本，所以没有查询漏洞记录。")
    if st == "unknown":
        return T("Public vulnerability records could not be read today.", "今天没能查询公开漏洞记录。")
    if st == "none_found":
        return T(f"No record for this version in the public vulnerability database OSV ({day}).", f"公开漏洞库 OSV 里没有找到这个版本的记录（{day}）。")
    link = lambda r: f'<a href="{esc(r["url"])}" rel="nofollow noopener">{esc(r["id"])}</a>'  # noqa: E731
    recs = T("; ".join(f"{link(r)} ({_fix(r, E, esc)})" for r in v["records"][:5]), "；".join(f"{link(r)}（{_fix(r, Z, esc)}）" for r in v["records"][:5]))
    more = len(v["records"]) - 5
    rest = T(f" and {more} more", f" 等另外 {more} 条") if more > 0 else ""
    if st == "incomplete":
        return T(f"OSV records for this version, not all read ({day}): {recs}{rest}.", f"OSV 里这个版本的记录没有全部读到（{day}）：{recs}{rest}。")
    n = len(v["records"])
    return T(f"Asked about this version, OSV returns {n} record{'' if n == 1 else 's'} ({day}): {recs}{rest}.", f"向公开漏洞库 OSV 查询这个版本，返回 {n} 条记录（{day}）：{recs}{rest}。")


SCRIPT_WORDS = {
    "marked": ("The package marks an install step; which one is not confirmed.", "这个包标记了安装步骤，具体是哪个阶段未确认。"),
    "none_found": ("No install script is declared in its public information.", "公开信息中未发现安装脚本声明。"),
    "source_only": ("This version comes as source only, so installing may build it on your computer.", "这个版本只提供源码包，安装时可能需要在本机构建。"),
    "has_wheel": ("This version comes ready-built (whether it fits your computer is not confirmed).", "这个版本提供预先构建的安装包（是否适用于你的设备未确认）。"),
    "no_files": ("PyPI lists no files for this version.", "PyPI 上这个版本没有可下载的文件。"),
    "unknown": ("Whether installing runs scripts could not be read today.", "安装时会不会运行脚本，今天没能读到。"),
}


def _scripts_line(i, T, esc):
    if i["status"] == "declared":
        p = ", ".join(esc(x) for x in i["phases"])
        return T(f"The package declares scripts that run when it is installed ({p}).", f"这个包声明了安装时运行的脚本（{p}）。")
    w = SCRIPT_WORDS.get(i["status"])
    return T(*w) if w else ""


SHOWN = 4


def card_html(facts_, T, esc):
    """The 'before you install' card of a server page: one group per way to install, each line a public fact."""
    if not facts_:
        return ""
    groups = []
    for f in facts_:
        lines = [_secrets_line(f["secrets"], T, esc), _startup_line(f.get("startup"), T, esc)]
        if f.get("vulnerabilities"):
            lines.append(_osv_line(f["vulnerabilities"], T, esc))
        if f.get("install_scripts"):
            lines.append(_scripts_line(f["install_scripts"], T, esc))
        lis = "".join(f"<li>{x}</li>" for x in lines if x)
        groups.append(f"<h4>{_way(f['via'], T, esc)}</h4><ul>{lis}</ul>")
    more = len(groups) - SHOWN  # every way stays on the page; past the first few they fold away
    body = "".join(groups[:SHOWN]) + (f'<details><summary>{T(f"{more} more ways to install", f"另外 {more} 种安装方式")}</summary>{"".join(groups[SHOWN:])}</details>' if more > 0 else "")
    return (f'<div class="card before"><h3>{T("Before you install", "装之前要知道")}</h3>{body}'
            f'<p class="muted">{T("Public declarations and public records, read daily. They are not part of the score.", "以上都来自公开声明和公开记录，每天读取一次，不计入透明度分。")}</p></div>')


if __name__ == "__main__":
    if sys.argv[1:2] == ["osv"]:
        o = refresh(json.load(open(sys.argv[2])), sys.argv[3])
        n = sum(1 for v in o["versions"].values() if v["ids"])
        print(f"OSV: {len(o['versions'])} package versions read, {n} with records, {len(o['details'])} records")
