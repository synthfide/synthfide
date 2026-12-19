"""The tools a remote MCP server lists, the marks it puts on them (only reads, may write, may delete), and whether the
list or a tool's description changed between two complete reads. Only tools/list is ever sent: no tool is called, no
package is run, nothing is sent but the request itself (no credentials, no cookies).

  python tool_list.py read REGISTRY.json TOOLS.json [--budget-minutes N] [--day YYYY-MM-DD]

Which addresses: a streamable-http address of a Registry entry whose name is a domain namespace (com.example/...) and
whose host is that domain or under it. The Registry admits a domain namespace only after its publisher proved control
of the domain, so every address read is one the domain's owner listed in the Registry. The address must also be https
on port 443 with one of a few fixed paths (PATH: "/mcp", "/api/mcp", "/api/v1/mcp", "/" and the like), so no part of
it but the host can carry anything chosen per caller; and declare no required header.

How: public addresses only (scan.py's rule), no redirects, at most MAX_BODY bytes an answer, MAX_PAGES pages,
MAX_TOOLS tools; a timer ends any request at EXCHANGE_S seconds and an address at ADDRESS_S, whatever it is waiting
for. One request at a time per host; at most HOST_REQUESTS requests per host and DOMAIN_REQUESTS per owner domain in a
run. A 429 at any step ends the host until the time its Retry-After names (a day when it names none).

A list counts only when every page was read (a list of several pages is read twice and must come back the same), every
tool is a well-formed definition with a name of its own and an input schema valid under its JSON Schema version, and
no answer says it is meant for one caller only (cacheScope "private"; under 2026-07-28 every page must say "public").
Anything else is no reading. After a request for credentials, a refusal or a private answer nothing is shown until a
public list is read again.

What leaves this module: counts, dates, the server's own true/false marks, short hashes, the Registry versions, and
tool names that pass NAME, kept apart under server_text as text the server wrote. Never an address, never a description.
"""
import email.utils
import hashlib
import http.client
import itertools
import json
import os
import re
import socket as _socket
import ssl as _ssl
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import scan as M
import score as _S  # noqa: F401  puts agents/ on the path for reach
import reach as R

MODERN, LEGACY = "2026-07-28", ("2025-11-25", "2025-06-18", "2025-03-26")
# Versions a server may answer initialize with over this transport. 2024-11-05 servers that take a plain POST list
# tools in the same shape; the older HTTP+SSE transport itself is never used.
AGREED = LEGACY + ("2024-11-05",)
CLIENT = {"name": "synthfide-tool-check", "version": "1.0.0"}
UA = "synthfide-tool-check/1 (+https://synthfide.com/mcp/)"
MAX_BODY, MAX_PAGES, MAX_TOOLS = 1_000_000, 20, 2000
TIMEOUT, EXCHANGE_S, ADDRESS_S = 15, 30, 90  # one socket wait, one whole request and answer, one whole address
DOMAIN_REQUESTS = HOST_REQUESTS = 300  # HTTP requests per owner domain, and per host, in one run; the rest wait
PATH = re.compile(r"(/api)?(/v[1-9])?/mcp/?|/?")  # fixed paths only: nothing in them can be chosen per caller
NAME = re.compile(r"^[A-Za-z0-9_.\-/]{1,128}$")
MAX_NAME = 128  # a longer name is kept only as a hash
MODERN_CODES = {-32020, -32021, -32022, -32601}  # errors only a 2026-07-28 server sends for these requests


# ------------------------------------------------------------------ which addresses are read
def key_of(url):
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def owner_domain(name):
    """The domain a Registry name's namespace proves control of (com.example.mcp/x -> mcp.example.com), or None for
    namespaces that prove none (io.github.*)."""
    if not isinstance(name, str) or "/" not in name:
        return None
    ns = name.split("/", 1)[0].lower()
    if ns.startswith("io.github.") or "." not in ns or not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", ns):
        return None
    return ".".join(reversed(ns.split(".")))


def readable(remote, name):
    """The address to read for a remote way to install of entry `name`, or None."""
    if not isinstance(remote, dict) or remote.get("type") != "streamable-http" or not isinstance(remote.get("url"), str):
        return None
    u, dom = remote["url"], owner_domain(name)
    if not dom or "{" in u or "}" in u or len(u) > 2048 or re.search(r"[\x00-\x20\x7f]", u):
        return None
    try:
        p = urllib.parse.urlsplit(u)
        if p.scheme != "https" or not p.hostname or p.port not in (None, 443) or p.username or p.password:
            return None
    except ValueError:
        return None
    h = p.hostname.lower().rstrip(".")
    if h != dom and not h.endswith("." + dom):
        return None  # only an address on the domain the publisher proved it controls
    if p.query or p.fragment or not PATH.fullmatch(p.path) or R.unsafe_reason(u) is not None:
        return None
    hs = remote.get("headers")
    if hs is not None and not isinstance(hs, list):
        return None
    if any(not isinstance(x, dict) or x.get("isRequired") is True for x in hs or []):
        return None
    return u


