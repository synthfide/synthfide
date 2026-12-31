"""What installing an MCP server asks of you, from public facts only, for each way to install it: the required keys the
Registry entry declares, how many public vulnerability records (OSV) exist for the exact package version, and whether
that npm version declares install scripts. None of it changes a transparency score, a tier or any ranking.

  python before_install.py osv REGISTRY.json OSV.json    # count the OSV records of every declared npm/PyPI version

Only names and counts leave this module: never an input's value or default, never an address, never advisory text.
"""

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

import tool_list as TL
import uptime as UP

OSV = "https://api.osv.dev/v1"
UA = {"User-Agent": "synthfide-mcp-score/1 (+https://synthfide.com/mcp/)", "Content-Type": "application/json"}
NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]{0,63}$")
ECOSYSTEM = {"npm": "npm", "pypi": "PyPI"}


# ------------------------------------------------------------------ 1. keys you must provide
def _required_key(d):
    """The name of a declared environment variable or header that is secret, required and left to you (no value, no
    default), or None. Only a real true counts as true."""
    if (
        isinstance(d, dict)
        and d.get("isSecret") is True
        and d.get("isRequired") is True
        and "value" not in d
        and "default" not in d
        and isinstance(d.get("name"), str)
        and NAME.fullmatch(d["name"])
    ):
        return d["name"]
    return None


def _items(x):
    return x if isinstance(x, list) else ([] if x is None else [None])  # a non-list is one unreadable item


def secrets_of(raw, kind):
    """{"keys": [{name, where}], "other": bool}. other: the entry declares something else to set (arguments, optional or
    unreadable inputs, address variables), which the page points to the server's own instructions for."""
    keys, other = [], False
    groups = []
    if kind == "package":
        t = raw.get("transport")
        groups = [
            ("env", raw.get("environmentVariables")),
            ("header", t.get("headers") if isinstance(t, dict) else None),
        ]
        other = (
            bool(raw.get("runtimeArguments") or raw.get("packageArguments"))
            or (t is not None and not isinstance(t, dict))
            or bool(isinstance(t, dict) and t.get("variables"))
        )
    else:
        groups = [("header", raw.get("headers"))]
        other = bool(raw.get("variables"))
    for where, xs in groups:
        for d in _items(xs):
            n = _required_key(d)
            if n:
                keys.append({"name": n, "where": where})
            else:
                other = True
    return {"keys": sorted(keys, key=lambda k: (k["where"], k["name"])), "other": other}


def ways(server):
    """[(via, kind, raw)]: every way to install a server, in the entry's order. Remote addresses are never kept."""
    out = []
    lst = lambda x: x if isinstance(x, list) else []  # noqa: E731
    for p in lst(server.get("packages")):
        if isinstance(p, dict) and isinstance(p.get("identifier"), str):
            t = p.get("registryType") if isinstance(p.get("registryType"), str) else "?"
            v = p.get("version") if isinstance(p.get("version"), str) and p["version"] else None
            out.append(({"type": t, "id": p["identifier"], "version": v}, "package", p))
    for r in lst(server.get("remotes")):
        if isinstance(r, dict):
            out.append(({"type": "remote"}, "remote", r))
    return out


# ------------------------------------------------------------------ 2. OSV record count for an exact version
def _post(url, body, opener):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=UA, method="POST")
    with opener(req, timeout=60) as r:
        return json.loads(r.read())


def _readable(r):
    """An OSV answer for one query: {} (no records), or vulns as a list of records each with an id, and a page token
    that is a string when present. No other field."""
    if (
        not isinstance(r, dict)
        or set(r) - {"vulns", "next_page_token"}
        or ("vulns" in r and not isinstance(r["vulns"], list))
    ):
        return False  # anything else (an error, a field we do not know) is no answer
    if "next_page_token" in r and not isinstance(r["next_page_token"], str):
        return False
    return all(isinstance(v, dict) and isinstance(v.get("id"), str) and v["id"] for v in r.get("vulns") or [])


