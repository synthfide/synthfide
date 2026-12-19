"""One-click install links for a server page, built only from the server's own official Registry entry.

For one way to install (a network address first, then an npm package, then a PyPI package) it gives:
  cursor  - a Cursor install link (cursor://anysphere.cursor-deeplink/mcp/install?name=...&config=<base64 JSON>)
  vscode  - a VS Code install link (vscode:mcp/install?<URL-encoded JSON>); keys are asked for in VS Code, hidden
  claude  - a Claude Code command to copy, and for a network address the address to add as a Claude connector
Every link opens the app's own confirmation first; nothing installs without the person's click there.

A way is offered only when everything it needs is in the entry and every part passes a strict pattern: no arguments,
no address templates, no setting that is required but not a key. Anything else gets no button (the page keeps the
server's own instructions). Synthfide's own server is offered the same way, from SELF below.
"""
import base64
import json
import re
import urllib.parse

NPM = re.compile(r"^(@[a-z0-9][a-z0-9._~-]*/)?[a-z0-9][a-z0-9._~-]{0,213}$")
PYPI = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9._-]{0,98}[A-Za-z0-9])?$")
VERSION = re.compile(r"^[0-9][0-9A-Za-z.+_-]{0,63}$")  # one exact version, never a range or a tag word like "latest"
KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]{0,63}$")
# a plain https address: no spaces, quotes, braces (address templates), backslashes, backticks, $ or ;
URL = re.compile(r"^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~*+,=:@%/&?-]*)?$")  # no "!": a terminal could read it
TRANSPORT = {"streamable-http": "http", "sse": "sse"}

SELF_URL = "https://mcp.synthfide.com/mcp"
SELF = {"name": "synthfide", "kind": "remote", "transport": "http", "url": SELF_URL, "keys": []}


def _list(x):
    return x if isinstance(x, list) else []


def _keys(decls):
    """The names of required secret keys, or None when anything else is required (or unreadable)."""
    out = []
    if decls is None:
        return out
    if not isinstance(decls, list):
        return None
    for d in decls:
        if not isinstance(d, dict) or not isinstance(d.get("name"), str) or not KEY.fullmatch(d["name"]):
            return None
        if d.get("isRequired") is not True:
            continue  # optional: left out, the server works without it
        if d.get("isSecret") is True and "value" not in d and "default" not in d:
            out.append(d["name"])
        else:
            return None  # a required setting with a fixed or suggested value: follow the server's own instructions
    return sorted(set(out))


def slug(name):
    """A short, safe name for the config entry: com.stripe/mcp -> stripe, io.github.github/github-mcp-server -> github-mcp-server."""
    ns, _, last = name.rpartition("/")
    p = ns.split(".")
    brand = p[2] if ns.startswith("io.github.") and len(p) > 2 else (p[1] if len(p) > 1 else p[0])
    s = brand if re.fullmatch(r"(mcp|server|mcp-server)", last, re.I) and brand else last
    s = re.sub(r"[^a-z0-9-]+", "-", s.lower()).strip("-")[:40]
    return s or "mcp-server"


def _remote(r):
    if not isinstance(r, dict) or r.get("type") not in TRANSPORT or not isinstance(r.get("url"), str):
        return None
    if not URL.fullmatch(r["url"]) or r.get("variables"):
        return None
    keys = _keys(r.get("headers"))
    if keys is None:
        return None
    return {"kind": "remote", "transport": TRANSPORT[r["type"]], "url": r["url"], "keys": keys}


def _package(p):
    if not isinstance(p, dict) or p.get("runtimeArguments") or p.get("packageArguments") or p.get("runtimeHint") not in (None, "npx", "uvx"):
        return None
    t = p.get("transport")
    if not isinstance(t, dict) or t.get("type") != "stdio":
        return None
    rt, ident, ver = p.get("registryType"), p.get("identifier"), p.get("version")
    if not isinstance(ident, str) or not isinstance(ver, str) or not VERSION.fullmatch(ver):
        return None
    if rt == "npm" and NPM.fullmatch(ident):
        cmd, args = "npx", ["-y", f"{ident}@{ver}"]
    elif rt == "pypi" and PYPI.fullmatch(ident):
        cmd, args = "uvx", [f"{ident}=={ver}"]
    else:
        return None
    keys = _keys(p.get("environmentVariables"))
    if keys is None:
        return None
    return {"kind": "package", "command": cmd, "args": args, "keys": keys}