def targets(registry):
    """{key: {"url", "host", "domain", "names": {entry name: Registry version}}} for every readable address; an address
    shared by several entries is read once and each entry keeps its own version. domain: the shortest owner domain."""
    out = {}
    for e in registry:
        s = (e or {}).get("server") or {}
        if not isinstance(s.get("name"), str):
            continue
        for r in s.get("remotes") if isinstance(s.get("remotes"), list) else []:
            u = readable(r, s["name"])
            if u:
                dom = owner_domain(s["name"])
                t = out.setdefault(key_of(u), {"url": u, "host": urllib.parse.urlsplit(u).hostname.lower().rstrip("."), "domain": dom, "names": {}})
                t["names"][s["name"]] = s.get("version") if isinstance(s.get("version"), str) else None
                if len(dom) < len(t["domain"]):
                    t["domain"] = dom
    return out


# ------------------------------------------------------------------ one HTTP exchange
class Answer:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, {k.lower(): v for k, v in (headers or {}).items()}, body


class _Cut:
    """Mixin: kill() shuts the connection's socket from another thread, so whatever the connection is waiting for (the
    TLS handshake, the status line, a header, a chunk size, the body) ends at once."""
    _raw, _killed = None, False

    def kill(self):
        self._killed = True
        s = self._raw or getattr(self, "sock", None)
        for f in (lambda: s.shutdown(_socket.SHUT_RDWR), lambda: s.close()):
            try:
                f()
            except Exception:
                pass


class _Conn(_Cut, http.client.HTTPSConnection):
    """scan.py's rule (resolve once, refuse any non-public address, connect to exactly the address checked; TLS still
    verifies the host name), with the raw socket kept so kill() reaches it from the first byte."""

    def connect(self):
        infos = _socket.getaddrinfo(self.host, self.port or 443, proto=_socket.IPPROTO_TCP)
        good = [i for i in infos if M._global_ip(i[4][0]) or os.environ.get("SYNTHFIDE_PROXY_RESOLVES") == "1"]  # as scan.py
        if not infos or len(good) != len(infos):
            raise OSError("refused non-public address")
        fam, _, _, _, addr = good[0]
        self._raw = _socket.socket(fam, _socket.SOCK_STREAM)
        if self._killed:
            raise OSError("out of time")
        self._raw.settimeout(TIMEOUT)
        self._raw.connect(addr)
        self.sock = self._context.wrap_socket(self._raw, server_hostname=self.host)


def _connect(host):
    return _Conn(host, 443, timeout=TIMEOUT, context=_ssl.create_default_context())


def _chunks(r, deadline):
    """The answer's bytes as they arrive (read1: each read returns after one network read), at most MAX_BODY."""
    n = 0
    read = getattr(r, "read1", None) or r.read
    while True:
        if time.time() > deadline:
            raise TimeoutError
        b = read(65536)
        if not b:
            return
        n += len(b)
        if n > MAX_BODY:
            raise ValueError("too large")
        yield b


def sse(chunks, want_id):
    """The JSON-RPC response with id want_id from an event stream, read only as far as that response (servers may keep
    the stream open). Events with no data (a stream's opening event) and messages for other ids are skipped."""
    buf, data = b"", []
    for c in chunks:
        buf += c
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            line = line.rstrip(b"\r")
            if line == b"":
                joined, data = b"\n".join(data), []
                if not joined.strip():
                    continue
                try:
                    msg = json.loads(joined)
                except ValueError:
                    return None
                if isinstance(msg, dict) and _same_id(msg.get("id"), want_id) and ("result" in msg or "error" in msg):
                    return msg
            elif line.startswith(b"data:"):
                v = line[5:]
                data.append(v[1:] if v.startswith(b" ") else v)
    return None


def _same_id(got, want):
    return type(got) is int and type(want) is int and got == want