def osv_counts(pkgs, opener=urllib.request.urlopen, batch=1000, pages=20):
    """{(ecosystem, name, version): count} for each exact package version whose every page of records was read. A
    version left with pages unread, or whose batch failed, is left out (its count is not known)."""
    out = {}
    pkgs = sorted(set(pkgs))
    for i in range(0, len(pkgs), batch):
        part = pkgs[i : i + batch]
        ids = {k: set() for k in part}
        todo = {k: None for k in part}
        for _ in range(pages):
            ask = [k for k in part if k in todo]
            if not ask:
                break
            qs = [
                {
                    "package": {"ecosystem": k[0], "name": k[1]},
                    "version": k[2],
                    **({"page_token": todo[k]} if todo[k] else {}),
                }
                for k in ask
            ]
            try:
                res = _post(f"{OSV}/querybatch", {"queries": qs}, opener).get("results")
            except Exception:
                break
            if not isinstance(res, list) or len(res) != len(ask):
                break
            for k, r in zip(ask, res):
                if not _readable(r):
                    todo.pop(k)  # an answer of the wrong shape: count not known
                    continue
                for v in r.get("vulns") or []:
                    ids[k].add(v["id"])
                if r.get("next_page_token"):
                    todo[k] = r["next_page_token"]
                else:
                    todo.pop(k)
                    out[k] = len(ids[k])
    return out


def refresh(registry, path, opener=urllib.request.urlopen, now=None):
    """Counts the OSV records of every npm and PyPI version the Registry declares; writes the file only once done."""
    pkgs = set()
    for e in registry:
        for via, kind, _ in ways(e.get("server") or {}):
            if kind == "package" and via["type"] in ECOSYSTEM and via["version"]:
                pkgs.add((ECOSYSTEM[via["type"]], via["id"], via["version"]))
    counts = osv_counts(pkgs, opener)
    out = {
        "checked_at": now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "versions": {"|".join(k): n for k, n in counts.items()},
    }
    with open(path + ".tmp", "w") as f:
        json.dump(out, f, separators=(",", ":"))
    os.replace(path + ".tmp", path)
    return out


def vulnerabilities(via, osv):
    """{count, checked_at, url} when every record for this exact version was read, else None (nothing is shown)."""
    eco = ECOSYSTEM.get(via["type"])
    if not eco or not via["version"] or not isinstance(osv, dict) or not isinstance(osv.get("versions"), dict):
        return None
    n = osv["versions"].get("|".join((eco, via["id"], via["version"])))
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        return None
    q = urllib.parse.urlencode({"q": via["id"], "ecosystem": eco})
    return {"count": n, "checked_at": str(osv.get("checked_at") or "")[:10], "url": f"https://osv.dev/list?{q}"}


# ------------------------------------------------------------------ 3. npm install scripts
def install_scripts(via, pkg_sig, read=None):
    """npm only: "declared" (with the phases it names) or "none_declared", from that version's metadata; else None.
    A declaration, not a promise about what runs: npm may also build native code on its own."""
    if via["type"] != "npm" or not via["version"]:
        return None
    s = (pkg_sig or {}).get("install_scripts")
    if not isinstance(s, dict) or not isinstance(s.get("phases"), list):
        return None
    phases = [p for p in s["phases"] if p in ("preinstall", "install", "postinstall")]
    out = {"status": "declared", "phases": phases} if phases or s.get("marked") is True else {"status": "none_declared"}
    if isinstance(read, str) and read:
        out["checked_at"] = read[:10]  # the day the package's details were read
    return out


# ------------------------------------------------------------------ the facts for one server
def facts(entry, sig, osv, tools=None, uptime=None, today=None):
    """[{via, secrets?, vulnerabilities?, install_scripts?, uptime?, tools?}] for each way to install. tools: TOOLS.json
    (tool_list.py) and uptime: the daily address checks (uptime.py), for remote ways only. Each fact is read on its own: one
    that cannot be read is left out, and the others stay."""
    s = entry.get("server") if isinstance(entry.get("server"), dict) else {}
    sig = sig if isinstance(sig, dict) else {}
    pkg_sigs = {}
    for p in sig.get("packages") if isinstance(sig.get("packages"), list) else []:
        k = (p.get("type"), p.get("identifier"), p.get("version")) if isinstance(p, dict) else None
        if k and all(isinstance(x, str) for x in k):
            pkg_sigs[k] = p
    read = sig.get("checked_at")
    try:
        all_ways = ways(s)
    except Exception:
        all_ways = []
    out = []
    for via, kind, raw in all_ways:
        f = {"via": via}
        for key, fn in (
            ("secrets", lambda: secrets_of(raw, kind)),
            ("vulnerabilities", lambda: vulnerabilities(via, osv) if kind == "package" else None),
            (
                "install_scripts",
                lambda: (
                    install_scripts(via, pkg_sigs.get((via["type"], via["id"], via["version"])), read)
                    if kind == "package"
                    else None
                ),
            ),
            ("uptime", lambda: UP.fact(raw, uptime, s.get("name"), today) if kind == "remote" else None),
            ("tools", lambda: TL.fact(raw, tools, s.get("name")) if kind == "remote" else None),
        ):
            try:
                v = fn()
            except Exception:
                v = None
            if v is not None:
                f[key] = v
        out.append(f)
    return out


