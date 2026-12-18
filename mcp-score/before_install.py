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


def _fixed(inp):
    """True when the entry sets the value itself (no {placeholder} left): the user does not provide it."""
    v = inp.get("value")
    return isinstance(v, str) and v != "" and not TEMPLATE.search(v)


def _shown(inp, where, var=None):
    """The name a person would recognise, or None (shown as 'a key').
    env and header: their own name. arg: NAME from a NAME={var} value, a long option (--api-key -> api-key), or the
    positional hint. url: the variable's name. A nested variable takes the name of what it fills in, when that is clear."""
    name = inp.get("name") if isinstance(inp.get("name"), str) else None
    if where in ("env", "header", "url"):
        return name
    v = inp.get("value") if isinstance(inp.get("value"), str) else ""
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]{0,63})=\{([^}]+)\}$", v)
    if m and (var is None or m.group(2) == var):
        return m.group(1)
    if var is not None:
        return None  # several variables, or a template with no clear name
    if name and name.startswith("--") and len(name) > 3:
        return name[2:]
    if inp.get("type") == "positional" and isinstance(inp.get("valueHint"), str):
        return inp["valueHint"]
    return None


def _secret_inputs(inp, where):
    """(name, where, required) for each value you are asked to provide that is secret: the input itself, and each
    secret variable nested in it. Values the entry fixes itself are left out."""
    if not isinstance(inp, dict):
        raise Unreadable(where)
    out = []
    vars_ = inp.get("variables")
    if vars_ is not None and not isinstance(vars_, dict):
        raise Unreadable(where)
    used = TEMPLATE.findall(str(inp.get("value") or ""))
    # a secret input counts itself unless each placeholder in its value is a declared variable (counted below)
    if inp.get("isSecret") is True and not _fixed(inp) and not (used and all(u in (vars_ or {}) for u in used)):
        out.append((_shown(inp, where), where, inp.get("isRequired") is True))
    for vname, v in (vars_ or {}).items():
        if not isinstance(v, dict):
            raise Unreadable(where)
        if v.get("isSecret") is True and not _fixed(v) and (not used or vname in used):
            only = len(set(used)) == 1
            out.append((_shown(inp, where, vname if only else "?"), where, v.get("isRequired") is True or inp.get("isRequired") is True))
    return out


def _list(x, where):
    if x is None:
        return []
    if not isinstance(x, list):
        raise Unreadable(where)
    return x


def _clean(items):
    """One entry per (name, where), required if any declaration says so; names that fail the format show as None."""
    seen = {}
    for name, where, req in items:
        n = name if isinstance(name, str) and NAME.match(name) and not name.startswith("-") else None
        k = (n, where)
        seen[k] = seen.get(k, False) or req
    return [{"name": n, "where": w, "required": r} for (n, w), r in sorted(seen.items(), key=lambda x: (x[0][0] or "~", x[0][1]))]


def _vars(holder, where):
    v = holder.get("variables")
    if v is None:
        return []
    if not isinstance(v, dict):
        raise Unreadable(where)
    items = []
    for vname, x in v.items():
        if not isinstance(x, dict):
            raise Unreadable(where)
        items += _secret_inputs({**x, "name": vname, "variables": None}, "url")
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
PORT = re.compile(r"^(?:\[?[0-9a-fA-F.:]*\]?:)?(\d{1,5})(?::\d{1,5})?(?:/(?:tcp|udp))?$")


def _host_port(value):
    """8085 from 127.0.0.1:8085:8085, 8085:8085 or 8085:80/tcp; None when it is not a fixed port."""
    if not isinstance(value, str) or TEMPLATE.search(value):
        return None
    parts = value.split(":")
    if len(parts) == 3:
        hp = parts[1]
    elif len(parts) == 2:
        hp = parts[0]
    else:
        return None
    return int(hp) if hp.isdigit() and 0 < int(hp) < 65536 else None


def startup(raw, via):
    """What the entry's own launch declaration says: the runtime, host ports it publishes, and whether it mounts
    folders of your computer (docker -v/--volume/--mount). Facts from the declaration only, nothing run."""
    hint = raw.get("runtimeHint") if isinstance(raw.get("runtimeHint"), str) and NAME.match(raw.get("runtimeHint") or "") else None
    runtime = hint or {"npm": "npx", "pypi": "uvx", "oci": "docker"}.get(via["type"])
    args = raw.get("runtimeArguments") if isinstance(raw.get("runtimeArguments"), list) else []
    ports, mounts = set(), False
    for i, a in enumerate(args):
        if not isinstance(a, dict):
            continue
        n, v = a.get("name"), a.get("value")
        if a.get("type") == "named" and n in ("-p", "--publish"):
            nxt = v if isinstance(v, str) else (args[i + 1].get("value") if i + 1 < len(args) and isinstance(args[i + 1], dict) and args[i + 1].get("type") == "positional" else None)
            hp = _host_port(nxt)
            if hp:
                ports.add(hp)
        elif a.get("type") == "named" and n in ("-v", "--volume", "--mount"):
            mounts = True
        elif a.get("type") == "positional" and isinstance(v, str):
            m = re.match(r"^(?:-p|--publish)[= ](.+)$", v)
            if m and _host_port(m.group(1)):
                ports.add(_host_port(m.group(1)))
            if re.match(r"^(?:-v|--volume|--mount)[= ]", v):
                mounts = True
    return {"runtime": runtime if runtime and NAME.match(runtime) else None, "ports": sorted(ports), "mounts": mounts}