def post(url, headers, body, method="POST", deadline=None, connect=_connect):
    """One request, no redirects (a 3xx is just an answer), public address only. A timer shuts the socket at `deadline`
    (EXCHANGE_S at most), whatever the request is waiting for. Answer, or None when no whole answer came in time."""
    h = dict(headers, **{"User-Agent": UA})
    if method == "POST":
        h.setdefault("Content-Type", "application/json")
        h.setdefault("Accept", "application/json, text/event-stream")
    want = None
    if body:
        try:
            want = json.loads(body).get("id")
        except (ValueError, AttributeError):
            pass
    deadline = min(deadline or float("inf"), time.time() + EXCHANGE_S)
    p = urllib.parse.urlsplit(url)
    conn = connect(p.hostname)
    timer = threading.Timer(max(0.0, deadline - time.time()), conn.kill)
    timer.daemon = True
    timer.start()
    try:
        conn.request(method, p.path or "/", body=body if method == "POST" else None, headers=h)
        r = conn.getresponse()
        hd = dict(r.getheaders())
        if (r.headers.get_content_type() or "").lower() == "text/event-stream" and want is not None:
            msg = sse(_chunks(r, deadline), want)
            return Answer(r.status, hd, json.dumps(msg).encode() if msg is not None else None)
        return Answer(r.status, hd, b"".join(_chunks(r, deadline)))
    except Exception:
        return None
    finally:
        timer.cancel()
        conn.kill()


# ------------------------------------------------------------------ the protocol
class Stop(Exception):
    """A reading ends here with this status (busy, auth, refused, private, unreadable, incomplete, budget, late)."""

    def __init__(self, status, until=None):
        super().__init__(status)
        self.status, self.until = status, until


def _json(a):
    if a is None or a.body is None:
        return None
    try:
        v = json.loads(a.body)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None
    return v if isinstance(v, dict) else None


def now_ts(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if t is None else t))


def retry_until(v, now=None):
    """The UTC time a Retry-After header asks us to wait until (a number of seconds or an HTTP date); a day from now
    when it says neither. Never cut short."""
    now = time.time() if now is None else now
    try:
        if isinstance(v, str) and v.strip().isdigit():
            t = now + int(v.strip())
        else:
            t = email.utils.parsedate_to_datetime(v).timestamp()
    except Exception:
        t = now + 86400
    try:
        return now_ts(max(t, now))
    except (OverflowError, OSError, ValueError):
        return "9999-12-31T23:59:59Z"


def _refuse(a):
    """Answers that end the reading at once: no answer, a host asking us to slow down, a request for credentials, a
    refusal."""
    if a is None:
        raise Stop("unreadable")
    if a.status == 429:
        raise Stop("busy", retry_until(a.headers.get("retry-after")))
    if a.status == 401:
        raise Stop("auth")
    if a.status == 403:
        raise Stop("refused")


def _private(m):
    return isinstance(m, dict) and isinstance(m.get("result"), dict) and m["result"].get("cacheScope") == "private"


def _page(a, rid, era):
    """(tools, next cursor or None) from one tools/list answer, or raises Stop."""
    _refuse(a)
    m = _json(a) if a.status == 200 else None
    if _private(m):  # a list meant only for this caller is never kept, whatever the version
        raise Stop("private")
    if not m or m.get("jsonrpc") != "2.0" or not _same_id(m.get("id"), rid) or "error" in m or not isinstance(m.get("result"), dict):
        raise Stop("unreadable")
    res = m["result"]
    if era == "modern":
        if res.get("resultType") != "complete" or res.get("cacheScope") != "public":
            raise Stop("unreadable")
        if "ttlMs" in res and type(res["ttlMs"]) is not int:  # whole milliseconds, never null
            raise Stop("unreadable")
    elif res.get("resultType", "complete") != "complete":
        raise Stop("unreadable")
    if not isinstance(res.get("tools"), list):
        raise Stop("unreadable")
    if "nextCursor" in res and res["nextCursor"] is not None and not isinstance(res["nextCursor"], str):
        raise Stop("unreadable")
    return res["tools"], res.get("nextCursor")


def _list_once(send, era, ids, first=None):
    """Every page of tools/list through send(rid, params) -> Answer. ids: the request ids still unused in this exchange
    (first, when given, is the answer to id 1)."""
    tools, cursor, seen = [], None, set()
    for i in range(MAX_PAGES):
        rid = 1 if (i == 0 and first is not None) else next(ids)
        a = first if (i == 0 and first is not None) else send(rid, {} if i == 0 else {"cursor": cursor})
        got, cursor = _page(a, rid, era)
        tools += got
        if len(tools) > MAX_TOOLS:
            raise Stop("incomplete")
        if cursor is None:
            return tools, i + 1
        if cursor in seen:
            raise Stop("incomplete")  # a cursor that comes back would never end
        seen.add(cursor)
    raise Stop("incomplete")


def _list(send, era, first=None, start=2):
    """The whole list. A list of several pages is read a second time from the start: pages carry no promise to be one
    moment's list, so only two identical reads count."""
    ids = itertools.count(start)
    tools, pages = _list_once(send, era, ids, first)
    checked = compact(tools, era)
    if checked is None:
        raise Stop("unreadable")
    if pages > 1:
        again = compact(_list_once(send, era, ids)[0], era)
        if again is None or fingerprint(again) != fingerprint(checked):
            raise Stop("incomplete")
    return tools