# ------------------------------------------------------------------ the server page card
WHERE = {"env": ("set when you install it", "安装时填写"), "header": ("sent when connecting", "连接时填写")}


def _way(via, T, esc):
    if via["type"] == "remote":
        return T("Connect using a network address", "通过网络地址连接")
    label = {"npm": "npm", "pypi": "PyPI", "oci": "Docker"}.get(via["type"], esc(via["type"]))
    v = f"@{esc(via['version'])}" if via.get("version") else ""
    return T(f"Install with {label}: {esc(via['id'])}{v}", f"用 {label} 安装：{esc(via['id'])}{v}")


def _secrets_lines(s, T, esc):
    out = []
    if s["keys"]:
        en = ", ".join(f"{esc(k['name'])} ({WHERE[k['where']][0]})" for k in s["keys"])
        zh = "、".join(f"{esc(k['name'])}（{WHERE[k['where']][1]}）" for k in s["keys"])
        out.append(T(f"Keys you must fill in: {en}.", f"需要你填写的密钥：{zh}。"))
    if s["other"]:
        out.append(T("See the server's instructions for other settings.", "其他设置请查看服务器说明。"))
    return out


def _osv_line(v, T, esc):
    n, day, url = v["count"], esc(v["checked_at"]), esc(v["url"])
    link = f'<a href="{url}" rel="nofollow noopener">{T("see the package on OSV", "查看这个包在 OSV 的公开记录")}</a>'
    return T(
        f"Asked about this exact version on {day}, the public database of security issues OSV returned {n} record{'' if n == 1 else 's'} ({link}).",
        f"{day} 向公开的安全问题记录库 OSV 查询这个版本，返回 {n} 条记录（{link}）。",
    )


def _scripts_line(i, T, esc):
    if i["status"] == "declared":
        return T(
            "This version says it runs its own steps while installing.", "这个版本声明了安装时会运行它自带的步骤。"
        )
    return T(
        "This version does not say it runs its own steps while installing.", "这个版本没有声明安装时运行它自带的步骤。"
    )


KINDS = (
    ("deletes", "may delete or overwrite", "可能删除或覆盖内容"),
    ("writes", "may write", "可能写入"),
    ("writes_not_delete", "may write and say they do not delete", "可能写入，并标注不会删除"),
    ("unmarked", "carry no mark", "没有标注"),
    ("reads", "only read", "标注只读取"),
)
CHANGES = (
    ("added", "added", "新增"),
    ("removed", "removed", "去掉"),
    ("described", "with a changed description", "说明变了"),
    ("inputs", "with a changed input definition", "的输入定义有变化"),
    ("marks", "with changed marks", "标注变了"),
)


def _names(xs, esc, zh, cap=5):
    shown = [esc(x) for x in xs[:cap]]
    more = len(xs) - cap
    if zh:
        return "、".join(shown) + (f" 等 {len(xs)} 个" if more > 0 else "")
    return ", ".join(shown) + (f" and {more} more" if more > 0 else "")