def plan(server):
    """The one way to install that gets buttons, or None. A network address first: nothing runs on the computer."""
    if not isinstance(server, dict) or not isinstance(server.get("name"), str):
        return None
    for fn, xs in ((_remote, server.get("remotes")), (_package, server.get("packages"))):
        for x in _list(xs):
            try:
                w = fn(x)
            except Exception:
                w = None
            if w:
                w["name"] = slug(server["name"])
                return w
    return None


# ------------------------------------------------------------------ the links
def cursor_config(w):
    if w["kind"] == "remote":
        c = {"url": w["url"]}
        if w["keys"]:
            c["headers"] = {k: "" for k in w["keys"]}
        return c
    c = {"command": w["command"], "args": w["args"]}
    if w["keys"]:
        c["env"] = {k: "" for k in w["keys"]}
    return c


def vscode_config(w):
    ids = {k: f"key{i + 1}" for i, k in enumerate(w["keys"])}  # simple ids: two names never meet as one
    if w["kind"] == "remote":
        c = {"name": w["name"], "type": w["transport"], "url": w["url"]}
        if w["keys"]:
            c["headers"] = {k: "${input:" + ids[k] + "}" for k in w["keys"]}
    else:
        c = {"name": w["name"], "type": "stdio", "command": w["command"], "args": w["args"]}
        if w["keys"]:
            c["env"] = {k: "${input:" + ids[k] + "}" for k in w["keys"]}
    if w["keys"]:
        c["inputs"] = [{"type": "promptString", "id": ids[k], "description": k, "password": True} for k in w["keys"]]
    return c


def _json(x):
    return json.dumps(x, separators=(",", ":"), ensure_ascii=True)


def links(w, scope=""):
    """{cursor, vscode, claude_code, connector?} for one way to install. scope: a Claude Code option ("--scope user"
    makes it work in every project, not only the one it was added in)."""
    cur = base64.b64encode(_json(cursor_config(w)).encode()).decode()
    out = {"cursor": "cursor://anysphere.cursor-deeplink/mcp/install?" + urllib.parse.urlencode({"name": w["name"], "config": cur}),
           "vscode": "vscode:mcp/install?" + urllib.parse.quote(_json(vscode_config(w)), safe="")}
    if w["kind"] == "remote":
        hdr = "".join(f' --header "{k}: YOUR_{_upper(k)}"' for k in w["keys"])
        out["claude_code"] = f'claude mcp add{" " + scope if scope else ""} --transport {w["transport"]}{hdr} {w["name"]} "{w["url"]}"'
        if not w["keys"]:
            out["connector"] = w["url"]  # Claude's "Add custom connector" takes the address alone (so do ChatGPT and Grok)
            out["workbuddy"] = json.dumps({"mcpServers": {w["name"]: {"url": w["url"]}}}, indent=2)  # pasted into "Add MCP"
            out["qwen_code"] = f'qwen mcp add --transport {w["transport"]} {w["name"]} "{w["url"]}"'  # user scope by default
            if w["transport"] == "http":
                out["kimi"] = True  # Kimi Code takes an address alone as the newer kind; the older kind needs one more choice
    else:
        env = "".join(f" --env {k}=YOUR_{_upper(k)}" for k in w["keys"])
        out["claude_code"] = f"claude mcp add{env} {w['name']} -- {w['command']} {' '.join(w['args'])}"
    return out


def _upper(k):
    return re.sub(r"[^A-Z0-9]+", "_", k.upper()).strip("_") or "KEY"


def install(server):
    """{way, links, keys} for the server page and its JSON, or None when no way can be offered in one click."""
    w = plan(server)
    if not w:
        return None
    return {"kind": w["kind"], "keys": w["keys"], "links": links(w)}


SELF_LINKS = links(SELF, "--scope user")  # Synthfide should answer in every project
SELF_INSTALL = {"kind": "remote", "keys": [], "links": SELF_LINKS}


# ------------------------------------------------------------------ the server page card
def _claude_html(L, keys, T, esc, pre):
    """The Claude part: the connector address (network address, no key) and the Claude Code command, each with Copy."""
    out = ""
    if L.get("connector"):
        out += (f'<p>{T("Claude app or claude.ai: open Connectors, choose “Add custom connector” and paste this address.", "Claude 桌面版或网页版：打开“连接器”，选“添加自定义连接器”，粘贴这个地址。")}</p>'
                f'<div class="cmd"><code id="{pre}-url">{esc(L["connector"])}</code><button class="copy" type="button" data-copy="{pre}-url">{T("Copy", "复制")}</button></div>'
                f'<p><a href="https://claude.ai/customize/connectors" rel="noopener" target="_blank">{T("Open Claude connectors", "打开 Claude 连接器")} ↗</a></p>')
    out += (f'<p>{T("Claude Code: paste this into your terminal.", "Claude Code：把这一行粘贴到终端运行。")}{"" if not keys else " " + T("Replace YOUR_… with your key first.", "先把 YOUR_… 换成你的密钥。")}</p>'
            f'<div class="cmd"><code id="{pre}-cc">{esc(L["claude_code"])}</code><button class="copy" type="button" data-copy="{pre}-cc">{T("Copy", "复制")}</button></div>')
    return out