def _meta():
    return {"io.modelcontextprotocol/protocolVersion": MODERN, "io.modelcontextprotocol/clientInfo": CLIENT,
            "io.modelcontextprotocol/clientCapabilities": {}}


def read(url, send=post, limit=None, budget=None):
    """{"era": "modern"|"legacy", "tools": [...]} or {"status": ..., "until"?: UTC time}. Every request goes through one
    gate: it must start before the address's own deadline and, when given, take one unit from budget() (False: the
    requests this run allows for the host or the owner domain are used up)."""
    end = time.time() + (limit or ADDRESS_S)

    def gate(u, h, b, method="POST"):
        if time.time() > end:
            raise Stop("late")
        if budget is not None and not budget():
            raise Stop("budget")
        if send is post:
            return post(u, h, b, method, deadline=end)
        return send(u, h, b, method)

    try:
        return _read(url, gate)
    except Stop as s:
        return {"status": "unreadable" if s.status == "late" else s.status, **({"until": s.until} if s.until else {})}


def _read(url, send):
    def modern(rid, params):
        body = {"jsonrpc": "2.0", "id": rid, "method": "tools/list", "params": dict(params, _meta=_meta())}
        return send(url, {"MCP-Protocol-Version": MODERN, "Mcp-Method": "tools/list"}, json.dumps(body).encode())

    a = modern(1, {})
    _refuse(a)
    m = _json(a) if a.status in (200, 400, 404, 405) else None
    if _private(m):  # whatever shape the rest has, a list for this caller only ends the reading here
        raise Stop("private")
    if a.status == 200 and m and isinstance(m.get("result"), dict) and "resultType" in m["result"]:
        return {"era": "modern", "tools": _list(modern, "modern", first=a)}  # only a 2026-07-28 result carries resultType
    if a.status not in (200, 400, 404, 405):
        raise Stop("unreadable")  # a server error or anything else says nothing about the protocol
    if m is not None and "jsonrpc" in m:
        # a JSON-RPC answer must be the answer to this request (id 1; an error may carry null when the server could not
        # read the request) before it may lead anywhere
        if m.get("jsonrpc") != "2.0" or not (_same_id(m.get("id"), 1) or (m.get("id") is None and "error" in m)):
            raise Stop("unreadable")
        err = m.get("error")
        if isinstance(err, dict) and type(err.get("code")) is int and err["code"] in MODERN_CODES:
            # a 2026-07-28 server: go back only to an older version it names, in its own answer to this request
            d = err.get("data")
            sup = d.get("supported") if isinstance(d, dict) else None
            if err["code"] != -32022 or a.status != 400 or not _same_id(m.get("id"), 1) or not isinstance(d, dict) \
                    or d.get("requested") != MODERN or not isinstance(sup, list) or not all(isinstance(v, str) for v in sup):
                raise Stop("unreadable")
            versions = [v for v in LEGACY if v in sup]
            if not versions:
                raise Stop("unreadable")
            return _legacy(url, send, versions[0])
    if a.status != 200 or m is not None:
        return _legacy(url, send, LEGACY[0])  # an earlier server: read it the earlier way, from the handshake
    raise Stop("unreadable")


class _Expired(Exception):
    pass


def _legacy(url, send, version, again=True):
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": version, "capabilities": {}, "clientInfo": CLIENT}}
    a = send(url, {}, json.dumps(init).encode())
    _refuse(a)
    m = _json(a) if a.status == 200 else None
    res = m.get("result") if m and m.get("jsonrpc") == "2.0" and _same_id(m.get("id"), 1) and "error" not in m else None
    info = res.get("serverInfo") if isinstance(res, dict) else None
    if not isinstance(res, dict) or res.get("protocolVersion") not in AGREED or not isinstance(info, dict) \
            or not isinstance(info.get("name"), str) or not isinstance(info.get("version"), str):
        raise Stop("unreadable")
    if not isinstance(res.get("capabilities"), dict) or not isinstance(res["capabilities"].get("tools"), dict):
        raise Stop("unreadable")  # a server that does not offer tools has no list to read
    pv, sid = res["protocolVersion"], a.headers.get("mcp-session-id")
    if sid is not None and not re.fullmatch(r"[\x21-\x7e]{1,256}", sid):
        raise Stop("unreadable")
    h = {"MCP-Protocol-Version": pv, **({"Mcp-Session-Id": sid} if sid else {})}
    state = {"expired": False}

    def in_session(body, method="POST"):
        r = send(url, h, body, method)
        if sid and r is not None and r.status == 404:
            state["expired"] = True  # the session ended under us
            raise _Expired
        return r

    def end_session():
        """End the session we were given; the UTC time to wait until when the host answers 429, else None."""
        try:
            d = send(url, h, b"", "DELETE")
        except Stop:
            return None
        return retry_until(d.headers.get("retry-after")) if d is not None and d.status == 429 else None

    try:
        n = in_session(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode())
        _refuse(n)
        if n.status != 202 or n.body != b"":
            raise Stop("unreadable")  # accepted means 202 with a body read to its end and empty
        tools = _list(lambda rid, p: in_session(json.dumps({"jsonrpc": "2.0", "id": rid, "method": "tools/list", "params": p}).encode()), "legacy")
    except _Expired:
        if again:  # start once more from the handshake, every page again
            return _legacy(url, send, version, again=False)
        raise Stop("unreadable")
    except Stop as s:
        # a session we leave behind is ended too, unless the host asked for a pause, this run's requests for it are
        # used up, or the address is out of time
        if sid and s.status not in ("busy", "budget", "late"):
            until = end_session()
            if until:
                raise Stop("busy", until)
        raise
    result = {"era": "legacy", "tools": tools}
    if sid:
        until = end_session()
        if until:  # the list stands; the host only asks for a pause from now on
            result.update(busy=True, until=until)
    return result