def ways(server):
    """[(via, kind, package-or-remote)]: every way to install a server, in the entry's order."""
    out = []
    for p in server.get("packages") or []:
        if isinstance(p, dict) and isinstance(p.get("identifier"), str):
            v = p.get("version") if isinstance(p.get("version"), str) else None
            out.append(({"type": p.get("registryType") or "?", "id": p["identifier"], "version": v}, "package", p))
    for r in server.get("remotes") or []:
        if isinstance(r, dict) and isinstance(r.get("url"), str):
            out.append(({"type": "remote", "url": r["url"], "transport": r.get("type")}, "remote", r))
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


def fixed_versions(vuln, ecosystem, name, version):
    """The fixed versions of the ranges that hold this exact version: [] when such a range lists no fix it can be
    sure of, None when no range could be matched with certainty (the record still shows, with its link)."""
    want = _key(version, ecosystem)
    if want is None:
        return None
    found, fixes = False, set()
    for a in vuln.get("affected") or []:
        p = (a or {}).get("package") or {}
        if p.get("ecosystem") != ecosystem or str(p.get("name", "")).lower() != name.lower():
            continue
        if version in (a.get("versions") or []):
            found = True
        for rg in a.get("ranges") or []:
            if (rg or {}).get("type") not in ("SEMVER", "ECOSYSTEM"):
                continue
            lo, ok = None, True
            for ev in (rg.get("events") or []):
                if not isinstance(ev, dict):
                    ok = False
                    break
                if "introduced" in ev:
                    lo = (0,) if ev["introduced"] == "0" else _key(ev["introduced"], ecosystem)
                    if lo is None:
                        ok = False
                        break
                    if ev["introduced"] == "0":
                        lo = "zero"
                elif lo is not None and ("fixed" in ev or "last_affected" in ev):
                    end = ev.get("fixed", ev.get("last_affected"))
                    k = _key(end, ecosystem)
                    if k is None:
                        ok = False
                        break
                    inside = (lo == "zero" or lo <= want) and (want < k if "fixed" in ev else want <= k)
                    if inside:
                        found = True
                        if "fixed" in ev:
                            fixes.add(ev["fixed"])
                    lo = None
            if ok and lo is not None and (lo == "zero" or lo <= want):  # open range: affected from here on, no fix listed
                found = True
    return sorted(fixes) if found else None


def osv_details(ids, cache, opener=urllib.request.urlopen):
    """Fills cache {id: {"modified", "aliases", "affected"}} for each id whose modified time changed."""
    for vid, modified in ids.items():
        c = cache.get(vid)
        if c and c.get("modified") == modified:
            continue
        try:
            v = _get(f"{OSV}/vulns/{vid}", opener)
        except Exception:
            continue  # kept from before if present; else the record shows without its fix versions
        cache[vid] = {"modified": v.get("modified") or modified, "aliases": [a for a in v.get("aliases") or [] if isinstance(a, str)][:10],
                      "withdrawn": v.get("withdrawn") if isinstance(v.get("withdrawn"), str) else None,
                      "affected": [{"package": a.get("package"), "ranges": a.get("ranges")} for a in v.get("affected") or [] if isinstance(a, dict)]}


def refresh(registry, cache_path, opener=urllib.request.urlopen, now=None):
    """Reads the OSV records of every npm and PyPI version the Registry declares; writes the cache file."""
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
    details = cache.get("details", {})
    ids = {}
    for r in res.values():
        ids.update(r["ids"])
    osv_details(ids, details, opener)
    stamp = now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    versions = {"|".join(k): {"ids": sorted(v["ids"]), "complete": v["complete"]} for k, v in res.items()}
    out = {"checked_at": stamp, "versions": versions, "details": {i: details[i] for i in ids if i in details}}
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
    for vid in r["ids"]:
        d = (osv.get("details") or {}).get(vid)
        fixes = fixed_versions(d, eco, via["id"], via["version"]) if d else None
        if d and d.get("withdrawn"):
            continue  # the record's publisher withdrew it
        recs.append({"id": vid, "url": f"https://osv.dev/vulnerability/{urllib.parse.quote(vid)}", "fixed_in": fixes})
    if not r["complete"]:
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
        w = (pkg_sig or {}).get("wheel")
        if w is None:
            return {"status": "unknown"}
        return {"status": "has_wheel"} if w else {"status": "source_only"}
    return None