def more_steps(L, own):
    """[(app, link, en, zh)] for the apps that add a server by its address, as their own help pages describe; none has
    an install link. own: Synthfide itself, which needs no sign-in; another server may ask for one."""
    if own:
        auth = ("choose “No authentication”", "认证方式选“No authentication”")
    else:
        auth = ("choose the sign-in the server's own instructions name (“No authentication” if none, “OAuth” if it asks you to sign in)",
                "认证方式按这个服务器自己的说明选（不用登录选“No authentication”，要登录选“OAuth”）")
    out = [("ChatGPT", "https://chatgpt.com/plugins",
            f"open Plugins, tap “+”, choose “Add custom MCP server”, type a name ({'synthfide' if own else 'the server’s short name'}), paste the address, {auth[0]}. "
            "Read the notice it shows; if you trust who runs the server, tick “I understand and want to continue”, tap “Create as a plugin”, then install the new plugin.",
            f"打开“插件”，点“+”，选“Add custom MCP server”，填一个名字（{'synthfide' if own else '服务器的简称'}），粘贴地址，{auth[1]}。"
            "阅读它显示的提示，确认信任这个服务器的提供方后，勾选“I understand and want to continue”，点“Create as a plugin”，再安装这个新插件。"),
           ("Grok", "https://grok.com/connectors", "open Connectors, tap “New Connector”, choose “Custom” and paste the address.",
            "打开“连接器”，点“New Connector”，选“Custom”，粘贴地址。")]
    if L.get("kimi"):
        out.append(("Kimi Code", None, "type /mcp-config, choose to add a server and paste the address.", "输入 /mcp-config，选择添加，粘贴地址。"))
    return out


def _more_html(L, T, esc, pre, own=False):
    """ChatGPT, Grok, Kimi Code, WorkBuddy and Qwen Code: copy the address (or the block, or the line), then paste it."""
    if not L.get("connector"):
        return ""
    out = (f'<div class="cmd"><code id="{pre}-addr">{esc(L["connector"])}</code><button class="copy" type="button" data-copy="{pre}-addr">{T("Copy", "复制")}</button></div><ul>')
    for app, url, en, zh in more_steps(L, own):
        a = f'<a href="{url}" rel="noopener" target="_blank">{app} ↗</a>' if url else f"<b>{app}</b>"
        out += f'<li>{a}{T(": " + en, "：" + zh)}</li>'
    out += (f'</ul><p>{T(*WB_STEP)}</p>'
            f'<div class="cmd"><code id="{pre}-wb">{esc(L["workbuddy"])}</code><button class="copy" type="button" data-copy="{pre}-wb">{T("Copy", "复制")}</button></div>'
            f'<p>{T(*QW_STEP)}</p>'
            f'<div class="cmd"><code id="{pre}-qw">{esc(L["qwen_code"])}</code><button class="copy" type="button" data-copy="{pre}-qw">{T("Copy", "复制")}</button></div>')
    return out


WB_STEP = ("WorkBuddy (desktop app): open “Experts · Skills · Connectors”, choose “Custom connector”, then “Add MCP”, and paste this in place of what is there. "
           "Check the name and address; if you trust who runs the server, save and tap “Trust”.",
           "WorkBuddy（电脑版）：打开“专家 · 技能 · 连接器”，点“自定义连接器”，再点“添加 MCP”，用下面这段替换编辑框里的内容。"
           "核对名字和地址，确认信任这个服务器的提供方后，保存并点“信任”。")
QW_STEP = ("Qwen Code: paste this into your terminal (on Windows, use PowerShell). It is added for all your projects; one already added under the same name is replaced.",
           "Qwen Code（通义千问）：把这一行粘贴到终端运行（Windows 请用 PowerShell）。添加后在你所有项目里都能用；已有同名的会被替换。")


def more_summary(L):
    """The fold's title names only the apps it lists."""
    k = L.get("kimi")
    return ("More apps: ChatGPT, Grok, WorkBuddy, Qwen" + (", Kimi" if k else ""), "更多应用：ChatGPT、Grok、WorkBuddy、通义千问" + ("、Kimi" if k else ""))