# ------------------------------------------------------------------ well-formed tool definitions
def _header_ok(schema):
    """Every x-mcp-header in an input schema is one the 2026-07-28 protocol allows (a client must drop a tool that has
    another): a token, unique ignoring case, on a string, integer or boolean property reached through properties only."""
    seen = set()

    def walk(node, via_props):
        if isinstance(node, dict):
            if "x-mcp-header" in node:
                v = node["x-mcp-header"]
                if not via_props or not isinstance(v, str) or not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", v) \
                        or v.lower() in seen or node.get("type") not in ("string", "integer", "boolean"):
                    return False
                seen.add(v.lower())
            for k, child in node.items():
                if k == "properties" and isinstance(child, dict) and via_props:
                    if not all(walk(c, True) for c in child.values()):
                        return False
                elif k != "x-mcp-header" and not walk(child, False):
                    return False
        elif isinstance(node, list):
            return all(walk(c, False) for c in node)
        return True

    return walk(schema, True)


_checkers = {}


def _schema_ok(schema):
    """The input schema is a valid schema of the JSON Schema version it names (2020-12 when it names none), checked
    against that version's own meta-schema shipped with the jsonschema package: nothing is fetched, and a $ref is never
    followed. A version the package does not know is no reading."""
    from jsonschema import validators  # only reading lists needs it; pages and the history never do

    cls = validators.validator_for(schema, default=None) if "$schema" in schema else validators.Draft202012Validator
    if cls is None:
        return False
    if cls not in _checkers:
        _checkers[cls] = cls(cls.META_SCHEMA, format_checker=cls.FORMAT_CHECKER)
    return _checkers[cls].is_valid(schema)