def _tools_lines(t, T, esc):
    if t.get("status") == "auth":
        return [
            T(
                f"When asked for its list of tools on {esc(t.get('checked_at') or '')}, this network address first required the caller to prove who they are.",
                f"{esc(t.get('checked_at') or '')} 向这个网络地址读取工具清单时，它要求先验证身份。",
            )
        ]
    if t.get("status") != "listed":
        return []
    day, n, m = esc(t.get("checked_at") or ""), t["count"], t["marks"]
    parts = [(m[k], en, zh) for k, en, zh in KINDS if m.get(k)]
    head = T(
        f"On {day} this network address listed {n} tool{'' if n == 1 else 's'}.",
        f"这个网络地址 {day} 列出了 {n} 个工具。",
    )
    if n:
        head += T(
            " The server's own marks: " + "; ".join(f"{c} {en}" for c, en, _ in parts) + ".",
            "服务器自己标注：" + "，".join(f"{c} 个{zh}" for c, _, zh in parts) + "。",
        )
    out = [head]
    text = t.get("server_text") or {}
    groups = []
    for k, en, zh in KINDS:
        names = [x["name"] for x in text.get("tools") or [] if x.get("marked") == k]
        if names:
            groups.append(
                f"<li>{T(f'{en.capitalize()}: ' + ', '.join(esc(x) for x in names), f'{zh}：' + '、'.join(esc(x) for x in names))}</li>"
            )
    if t.get("names_not_shown"):
        k = t["names_not_shown"]
        groups.append(
            f"<li>{T(f'{k} more whose names are too long or use other characters (not listed)', f'另有 {k} 个工具的名字太长或含特殊字符，未列出')}</li>"
        )
    if groups:
        note = text.get("note") if isinstance(text.get("note"), dict) else {}
        out.append(
            f"<details><summary>{T('See every tool', '看全部工具')}</summary>"
            f'<p class="muted">{T(esc(note.get("en", "")), esc(note.get("zh", "")))}</p><ul class="tnames">{"".join(groups)}</ul></details>'
        )
    c = t.get("last_change")
    if c:
        a, b = (esc(x or "") for x in c["between"])
        names = text.get("last_change") or {}
        bits = [(k, en, zh) for k, en, zh in CHANGES if (c.get("counts") or {}).get(k)]
        nm = lambda k, zh: (
            f"（{_names(names[k], esc, True)}）"
            if zh and names.get(k)
            else f" ({_names(names[k], esc, False)})"
            if names.get(k)
            else ""
        )  # noqa: E731
        en = "; ".join(
            f"{c['counts'][k]} tool{'' if c['counts'][k] == 1 else 's'} {w}{nm(k, False)}" for k, w, _ in bits
        )
        zh = "；".join(f"{c['counts'][k]} 个工具{w}{nm(k, True)}" for k, _, w in bits)
        same = c.get("same_registry_version")  # absent when this server did not list the address at both reads
        ver = (
            ""
            if same is None
            else T(
                " The version listed in the Registry was the same at both reads.",
                "两次读取时，Registry 里登记的版本号相同。",
            )
            if same
            else T(
                " The version listed in the Registry was different at the two reads.",
                "两次读取时，Registry 里登记的版本号不同。",
            )
        )
        out.append(
            T(
                f"Between the reads of {a} and {b} the tools changed: {en}."
                if en
                else f"Between the reads of {a} and {b} the tools changed.",
                f"{a} 和 {b} 两次读到的工具不一样：{zh}。" if zh else f"{a} 和 {b} 两次读到的工具不一样。",
            )
            + ver
        )
    elif t.get("same_since") and t.get("same_reads"):
        s, k = esc(t["same_since"]), int(t["same_reads"])
        out.append(
            T(
                f"The {k} reads from {s} to {day} all found the same tools and descriptions.",
                f"从 {s} 到 {day} 读了 {k} 次，每次读到的工具和说明都一样。",
            )
        )
    return out


SHOWN = 4


def card_html(facts_, T, esc):
    """The 'before you install' card of a server page: one group per way to install, each line a public fact."""
    groups = []
    for f in facts_ or []:
        lines = _secrets_lines(f["secrets"], T, esc) if f.get("secrets") else []
        if f.get("vulnerabilities"):
            lines.append(_osv_line(f["vulnerabilities"], T, esc))
        if f.get("install_scripts"):
            lines.append(_scripts_line(f["install_scripts"], T, esc))
        if f.get("uptime"):
            lines.append(UP.line(f["uptime"], T, esc))
        if f.get("tools"):
            lines += _tools_lines(f["tools"], T, esc)
        if lines or f["via"]["type"] == "remote":  # a remote way always shows, even with nothing more to say
            lis = "".join(f"<li>{x}</li>" for x in lines)
            groups.append(f"<h4>{_way(f['via'], T, esc)}</h4>" + (f"<ul>{lis}</ul>" if lis else ""))
    if not groups:
        return ""
    more = len(groups) - SHOWN  # every way stays on the page; past the first few they fold away
    body = "".join(groups[:SHOWN]) + (
        f"<details><summary>{T(f'{more} more ways to install', f'另外 {more} 种安装方式')}</summary>{''.join(groups[SHOWN:])}</details>"
        if more > 0
        else ""
    )
    return (
        f'<div class="card before"><h3>{T("Before you install", "装之前要知道")}</h3>{body}'
        + (f'<p class="muted">{T(*UP.NOTE)}</p>' if any(f.get("uptime") for f in facts_) else "")
        + f'<p class="muted">{T("From public declarations, public records and the tool list each server gives anyone who asks. Not part of the score.", "以上来自公开声明、公开记录和服务器对外公布的工具清单，不计入透明度分。")}</p></div>'
    )


if __name__ == "__main__":
    if sys.argv[1:2] == ["osv"]:
        o = refresh(json.load(open(sys.argv[2])), sys.argv[3])
        n = sum(1 for v in o["versions"].values() if v)
        print(f"OSV: {len(o['versions'])} package versions counted in full, {n} with records")