def _self_buttons(T, esc, gated):
    """Synthfide for Cursor and VS Code. gated: hidden until the same app's button for the server is clicked (mcp.js)."""
    h = " hidden" if gated else ""
    return (f'<a class="btn p" data-app="cursor" href="{esc(SELF_LINKS["cursor"])}"{h}>{T("Add Synthfide to Cursor", "把 Synthfide 装进 Cursor")}</a>'
            f'<a class="btn p" data-app="vscode" href="{esc(SELF_LINKS["vscode"])}"{h}>{T("Add Synthfide to VS Code", "把 Synthfide 装进 VS Code")}</a>')


ALSO = ("add Synthfide too, so your AI can check MCP servers before installing them.", "把 Synthfide 也装上，以后安装 MCP 服务器前，你的 AI 可以先查一查。")


def card_html(inst, T, esc, is_self=False, title=None, own_url=None, name=""):
    """'Install' card of a page. With a way to install: one button per app, then Synthfide for the same app (mcp.js),
    so the next install is checked too. Without one: the server's own instructions, and Synthfide in one click."""
    head = f'<div class="card install" id="install"><h3>{title or (T("Install in one click", "一键安装") if inst else T("Install", "安装"))}</h3>'
    if is_self and not inst:
        return card_html(SELF_INSTALL, T, esc, True, title)
    if not inst:
        label = {"source": ("Open its source page", "打开它的源码页"), "website": ("Open its website", "打开它的官网"),
                 "listing": ("Open its directory listing", "打开收录它的目录页")}
        if own_url:
            u, kind = own_url
            go = f'<a href="{esc(u)}" rel="nofollow noopener">{T(*label[kind])} ↗</a>'
        else:
            q = urllib.parse.quote_plus(f"{name} MCP server install")
            go = f'<a href="https://duckduckgo.com/?q={esc(q)}" rel="nofollow noopener">{T("Search for its install instructions", "搜索它的安装说明")} ↗</a>'
        own = f'<p>{T("This server needs a few settings of its own, so it is set up by hand. Start here:", "这个服务器需要填几项它自己的设置，要手动安装。从这里开始：")} {go}</p>'
        return (head + own + f'<p><b>{T("Before you install it:", "装它之前：")}</b> {T(*ALSO)}</p>'
                f'<div class="apps">{_self_buttons(T, esc, False)}</div>'
                f'<details class="claude"><summary>{T("Add Synthfide to Claude", "把 Synthfide 装进 Claude")}</summary>{_claude_html(SELF_LINKS, [], T, esc, "self")}</details>'
                f'<details class="claude"><summary>{T(*more_summary(SELF_LINKS))}</summary>{_more_html(SELF_LINKS, T, esc, "selfm", own=True)}</details></div>')
    L, keys = inst["links"], inst["keys"]
    keyline = ""
    if keys:
        ks = ", ".join(esc(k) for k in keys)
        keyline = f'<p class="muted">{T(f"You will need: {ks}. Cursor: fill it in after adding. VS Code asks for it and keeps it hidden.", f"需要准备：{ks}。Cursor 添加后再填写；VS Code 会弹框让你输入，并隐藏保存。")}</p>'
    claude = _claude_html(L, keys, T, esc, "ins")
    if not is_self:
        claude += f'<p><b>{T("One more step:", "再加一步：")}</b> {T(*ALSO)}</p>' + _claude_html(SELF_LINKS, [], T, esc, "self")
    more = _more_html(L, T, esc, "insm", own=is_self)
    if more and not is_self:
        more += f'<p><b>{T("One more step:", "再加一步：")}</b> {T(*ALSO)}</p>' + _more_html(SELF_LINKS, T, esc, "selfm", own=True)
    more = f'<details class="claude"><summary>{T(*more_summary(L))}</summary>{more}</details>' if more else ""
    step2 = "" if is_self else (f'<div class="also" hidden><p><b>{T("One more click:", "再点一下：")}</b> {T(*ALSO)}</p>{_self_buttons(T, esc, True)}</div>')
    return (head + f'<p class="muted">{T("Cursor and VS Code show what will be added and ask you to confirm.", "Cursor 和 VS Code 会先显示要添加的内容，由你确认。")}</p>'
            f'<div class="apps"><a class="btn p" data-app="cursor" href="{esc(L["cursor"])}">{T("Add to Cursor", "装进 Cursor")}</a>'
            f'<a class="btn p" data-app="vscode" href="{esc(L["vscode"])}">{T("Add to VS Code", "装进 VS Code")}</a></div>{keyline}'
            f'<details class="claude"><summary>{T("Add to Claude", "装进 Claude")}</summary>{claude}</details>{more}{step2}</div>')