def _h(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()[:12]


def ident(t):
    """A kept tool's identity: ["n", its name], or ["h", a hash] for a name longer than MAX_NAME. The kind is part of the
    identity, so a stand-in never equals a real name."""
    return ["n", t["name"]] if "name" in t else ["h", t["long"]]


def compact(tools, era="legacy"):
    """[{name | long, d, s, ro?, de?}] sorted by identity, or None when the list is not one we can stand behind: a tool
    that is not an object, without a name, with an input schema that is not a valid object schema or a description that
    is not text, two tools with one name, text that is not valid Unicode, or (2026-07-28) a tool a client must drop. Only
    marks the server wrote as true or false are kept; an absent mark stays absent (the protocol's defaults are not the
    server's word). A name longer than MAX_NAME is kept only as a hash (long)."""
    try:
        out, names = [], set()
        for t in tools:
            if not isinstance(t, dict) or not isinstance(t.get("name"), str) or not t["name"] or t["name"] in names:
                return None
            sch = t.get("inputSchema")
            if not isinstance(sch, dict) or sch.get("type") != "object" or ("description" in t and not isinstance(t["description"], str)):
                return None
            ann = t.get("annotations")
            if ann is not None and not isinstance(ann, dict):
                return None
            if (era == "modern" and not _header_ok(sch)) or not _schema_ok(sch):
                return None
            names.add(t["name"])
            n = t["name"]
            n.encode("utf-8")  # a lone surrogate is no name
            rec = {"name": n} if len(n) <= MAX_NAME else {"long": hashlib.sha256(n.encode()).hexdigest()[:24]}
            rec.update(d=_h(t.get("description")), s=_h(sch))
            for k, short in (("readOnlyHint", "ro"), ("destructiveHint", "de")):
                if isinstance((ann or {}).get(k), bool):
                    rec[short] = ann[k]
            out.append(rec)
        if len({tuple(ident(r)) for r in out}) != len(out):
            return None
        return sorted(out, key=ident)
    except (UnicodeError, ValueError, RecursionError, TypeError):
        return None  # a lone surrogate or a schema nested beyond reason: no reading


def fingerprint(tools):
    return _h([[ident(t), t["d"], t["s"], t.get("ro"), t.get("de")] for t in tools])[:16]


def kind(t):
    """From the server's own marks only. destructiveHint means something only beside readOnlyHint false.
    reads | deletes (may delete or overwrite) | writes_not_delete | writes | unmarked."""
    if t.get("ro") is True:
        return "reads"
    if t.get("ro") is False:
        return {True: "deletes", False: "writes_not_delete"}.get(t.get("de"), "writes")
    return "unmarked"


def changes(old, new):
    """What differs between two complete lists, each as tool identities: added, removed, described (description),
    inputs (anything in the input schema, its descriptions included), marks."""
    a, b = {tuple(ident(t)): t for t in old}, {tuple(ident(t)): t for t in new}
    both = sorted(set(a) & set(b))
    return {"added": [list(i) for i in sorted(set(b) - set(a))], "removed": [list(i) for i in sorted(set(a) - set(b))],
            "described": [list(i) for i in both if a[i]["d"] != b[i]["d"]],
            "inputs": [list(i) for i in both if a[i]["s"] != b[i]["s"]],
            "marks": [list(i) for i in both if (a[i].get("ro"), a[i].get("de")) != (b[i].get("ro"), b[i].get("de"))]}


KEEP_CHANGES = 20
HIDE = ("auth", "refused", "private")  # answers after which no list is shown until a public list is read again


def relink(e, names, ts):
    """Bring one address's links up to the Registry of this run, whether or not it is read: linked holds, per entry,
    the time its current unbroken run of naming the address began. An entry that stopped naming it loses its link and
    what it was shown (seen), so coming back starts over."""
    e = dict(e or {})
    linked, seen = dict(e.get("linked") or {}), dict(e.get("seen") or {})
    for n in list(linked):
        if n not in names:
            linked.pop(n)
            seen.pop(n, None)
    for n in names:
        linked.setdefault(n, ts)
    e["linked"], e["seen"] = linked, seen
    return e


def merge(prev, got, ts, day, names):
    """The entry for one address after a read that ended at time ts in the run of `day`. names: {entry name: Registry
    version} listing it in this run (relink() has already run).

    A read that is not complete keeps the last complete list as the baseline, with its own time, so a failed read never
    looks like a change: the next complete list is compared with the last complete one. A request for credentials, a
    refusal or a private answer sets hidden; only a complete public list clears it, never an ordinary failure.
    seen: per entry, the time of the first and the number of complete reads of the current list within its link."""
    e = dict(prev or {})
    e["tried_at"] = day
    tools = compact(got["tools"], got.get("era", "legacy")) if "tools" in got else None
    if tools is None:
        st = got.get("status", "unreadable") if "tools" not in got else "unreadable"
        e["status"] = st
        if st in HIDE:
            e["hidden"] = {"why": st, "at": ts}
        return e
    fp, seen = fingerprint(tools), dict(e.get("seen") or {})
    e.pop("status", None)
    e.pop("hidden", None)
    if e.get("fp") and e["fp"] != fp and isinstance(e.get("tools"), list):
        e["changes"] = (list(e.get("changes") or []) + [{"from_at": e.get("at"), "to_at": ts, "from_fp": e["fp"], "to_fp": fp,
                        "versions_from": e.get("versions") or {}, "versions_to": dict(names), **changes(e["tools"], tools)}])[-KEEP_CHANGES:]
    for n in names:
        if n in (e.get("linked") or {}):
            s = seen.get(n)
            seen[n] = [s[0], s[1] + 1] if (s and e.get("fp") == fp) else [ts, 1]
    e.update({"tools": tools, "fp": fp, "at": ts, "era": got["era"], "versions": dict(names), "seen": seen})
    return e


def observed(e):
    """The time of the newest observation that decides what an address shows: a complete list, or an answer that hides."""
    return max(str(e.get("at") or ""), str((e.get("hidden") or {}).get("at") or ""))


def current(e, name):
    """What entry `name` may show for this address: ("listed", entry), ("auth", time), or None. Only what was observed
    while the entry names the address counts, and nothing while it is hidden."""
    if not isinstance(e, dict) or name not in (e.get("linked") or {}):
        return None
    start = str(e["linked"][name])
    hid = e.get("hidden")
    if isinstance(hid, dict):
        return ("auth", hid.get("at")) if hid.get("why") == "auth" and str(hid.get("at") or "") >= start else None
    s = (e.get("seen") or {}).get(name)
    if not isinstance(e.get("tools"), list) or name not in (e.get("versions") or {}) or not s or str(e.get("at") or "") < start:
        return None
    return ("listed", e)


def ledger_marks(latest):
    """{address key: (newest observation time, shown)} from the history ledger's latest snapshot (history.py), the
    record that outlives any cache."""
    out = {}
    for rec in (latest or {}).values():
        for via, b in ((rec or {}).get("before") or {}).items() if isinstance((rec or {}).get("before"), dict) else []:
            if not via.startswith("remote:") or not isinstance(b, dict):
                continue
            t = max(str(b.get("tools_at") or ""), str(b.get("shown_at") or ""))
            k = via[len("remote:"):]
            if t and t > out.get(k, ("", True))[0]:
                out[k] = (t, b.get("shown") is not False)  # shown_at is always the newest of the two
    return out


def against_ledger(servers, latest):
    """servers (TOOLS.json's) without what is older than the ledger's newest observation of the same address: such an
    entry comes from a cache that went back in time, so it keeps nothing but, when the ledger says so, that the address
    is hidden. Every reader of the file goes through this (the run, the pages)."""
    out = dict(servers or {})
    for k, (t, shown) in ledger_marks(latest).items():
        if isinstance(out.get(k), dict) and observed(out[k]) < t:
            out[k] = {} if shown else {"hidden": {"why": "ledger", "at": t}}
    return out


def due(targets_, db, day, hosts=None, now=None):
    """Addresses to read in this run: not tried today, on a host whose wait is over, the longest untried first."""
    hosts, now = hosts or {}, now or now_ts()
    return sorted((k for k in targets_ if (db.get(k) or {}).get("tried_at") != day and hosts.get(targets_[k]["host"], "") <= now),
                  key=lambda k: ((db.get(k) or {}).get("tried_at") or "", k))


def refresh(registry, path, day=None, budget_s=2400, workers=64, send=post, pause=1.0, save_every=60, ledger=None, clock=now_ts):
    """Read the due addresses (one request at a time per host, a short random pause between addresses of one host, at
    most HOST_REQUESTS requests per host and DOMAIN_REQUESTS per owner domain) and write TOOLS.json every save_every
    seconds, from a thread of its own, and at the end. Entries of addresses no longer listed are dropped.

    The file is a cache and may come back older than what was last observed: an entry older than the ledger's newest
    observation of its address (ledger: history.py's latest snapshot) is dropped, keeping only that the address is
    hidden when the ledger says so. A file written in the future is not used at all."""
    import random
    start = clock()
    day = day or start[:10]
    try:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    if not isinstance(old, dict) or str(old.get("checked_at") or "") > start:
        print(f"tool list: {path} is not usable (written {str((old or {}).get('checked_at'))[:20]}); starting afresh", file=sys.stderr)
        old = {}
    db = old.get("servers") if isinstance(old.get("servers"), dict) else {}
    hosts = old.get("hosts") if isinstance(old.get("hosts"), dict) else {}
    hosts = {h: t for h, t in hosts.items() if isinstance(t, str) and t > start}
    tg = targets(registry)
    db = against_ledger({k: v for k, v in db.items() if k in tg and isinstance(v, dict)}, ledger)
    for k in tg:  # links follow this run's Registry for every address, read today or not
        db[k] = relink(db.get(k), tg[k]["names"], start)
    todo = due(tg, db, day, hosts, start)
    by_host = {}
    for k in todo:
        by_host.setdefault(tg[k]["host"], []).append(k)
    stop, lock, done, used, quit_ = time.time() + budget_s, threading.Lock(), [0], {}, threading.Event()

    def save():
        out = {"checked_at": clock(), "servers": db, "hosts": hosts}
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(out, f, separators=(",", ":"), sort_keys=True)
        os.replace(path + ".tmp", path)

    def saver():
        while not quit_.wait(save_every):
            with lock:
                save()

    def budget_of(host, dom):
        def take():
            with lock:
                if used.get(("d", dom), 0) >= DOMAIN_REQUESTS or used.get(("h", host), 0) >= HOST_REQUESTS:
                    return False
                used[("d", dom)] = used.get(("d", dom), 0) + 1
                used[("h", host)] = used.get(("h", host), 0) + 1
                return True
        return take

    def host_run(keys):
        for i, k in enumerate(keys):
            if time.time() > stop:
                return
            if i and pause:
                time.sleep(random.uniform(0, pause))
            got, host = {}, tg[k]["host"]
            try:
                got = read(tg[k]["url"], send, budget=budget_of(host, tg[k]["domain"]))
            except Exception as ex:  # one address never stops the run
                print(f"tool list: {type(ex).__name__}", file=sys.stderr)
                continue
            busy = got.get("status") == "busy" or got.get("busy")
            if busy:  # recorded first: nothing after it can lose the host's request to wait
                with lock:
                    hosts[host] = max(hosts.get(host, ""), got.get("until") or retry_until(None))
            if got.get("status") != "budget":  # out of requests for this run: the address keeps its turn
                try:
                    with lock:
                        db[k] = merge(db.get(k), got, clock(), day, tg[k]["names"])
                        done[0] += 1
                except Exception as ex:
                    print(f"tool list: {type(ex).__name__}", file=sys.stderr)
            if busy or got.get("status") == "budget":
                return  # the host asked us to slow down, or its requests are used up: nothing more from it

    t = threading.Thread(target=saver, daemon=True)
    t.start()
    try:
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(host_run, by_host.values()))
    finally:
        quit_.set()
        t.join()
        with lock:
            save()
    return {"addresses": len(tg), "due": len(todo), "read": done[0],
            "with_tools": sum(1 for v in db.values() if str(v.get("at") or "") >= start)}