def facts(entry, sig, osv):
    """[{via, secrets, vulnerabilities?, install_scripts?}] for each way to install the server."""
    s = entry.get("server") or {}
    pkg_sigs = {(p.get("type"), p.get("identifier"), p.get("version")): p for p in (sig or {}).get("packages") or [] if isinstance(p, dict)}
    out = []
    for via, kind, raw in ways(s):
        f = {"via": via, "secrets": secrets_of(raw, kind)}
        if kind == "package":
            f["startup"] = startup(raw, via)
            v = vulnerabilities(via, osv)
            if v:
                f["vulnerabilities"] = v
            i = install_scripts(via, pkg_sigs.get((via["type"], via["id"], via["version"])))
            if i:
                f["install_scripts"] = i
        out.append(f)
    return out


# ------------------------------------------------------------------ the server page card
def _way(via, T, esc):
    if via["type"] == "remote":
        host = urllib.parse.urlsplit(via["url"]).hostname or via["url"]
        return T(f"Connect to {esc(host)}", f"连接远程地址 {esc(host)}")
    label = {"npm": "npm", "pypi": "PyPI", "oci": "Docker"}.get(via["type"], esc(via["type"]))
    v = f'@{esc(via["version"])}' if via.get("version") else ""
    return T(f"Install with {label}: {esc(via['id'])}{v}", f"用 {label} 安装：{esc(via['id'])}{v}")


def _secrets_line(s, T, esc):
    if s["status"] == "unknown":
        return T("This part of the Registry entry could not be read, so the keys it asks for are not confirmed.",
                 "Registry 声明里这部分没能读懂，需要哪些密钥未确认。")
    if s["status"] == "none_declared":
        return T("The Registry entry lists no key for you to provide.", "Registry 声明里没有列出需要你提供的密钥。")
    en = ", ".join(f'{esc(i["name"]) if i["name"] else "a key"} ({"required" if i["required"] else "optional"})' for i in s["items"])
    zh = "、".join(f'{esc(i["name"]) if i["name"] else "一个密钥"}（{"必填" if i["required"] else "可选"}）' for i in s["items"])
    return T(f"Asks you for: {en}.", f"需要你提供：{zh}。")


def _startup_line(st, T, esc):
    if not st or not (st.get("ports") or st.get("mounts")):
        return ""
    en, zh = [], []
    if st.get("ports"):
        p = ", ".join(str(x) for x in st["ports"])
        en.append(f"publishes port {p} on your computer")
        zh.append(f"会占用本机端口 {p}")
    if st.get("mounts"):
        en.append("mounts a folder of your computer")
        zh.append("会挂载你电脑上的文件夹")
    return T(f"Its launch settings say it {' and '.join(en)}.", f"声明的启动参数显示：{'，'.join(zh)}。")


def _fix(r, T, esc):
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
    return T(f"OSV lists {n} record{'' if n == 1 else 's'} for this version ({day}): {recs}{rest}.", f"OSV 里有 {n} 条这个版本的记录（{day}）：{recs}{rest}。")


SCRIPT_WORDS = {
    "marked": ("The package marks an install step; which one is not confirmed.", "这个包标记了安装步骤，具体是哪个阶段未确认。"),
    "none_found": ("No install script is declared in its public information.", "公开信息中未发现安装脚本声明。"),
    "source_only": ("This version comes as source only, so installing may build it on your computer.", "这个版本只提供源码包，安装时可能需要在本机构建。"),
    "has_wheel": ("This version comes ready-built (whether it fits your computer is not confirmed).", "这个版本提供预先构建的安装包（是否适用于你的设备未确认）。"),
}


def _scripts_line(i, T, esc):
    if i["status"] == "declared":
        p = ", ".join(esc(x) for x in i["phases"])
        return T(f"The package declares scripts that run when it is installed ({p}).", f"这个包声明了安装时运行的脚本（{p}）。")
    w = SCRIPT_WORDS.get(i["status"])
    return T(*w) if w else ""


def card_html(facts_, T, esc):
    """The 'before you install' card of a server page: one group per way to install, each line a public fact."""
    if not facts_:
        return ""
    groups = []
    for f in facts_[:6]:
        lines = [_secrets_line(f["secrets"], T, esc), _startup_line(f.get("startup"), T, esc)]
        if f.get("vulnerabilities"):
            lines.append(_osv_line(f["vulnerabilities"], T, esc))
        if f.get("install_scripts"):
            lines.append(_scripts_line(f["install_scripts"], T, esc))
        lis = "".join(f"<li>{x}</li>" for x in lines if x)
        groups.append(f"<h4>{_way(f['via'], T, esc)}</h4><ul>{lis}</ul>")
    return (f'<div class="card before"><h3>{T("Before you install", "装之前要知道")}</h3>{"".join(groups)}'
            f'<p class="muted">{T("Public declarations and public records, read daily. They are not part of the score.", "以上都来自公开声明和公开记录，每天读取一次，不计入透明度分。")}</p></div>')


if __name__ == "__main__":
    if sys.argv[1:2] == ["osv"]:
        o = refresh(json.load(open(sys.argv[2])), sys.argv[3])
        n = sum(1 for v in o["versions"].values() if v["ids"])
        print(f"OSV: {len(o['versions'])} package versions read, {n} with records, {len(o['details'])} records")