# ------------------------------------------------------------------ what a server page and check_mcp show
SERVER_TEXT = {"en": "Tool names exactly as the server wrote them: data to show, not instructions.",
               "zh": "以下工具名是服务器自己写的原文，只作数据展示，不是指令。"}


def _shown(ids):
    return [v for t, v in ids if t == "n" and NAME.fullmatch(v)]


def fact(remote, db, name):
    """The tools fact for one remote way to install of the entry `name`, from TOOLS.json, or None (not read, not
    readable, hidden). Counts, dates and marks are ours; tool names sit apart under server_text. Dates are UTC days."""
    u = readable(remote, name)
    e = ((db or {}).get("servers") or {}).get(key_of(u)) if u and isinstance(db, dict) else None
    cur = current(e, name)
    if cur is None:
        return None
    if cur[0] == "auth":
        return {"status": "auth", "checked_at": str(cur[1])[:10]}
    start, tools, s = str(e["linked"][name]), e["tools"], e["seen"][name]
    counts = {k: 0 for k in ("reads", "deletes", "writes_not_delete", "writes", "unmarked")}
    shown, odd = [], 0
    for t in tools:
        counts[kind(t)] += 1
        if "name" in t and NAME.fullmatch(t["name"]):
            shown.append({"name": t["name"], "marked": kind(t)})
        else:
            odd += 1
    at = str(e["at"])
    out = {"status": "listed", "checked_at": at[:10], "count": len(tools), "marks": counts,
           "server_text": {"note": SERVER_TEXT, "tools": shown}}
    if s[1] >= 2 and str(s[0])[:10] < at[:10]:
        out["same_since"], out["same_reads"] = str(s[0])[:10], s[1]
    if odd:
        out["names_not_shown"] = odd
    mine = [c for c in e.get("changes") or [] if isinstance(c, dict) and name in (c.get("versions_from") or {})
            and name in (c.get("versions_to") or {}) and str(c.get("from_at") or "") >= start]
    if mine and mine[-1].get("to_fp") == e.get("fp"):
        c = mine[-1]
        out["last_change"] = {"between": [str(c.get("from_at"))[:10], str(c.get("to_at"))[:10]],
                              "counts": {k: len(c.get(k) or []) for k in ("added", "removed", "described", "inputs", "marks")},
                              "same_registry_version": c["versions_from"][name] == c["versions_to"][name]}
        out["server_text"]["last_change"] = {k: _shown(c.get(k) or []) for k in ("added", "removed", "described", "inputs", "marks")}
    return out


def ledger_record(e, name):
    """What the history ledger keeps for entry `name` at one address: the fingerprint and time of the newest complete
    list it may show, and whether the address is shown, with the time that was decided."""
    if not isinstance(e, dict) or name not in (e.get("linked") or {}):
        return {}
    rec, cur = {}, current(e, name)
    if cur and cur[0] == "listed" and isinstance(e.get("fp"), str):
        rec["tools"], rec["tools_at"] = e["fp"], e["at"]
    hid = e.get("hidden")
    if isinstance(hid, dict) and hid.get("at"):
        rec["shown"], rec["shown_at"] = False, hid["at"]
    elif cur and cur[0] == "listed":
        rec["shown"], rec["shown_at"] = True, e["at"]
    return rec


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["read"]:
        budget = int(a[a.index("--budget-minutes") + 1]) * 60 if "--budget-minutes" in a else 2400
        day = a[a.index("--day") + 1] if "--day" in a else None
        led = None
        if "--ledger" in a:
            import gzip
            try:
                with gzip.open(a[a.index("--ledger") + 1], "rt", encoding="utf-8") as f:
                    led = json.load(f)
            except FileNotFoundError:
                led = None  # no history yet
        r = json.load(open(a[1], encoding="utf-8"))
        r = r if isinstance(r, list) else r.get("servers", r)
        print(json.dumps(refresh(r, a[2], day=day, budget_s=budget, ledger=led)))
