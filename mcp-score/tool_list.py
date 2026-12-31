"""The tools a remote MCP server lists, the marks it puts on them (only reads, may write, may delete), and whether the
list or a tool's description changed between two complete reads. No tool is called and no package is run: besides
tools/list, only what the protocol needs to ask for it is sent (the handshake of versions before 2026-07-28, and the
request that ends the session it opened). No credentials, no cookies.

  python tool_list.py begin REGISTRY.json STATE.json.gz --run ID --ledger LATEST.json.gz --enabled MARKER [--waits UPTIME.json.gz] [--release-held]
  python tool_list.py read REGISTRY.json STATE.json.gz --run ID --keep keep_tool_state.sh --base-file BASE [--budget-minutes N]
  python tool_list.py check STATE.json.gz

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
tool names that pass NAME, parameter identifiers and fixed input categories. Never an address, never a description.
"""

import calendar
import email.utils
import hashlib
import http.client
import itertools
import json
import math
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
HASH, LONG_NAME = re.compile(r"[0-9a-f]{12}"), re.compile(r"[0-9a-f]{24}")
PARAM_NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}")
PARAM_HASH = re.compile(r"#[0-9a-f]{16}")
# Match whole identifier words, including camelCase. A code for a country or an error is not executable code.
INPUT_NAMES = {
    "path": re.compile(r"(?:^| )(?:paths?|filepath|dirpath|directory|folder)$"),
    "url": re.compile(r"(?:^| )(?:urls?|uris?)$"),
    "command": re.compile(r"(?:^| )(?:commands?|cmd|cmdline|command line)(?: to (?:run|execute))?$"),
    "code": re.compile(
        r"^(?:(?:arbitrary|any|source|python|javascript|js|shell|sql|raw|exec) )?"
        r"(?:code|script)(?: to (?:run|execute|evaluate))?$"
    ),
}
INPUT_DESCRIPTIONS = {
    "path": re.compile(r"\bpaths?\b|路径"),
    "url": re.compile(r"\b(?:urls?|uris?)\b|网址|链接地址"),
    "command": re.compile(r"\b(?:commands?|cmd)\b|命令"),
    "code": re.compile(
        r"\b(?:arbitrary|any|source|python|javascript|js|shell|sql|execute|run|eval) (?:code|script)\b"
        r"|\b(?:code|script) to (?:execute|run|evaluate)\b|^(?:code|script|代码|脚本)$"
        r"|(?:执行|运行|求值)\s*(?:(?:用户|调用方)\s*)?(?:提供|输入|提交|指定)的\s*(?:代码|脚本)"
        r"|(?:执行|运行|求值|任意|python|javascript|js|shell|bash|sql)\s*(?:的\s*)?(?:代码|脚本)"
        r"|源代码|脚本内容"
    ),
}
MODERN_CODES = {-32020, -32021, -32022, -32601}  # errors only a 2026-07-28 server sends for these requests


# ------------------------------------------------------------------ which addresses are read
def _raw_key(url):
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def key_of(url):
    """One key for one address, however it is written: the host in small letters, no port (it is always 443), "/" for an
    empty path. This is exactly what is sent."""
    p = urllib.parse.urlsplit(url)
    return _raw_key(f"https://{p.hostname.lower().rstrip('.')}{p.path or '/'}")


def _old_keys(url):
    """The keys an address had while each spelling was an address of its own: as it is written, and the other usual ways to
    write it, for one that was tidied up in the Registry meanwhile."""
    p = urllib.parse.urlsplit(url)
    h = p.hostname.lower().rstrip(".")
    return {_raw_key(url)} | {
        _raw_key(f"https://{h}{end}{path}")
        for end in ("", ":443", ".", ".:443")
        for path in {p.path, p.path or "/", "" if p.path == "/" else p.path}
    }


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
    if (
        not isinstance(remote, dict)
        or remote.get("type") != "streamable-http"
        or not isinstance(remote.get("url"), str)
    ):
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
                t = out.setdefault(
                    key_of(u),
                    {
                        "url": u,
                        "host": urllib.parse.urlsplit(u).hostname.lower().rstrip("."),
                        "domain": dom,
                        "names": {},
                        "was": set(),
                    },
                )
                t["was"] |= _old_keys(u) - {key_of(u)}  # the keys this address had before (see _one_key)
                t["names"][s["name"]] = s.get("version") if isinstance(s.get("version"), str) else None
                if len(dom) < len(t["domain"]):
                    t["domain"] = dom
    return out


# ------------------------------------------------------------------ one HTTP exchange
class Answer:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, {k.lower(): v for k, v in (headers or {}).items()}, body


class _Cut:
    """Mixin: every socket the connection opens is registered here (the raw one, then the TLS one) and kept until the
    answer is done with, whatever http.client does with its own reference (it drops self.sock once an answer says
    Connection: close, while the answer still reads from it). kill() shuts down and closes each, from another thread,
    so whatever the exchange is waiting for (the TLS handshake, the status line, a header, a chunk size, the body) ends
    at once; a socket registered after kill() is shut at once."""

    _killed = False

    def track(self, sock):
        with _track_lock:
            if not hasattr(self, "_socks"):
                self._socks = []
            self._socks.append(sock)
            dead = self._killed
        if dead:
            _shut(sock)
            raise OSError("out of time")
        return sock

    def kill(self):
        with _track_lock:
            self._killed = True
            socks = list(getattr(self, "_socks", []))
        for s in socks:
            _shut(s)


_track_lock = threading.Lock()


def _shut(s):
    for f in (lambda: s.shutdown(_socket.SHUT_RDWR), lambda: s.close()):
        try:
            f()
        except Exception:
            pass  # ignore: the connection is already closed


DNS_THREADS = 32
_dns = threading.BoundedSemaphore(DNS_THREADS)


def _resolve(host, port, wait):
    """getaddrinfo in a thread of its own, given at most `wait` seconds (a lookup itself cannot be interrupted). At most
    DNS_THREADS lookups run at once, counting those given up on; a lookup that ends late only drops its answer (the
    connection is made by the caller, who has gone)."""
    end = time.time() + max(0.0, wait)
    if not _dns.acquire(timeout=max(0.0, wait)):
        raise OSError("name lookups busy")
    box, done = {}, threading.Event()

    def run():
        try:
            box["r"] = _socket.getaddrinfo(host, port, proto=_socket.IPPROTO_TCP)
        except Exception as e:
            box["e"] = e
        finally:
            _dns.release()
            done.set()

    try:
        threading.Thread(target=run, daemon=True).start()
    except Exception:
        _dns.release()
        raise
    wait = end - time.time()
    if not done.wait(max(0.0, wait)):
        raise OSError("name lookup out of time")
    if "e" in box:
        raise box["e"]
    return box["r"]


class _Whole(http.client.HTTPResponse):
    """An answer whose chunked body counts only with its whole ending: every chunk-size line and the closing empty line
    must end in a line break (http.client alone takes a bare "0" before the connection closes as the end)."""

    def _read_next_chunk_size(self):
        line = self.fp.readline(http.client._MAXLINE + 1)
        if len(line) > http.client._MAXLINE or not line.endswith(b"\n"):
            raise http.client.IncompleteRead(b"")
        size, ext, _ = line.rstrip(b"\r\n").partition(b";")
        if ext:
            size = size.rstrip(b" \t")  # the only room for blanks: before an extension
        if not re.fullmatch(rb"[0-9a-fA-F]+", size):  # hex digits only: no blank before them, no sign, no 0x
            self._close_conn()
            raise http.client.IncompleteRead(b"")
        return int(size, 16)

    def _read_and_discard_trailer(self):
        while True:
            line = self.fp.readline(http.client._MAXLINE + 1)
            if len(line) > http.client._MAXLINE or not line.endswith(b"\n"):
                raise http.client.IncompleteRead(b"")
            if line in (b"\r\n", b"\n"):
                return


class NonPublicAddress(OSError):
    """The destination check stopped the request before opening a socket."""


class RequestError(OSError):
    """Whether the complete HTTP request was written before the exchange failed."""

    def __init__(self, error, *, sent):
        super().__init__(str(error))
        self.error = error
        self.sent = sent


class _Conn(_Cut, http.client.HTTPSConnection):
    """scan.py's rule (resolve once, refuse any non-public address, connect to exactly the address checked; TLS still
    verifies the host name). The TLS socket is in place before its handshake starts, so kill() reaches every step."""

    deadline = None
    response_class = _Whole

    def allowed(self, ip):
        return M._global_ip(ip)

    def connect(self):
        infos = _resolve(self.host, self.port or 443, (self.deadline or time.time() + TIMEOUT) - time.time())
        if not infos or not all(self.allowed(i[4][0]) for i in infos):
            raise NonPublicAddress("refused non-public address")
        fam, _, _, _, addr = infos[0]
        raw = self.track(_socket.socket(fam, _socket.SOCK_STREAM))
        raw.settimeout(TIMEOUT)
        raw.connect(addr)
        self.sock = self.track(self._context.wrap_socket(raw, server_hostname=self.host, do_handshake_on_connect=False))
        self.sock.do_handshake()
        # DNS and TLS can consume the remaining time before the timer thread runs.
        if self.deadline is not None and time.time() >= self.deadline:
            raise TimeoutError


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
            if (getattr(r, "length", None) or 0) > 0:
                raise ValueError("cut off")  # fewer bytes than the answer's Content-Length: not a whole answer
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


def post(url, headers, body, method="POST", deadline=None, connect=_connect, *, raise_errors=False):
    """One request, no redirects (a 3xx is just an answer), public address only. A timer shuts the socket at `deadline`
    (EXCHANGE_S at most), whatever the request is waiting for. Answer, or None when no whole answer came in time.
    With raise_errors, report the send phase even for timer cuts and incomplete responses."""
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
    sent = False
    try:
        conn = connect(p.hostname)
    except OSError as exc:
        if raise_errors:
            raise RequestError(exc, sent=False) from exc
        raise
    conn.deadline = deadline
    timer = threading.Timer(max(0.0, deadline - time.time()), conn.kill)
    timer.daemon = True
    timer.start()
    try:
        if time.time() >= deadline:
            raise TimeoutError
        conn.request(method, p.path or "/", body=body if method == "POST" else None, headers=h)
        sent = True
        r = conn.getresponse()
        hd = dict(r.getheaders())
        if r.status in (401, 403, 429):  # the status says it all: the body is not read, so it cannot hide the status
            return Answer(r.status, hd, b"")
        if (r.headers.get_content_type() or "").lower() == "text/event-stream" and want is not None:
            msg = sse(_chunks(r, deadline), want)
            return Answer(r.status, hd, json.dumps(msg).encode() if msg is not None else None)
        return Answer(r.status, hd, b"".join(_chunks(r, deadline)))
    except Exception as exc:
        if raise_errors:
            error = TimeoutError() if time.time() >= deadline else exc
            raise RequestError(error, sent=sent) from exc
        return None
    finally:
        timer.cancel()
        conn.kill()


# ------------------------------------------------------------------ the protocol
class Wait:
    """A host's request to wait, as its Retry-After header said it (or None); read() turns it into a time by the run's
    own clock."""

    def __init__(self, header):
        self.header = header


class Stop(Exception):
    """A reading ends here with this status (busy, auth, refused, private, unreadable, incomplete, budget, late)."""

    def __init__(self, status, until=None, busy=False):
        super().__init__(status)
        self.status, self.until, self.busy = status, until, busy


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
        if isinstance(v, str) and v.strip().isascii() and v.strip().isdigit():
            digits = v.strip().lstrip("0") or "0"
            t = (
                math.ceil(now + int(digits)) if len(digits) <= 12 else float("inf")
            )  # whole seconds, rounded up; beyond any date: the latest one

        else:
            t = email.utils.parsedate_to_datetime(v).timestamp()
    except Exception:
        t = now + 86400
    try:
        return now_ts(max(t, now)) if t < 253402300800 else "9999-12-31T23:59:59Z"
    except (OverflowError, OSError, ValueError):
        return "9999-12-31T23:59:59Z"


def _refuse(a):
    """Answers that end the reading at once: no answer, a host asking us to slow down, a request for credentials, a
    refusal."""
    if a is None:
        raise Stop("unreadable")
    if a.status == 429:
        raise Stop("busy", Wait(a.headers.get("retry-after")))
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
    if (
        not m
        or m.get("jsonrpc") != "2.0"
        or not _same_id(m.get("id"), rid)
        or "error" in m
        or not isinstance(m.get("result"), dict)
    ):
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


def _list(send, era, first=None, start=2, deadline=None):
    """The whole list. A list of several pages is read a second time from the start: pages carry no promise to be one
    moment's list, so only two identical reads count."""
    ids = itertools.count(start)
    tools, pages = _list_once(send, era, ids, first)
    checked = compact(tools, era, deadline)
    if checked is None:
        raise Stop("unreadable")
    if pages > 1:
        again = compact(_list_once(send, era, ids)[0], era, deadline)
        if again is None or fingerprint(again) != fingerprint(checked):
            raise Stop("incomplete")
    if deadline is not None and time.time() > deadline:
        raise Stop("late")  # a list whose checks ended after the address's time does not count
    return tools, checked


def _meta():
    return {
        "io.modelcontextprotocol/protocolVersion": MODERN,
        "io.modelcontextprotocol/clientInfo": CLIENT,
        "io.modelcontextprotocol/clientCapabilities": {},
    }


def read(url, send=post, limit=None, budget=None, clock=None, end_by=None, now=time.time):
    """{"era": "modern"|"legacy", "tools": [...], "at": UTC time the list was complete, "busy"?, "until"?} or
    {"status": ..., "busy"?, "until"?: UTC time}. busy: the host asked us to wait until `until` (a list or another
    status may come with it). at is taken from clock() (now_ts) the moment the list passed its checks, before any
    request that ends a session. Every request goes through one
    gate: it must start before the address's own deadline and, when given, take one unit from budget() (False: the
    requests this run allows for the host or the owner domain are used up). now: the run's own clock in seconds, from
    which a wait the host asks for is counted."""
    end = min(
        time.time() + (limit or ADDRESS_S), end_by or float("inf")
    )  # end_by: the run's own end (its UTC midnight)

    def gate(u, h, b, method="POST"):
        if time.time() > end:
            raise Stop("late")
        if budget is not None and not budget():
            raise Stop("budget")
        if time.time() > end:  # again: taking a unit may have waited for the run's lock
            raise Stop("late")
        if send is post:
            return post(u, h, b, method, deadline=end)
        return send(u, h, b, method)

    try:
        got = _read(url, gate, clock or now_ts, end)
    except Stop as s:
        got = {"status": "unreadable" if s.status == "late" else s.status}
        if s.status == "busy" or s.busy:
            got.update(busy=True, until=s.until)
    if got.get("busy"):
        w = got.get("until")
        got["until"] = retry_until(w.header if isinstance(w, Wait) else None, now())
    return got


def _read(url, send, clock=now_ts, end=None):
    def modern(rid, params):
        body = {"jsonrpc": "2.0", "id": rid, "method": "tools/list", "params": dict(params, _meta=_meta())}
        return send(url, {"MCP-Protocol-Version": MODERN, "Mcp-Method": "tools/list"}, json.dumps(body).encode())

    a = modern(1, {})
    _refuse(a)
    m = _json(a) if a.status in (200, 400, 404, 405) else None
    if _private(m):  # whatever shape the rest has, a list for this caller only ends the reading here
        raise Stop("private")
    if a.status == 200 and m and isinstance(m.get("result"), dict) and "resultType" in m["result"]:
        tools, kept = _list(modern, "modern", first=a, deadline=end)  # only a 2026-07-28 result carries resultType
        return {"era": "modern", "tools": tools, "kept": kept, "at": clock()}
    if a.status not in (200, 400, 404, 405):
        raise Stop("unreadable")  # a server error or anything else says nothing about the protocol
    if m is not None and "jsonrpc" in m:
        # a JSON-RPC answer must be the answer to this request (id 1; an error may carry null when the server could not
        # read the request) before it may lead anywhere
        if m.get("jsonrpc") != "2.0" or not (_same_id(m.get("id"), 1) or (m.get("id") is None and "error" in m)):
            raise Stop("unreadable")
        err = m.get("error")
        if isinstance(err, dict) and ("result" in m or not isinstance(err.get("message"), str)):
            raise Stop("unreadable")  # not a well-formed JSON-RPC error: it leads nowhere
        if isinstance(err, dict) and type(err.get("code")) is int and err["code"] in MODERN_CODES:
            # a 2026-07-28 server: go back only to an older version it names, in its own answer to this request
            d = err.get("data")
            sup = d.get("supported") if isinstance(d, dict) else None
            if (
                err["code"] != -32022
                or a.status != 400
                or not _same_id(m.get("id"), 1)
                or not isinstance(d, dict)
                or d.get("requested") != MODERN
                or not isinstance(sup, list)
                or not all(isinstance(v, str) for v in sup)
            ):
                raise Stop("unreadable")
            versions = [v for v in LEGACY if v in sup]
            if not versions:
                raise Stop("unreadable")
            return _legacy(url, send, versions[0], clock, end)
    if a.status != 200 or m is not None:
        return _legacy(
            url, send, LEGACY[0], clock, end
        )  # an earlier server: read it the earlier way, from the handshake
    raise Stop("unreadable")


def valid_session_id(sid):
    return isinstance(sid, str) and bool(re.fullmatch(r"[\x21-\x7e]{1,256}", sid))


class _Expired(Exception):
    pass


def _legacy(url, send, version, clock=now_ts, end=None, again=True):
    init = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": version, "capabilities": {}, "clientInfo": CLIENT},
    }
    a = send(url, {}, json.dumps(init).encode())
    _refuse(a)
    m = _json(a) if a.status == 200 else None
    res = m.get("result") if m and m.get("jsonrpc") == "2.0" and _same_id(m.get("id"), 1) and "error" not in m else None
    if not isinstance(res, dict):
        raise Stop("unreadable")
    sid = a.headers.get("mcp-session-id")
    if sid is not None and not valid_session_id(sid):
        raise Stop("unreadable")  # not a session id we could send back
    pv = res.get("protocolVersion")
    h = {
        "MCP-Protocol-Version": pv if isinstance(pv, str) and pv in AGREED else version,
        **({"Mcp-Session-Id": sid} if sid else {}),
    }

    def in_session(body, method="POST"):
        r = send(url, h, body, method)
        if sid and r is not None and r.status == 404:
            raise _Expired  # the session ended under us
        return r

    def end_session():
        """End the session we were given; the host's Wait when it answers 429, else None."""
        try:
            d = send(url, h, b"", "DELETE")
        except Stop:
            return None
        return Wait(d.headers.get("retry-after")) if d is not None and d.status == 429 else None

    try:  # from here on a session may be open: whatever happens, it is ended (see below)
        info = res.get("serverInfo")
        if (
            pv not in AGREED
            or not isinstance(info, dict)
            or not isinstance(info.get("name"), str)
            or not isinstance(info.get("version"), str)
        ):
            raise Stop("unreadable")
        if not isinstance(res.get("capabilities"), dict) or not isinstance(res["capabilities"].get("tools"), dict):
            raise Stop("unreadable")  # a server that does not offer tools has no list to read
        n = in_session(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode())
        _refuse(n)
        if n.status != 202 or n.body != b"":
            raise Stop("unreadable")  # accepted means 202 with a body read to its end and empty
        tools, kept = _list(
            lambda rid, p: in_session(
                json.dumps({"jsonrpc": "2.0", "id": rid, "method": "tools/list", "params": p}).encode()
            ),
            "legacy",
            deadline=end,
        )
        at = clock()  # the list is complete now, whatever ending the session takes
    except _Expired:
        if again:  # start once more from the handshake, every page again
            return _legacy(url, send, version, clock, end, again=False)
        raise Stop("unreadable")
    except Stop as s:
        # the session we leave behind is ended too, unless the host asked for a pause, this run's requests for it are
        # used up, or the address is out of time. A 429 to that request keeps the reading's own status beside it.
        if sid and s.status not in ("busy", "budget", "late"):
            until = end_session()
            if until:
                raise Stop(s.status, until, busy=True)
        raise
    result = {"era": "legacy", "tools": tools, "kept": kept, "at": at}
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
                if (
                    not via_props
                    or not isinstance(v, str)
                    or not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", v)
                    or v.lower() in seen
                    or node.get("type") not in ("string", "integer", "boolean")
                ):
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
    return hashlib.sha256(
        json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()[:12]


def ident(t):
    """A kept tool's identity: ["n", its name], or ["h", a hash] for a name that does not pass NAME. The kind is part of the
    identity, so a stand-in never equals a real name."""
    return ["n", t["name"]] if "name" in t else ["h", t["long"]]


def _valid_count(value):
    # JSON Schema also accepts integer-valued numbers such as 1.0.
    return (type(value) is int or (isinstance(value, float) and value.is_integer())) and value >= 0


def _open_array_string(spec):
    """Check reachable prefix positions before applying items to the remaining slots."""
    prefix = spec.get("prefixItems", [])
    items = spec.get("items", True)
    limit = spec.get("maxItems", float("inf"))
    if not isinstance(prefix, list) or ("maxItems" in spec and not _valid_count(limit)):
        return False
    if items is False:
        limit = min(limit, len(prefix))
    if "contains" in spec:
        required = spec.get("minContains", 1)
        if not _valid_count(required):
            return False
        # A forbidden prefix position also makes all later positions unreachable.
        limit = min(limit, next((i for i, item in enumerate(prefix) if item is False), limit))
        if required > limit:
            return False
        # When every slot must match, an open string must satisfy both schemas.
        if required == limit and not _open_string(spec["contains"], allow_array=False):
            return False
    for i, item in enumerate(prefix):
        if i >= limit or item is False:
            return False
        if _open_string(item, allow_array=False):
            return True
    return len(prefix) < limit and _open_string(items, allow_array=False)


def _open_string(spec, *, allow_array=True, allow_string=True):
    if spec is False:
        return False
    spec = spec if isinstance(spec, dict) else {}
    if "enum" in spec or "const" in spec:
        return False
    typ = spec.get("type")
    types = typ if isinstance(typ, list) else [typ]
    allow_string = allow_string and (typ is None or "string" in types)
    allow_array = allow_array and (typ is None or "array" in types) and _open_array_string(spec)
    if not (allow_string or allow_array):
        return False
    if "anyOf" in spec:
        if not isinstance(spec["anyOf"], list):
            return False
        return any(_open_string(branch, allow_array=allow_array, allow_string=allow_string) for branch in spec["anyOf"])
    return True


def input_kinds(name, spec):
    """Hints from a parameter's own definition. Never retain descriptions, examples or default values."""
    if not _open_string(spec):
        return []
    spec = spec if isinstance(spec, dict) else {}
    words = re.sub(r"[_.-]+", " ", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)).lower()
    desc = spec.get("description")
    desc = desc.strip().lower() if isinstance(desc, str) else ""
    return [
        k
        for k, pattern in INPUT_NAMES.items()
        if pattern.search(words)
        or INPUT_DESCRIPTIONS[k].search(desc)
        or (not name.isascii() and INPUT_DESCRIPTIONS[k].search(name))
    ]


def _params_ok(params):
    return isinstance(params, dict) and all(
        isinstance(n, str)
        and (PARAM_NAME.fullmatch(n) or PARAM_HASH.fullmatch(n))
        and isinstance(kinds, list)
        and kinds == [k for k in INPUT_NAMES if k in kinds]
        for n, kinds in params.items()
    )


def compact(tools, era="legacy", deadline=None):
    """[{name | long, d, s, params, ro?, de?}] sorted by identity, or None when the list is not one we can stand behind: a tool
    that is not an object, without a name, with an input schema that is not a valid object schema or a description that
    is not text, two tools with one name, text that is not valid Unicode, or (2026-07-28) a tool a client must drop. Only
    marks the server wrote as true or false are kept; an absent mark stays absent (the protocol's defaults are not the
    server's word). A name that does not pass NAME is kept only as a hash (long)."""
    try:
        out, names = [], set()
        for t in tools:
            if deadline is not None and time.time() > deadline:
                raise Stop("late")  # checking takes its share of the address's time too
            if not isinstance(t, dict) or not isinstance(t.get("name"), str) or not t["name"] or t["name"] in names:
                return None
            sch = t.get("inputSchema")
            if (
                not isinstance(sch, dict)
                or sch.get("type") != "object"
                or ("description" in t and not isinstance(t["description"], str))
            ):
                return None
            ann = t.get("annotations")
            if ann is not None and not isinstance(ann, dict):
                return None
            if (era == "modern" and not _header_ok(sch)) or not _schema_ok(sch):
                return None
            names.add(t["name"])
            n = t["name"]
            n.encode("utf-8")  # a lone surrogate is no name
            rec = {"name": n} if NAME.fullmatch(n) else {"long": hashlib.sha256(n.encode()).hexdigest()[:24]}
            rec.update(d=_h(t.get("description")), s=_h(sch))
            rec["params"] = {
                key if PARAM_NAME.fullmatch(key) else "#" + R.digest(key): input_kinds(key, spec)
                for key, spec in sch.get("properties", {}).items()
            }
            for k, short in (("readOnlyHint", "ro"), ("destructiveHint", "de")):
                if isinstance((ann or {}).get(k), bool):
                    rec[short] = ann[k]
            out.append(rec)
        if len({tuple(ident(r)) for r in out}) != len(out):
            return None
        out.sort(key=ident)
        if deadline is not None and time.time() > deadline:
            raise Stop("late")
        return out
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
    return {
        "added": [list(i) for i in sorted(set(b) - set(a))],
        "removed": [list(i) for i in sorted(set(a) - set(b))],
        "described": [list(i) for i in both if a[i]["d"] != b[i]["d"]],
        "inputs": [list(i) for i in both if a[i]["s"] != b[i]["s"]],
        "marks": [list(i) for i in both if (a[i].get("ro"), a[i].get("de")) != (b[i].get("ro"), b[i].get("de"))],
    }


HIDE = ("auth", "refused", "private")  # answers after which no list is shown until a public list is read again
STATUSES = HIDE + ("busy", "unreadable", "incomplete")  # what merge() writes after a read that gave no list
FORMAT = 2  # state format
STOP_EARLY = 600  # no address starts in the last ten minutes of the UTC day


def merge(prev, got, ts, day, names):
    """The state of one address after a read that ended at time ts (UTC) in the run of `day`. names: {entry name:
    Registry version} naming the address in this run.

    A read that is not complete keeps the last complete list as the baseline, with its own time, so a failed read never
    looks like a change: the next complete list is compared with the last complete one. Every change is kept until the
    history has recorded it (prune()). A request for credentials, a refusal or a private answer sets hidden; only a
    complete public list clears it, never an ordinary failure. seen: the time of the first and the number of complete
    reads of the current list."""
    e = dict(prev or {})
    e["tried_at"] = day
    tools = (
        (got["kept"] if "kept" in got else compact(got["tools"], got.get("era", "legacy"))) if "tools" in got else None
    )
    if tools is None:
        st = got.get("status", "unreadable") if "tools" not in got else "unreadable"
        e["status"] = st
        if st in HIDE:
            e["hidden"] = {"why": st, "at": ts}
        return e
    fp = fingerprint(tools)
    e.pop("status", None)
    e.pop("hidden", None)
    if e.get("fp") and e["fp"] != fp and isinstance(e.get("tools"), list):
        e["changes"] = list(e.get("changes") or []) + [
            {
                "from_at": e.get("at"),
                "to_at": ts,
                "from_fp": e["fp"],
                "to_fp": fp,
                "versions_from": e.get("versions") or {},
                "versions_to": dict(names),
                **changes(e["tools"], tools),
            }
        ]
    s = e.get("seen")
    e["seen"] = [s[0], s[1] + 1] if (isinstance(s, list) and e.get("fp") == fp) else [ts, 1]
    e.update({"tools": tools, "fp": fp, "at": ts, "era": got["era"], "versions": dict(names)})
    return e


# ------------------------------------------------------------------ the state, kept on its own branch
class BadState(Exception):
    """The state cannot be used as it is: nothing is read, pushed or shown from it."""


def _is_ts(v):
    if not isinstance(v, str) or len(v) != 20 or not v.endswith("Z"):
        return False
    try:
        return now_ts(calendar.timegm(time.strptime(v, "%Y-%m-%dT%H:%M:%SZ"))) == v  # a real moment, written our way
    except (ValueError, OverflowError):
        return False


def _ids(xs):
    return (
        isinstance(xs, list)
        and all(
            isinstance(x, list)
            and len(x) == 2
            and x[0] in ("n", "h")
            and isinstance(x[1], str)
            and (NAME if x[0] == "n" else LONG_NAME).fullmatch(x[1])
            for x in xs
        )
        and xs == sorted(xs)
        and len({tuple(x) for x in xs}) == len(xs)
    )


def _versions(v):
    return isinstance(v, dict) and all(isinstance(k, str) and (x is None or isinstance(x, str)) for k, x in v.items())


def _entry_ok(e, written):
    """One address's state, every field a reader uses of the shape merge() writes, and no time after `written`."""
    if not isinstance(e, dict) or set(e) - {
        "tried_at",
        "status",
        "hidden",
        "tools",
        "fp",
        "at",
        "era",
        "versions",
        "seen",
        "changes",
    }:
        return False
    if "tried_at" in e and not (isinstance(e["tried_at"], str) and _is_ts(e["tried_at"] + "T00:00:00Z")):
        return False
    if "status" in e and e["status"] not in STATUSES:
        return False
    if e.get("status") in HIDE and "hidden" not in e:
        return False  # a list hidden for this reason stays hidden until a public list is read
    h = e.get("hidden")
    if "hidden" in e and not (
        isinstance(h, dict)
        and set(h) == {"why", "at"}
        and h["why"] in HIDE + ("unfinished",)
        and _is_ts(h["at"])
        and h["at"] <= written
    ):
        return False
    listed = ("tools", "fp", "at", "era", "versions", "seen")
    if any(k in e for k in listed):
        if not all(k in e for k in listed):
            return False
        if not (
            isinstance(e["tools"], list)
            and isinstance(e["fp"], str)
            and _is_ts(e["at"])
            and e["at"] <= written
            and e["era"] in ("modern", "legacy")
            and _versions(e["versions"])
        ):
            return False
        for t in e["tools"]:
            if (
                not isinstance(t, dict)
                or set(t) - {"name", "long", "d", "s", "ro", "de", "params"}
                or (("name" in t) == ("long" in t))
                or ("params" in t and not _params_ok(t["params"]))
                or not _ids([ident(t)])
                or not all(isinstance(t.get(k), str) and HASH.fullmatch(t[k]) for k in ("d", "s"))
                or any(k in t and not isinstance(t[k], bool) for k in ("ro", "de"))
            ):
                return False
        if not _ids([ident(t) for t in e["tools"]]) or fingerprint(e["tools"]) != e["fp"]:
            return False  # the fingerprint is worked out again: a list that was altered is no baseline
        s = e["seen"]
        if not (
            isinstance(s, list) and len(s) == 2 and _is_ts(s[0]) and s[0] <= e["at"] and type(s[1]) is int and s[1] >= 1
        ):
            return False
    for c in e.get("changes", []) if isinstance(e.get("changes", []), list) else [None]:
        if not (
            isinstance(c, dict)
            and _is_ts(c.get("from_at"))
            and _is_ts(c.get("to_at"))
            and c["from_at"] <= c["to_at"] <= written
            and all(isinstance(c.get(k), str) and HASH.fullmatch(c[k]) for k in ("from_fp", "to_fp"))
            and c["from_fp"] != c["to_fp"]
            and _versions(c.get("versions_from"))
            and _versions(c.get("versions_to"))
            and all(_ids(c.get(k)) for k in ("added", "removed", "described", "inputs", "marks"))
        ):
            return False
        if "at" not in e or c["to_at"] > e["at"]:
            return False  # a change is between two lists that were read, the later one at most the newest
        was, now = ({tuple(i) for i in c[k]} for k in ("removed", "added"))
        if was & now or any(tuple(i) in was | now for k in ("described", "inputs", "marks") for i in c[k]):
            return False  # a tool is new, gone, or changed: only one of them
        kept = {tuple(ident(t)) for t in e["tools"]}
        if c["to_fp"] == e["fp"] and (
            was & kept or not (now | {tuple(i) for k in ("described", "inputs", "marks") for i in c[k]}) <= kept
        ):
            return False  # it led to the list that is kept here, so it has to fit it
    return True


def check_state(doc, now=None):
    """doc itself when it is a whole state of FORMAT written no later than now (a UTC time string), else raises
    BadState. Every address entry is checked as a whole: one that is not of the shape merge() writes spoils the state,
    so nothing hidden can come back as shown by being misread."""
    if not isinstance(doc, dict):
        raise BadState("not an object")
    if doc.get("v") != FORMAT:
        raise BadState(f"format {doc.get('v')!r}, not {FORMAT}")
    if set(doc) - {"v", "checked_at", "servers", "hosts", "open", "recorded", "held"}:
        raise BadState("unknown fields")
    w = doc.get("checked_at")
    if not _is_ts(w):
        raise BadState("no time written")
    if now and w > now:
        raise BadState("written in the future")
    if not isinstance(doc.get("servers"), dict) or not isinstance(doc.get("hosts"), dict):
        raise BadState("servers or hosts missing")
    if not all(
        isinstance(k, str) and re.fullmatch(r"[0-9a-f]{16}", k) and _entry_ok(v, w) for k, v in doc["servers"].items()
    ):
        raise BadState("an address entry of the wrong shape")
    if not all(isinstance(h, str) and _is_ts(t) for h, t in doc["hosts"].items()):
        raise BadState("a host wait of the wrong shape")
    r = doc.get("recorded", {})
    if not (
        isinstance(r, dict)
        and all(
            isinstance(k, str) and isinstance(v, dict) and all(isinstance(n, str) and _is_ts(t) for n, t in v.items())
            for k, v in r.items()
        )
    ):
        raise BadState("history progress of the wrong shape")
    if not (
        isinstance(doc.get("held", {}), dict)
        and all(isinstance(h, str) and _is_ts(t) and t <= w for h, t in doc.get("held", {}).items())
    ):
        raise BadState("held hosts of the wrong shape")
    o = doc.get("open")
    if "open" in doc and not (
        isinstance(o, dict)
        and set(o) == {"run", "at", "pending", "hosts", "reading"}
        and isinstance(o["run"], str)
        and _is_ts(o["at"])
        and o["at"] <= w
        and all(
            isinstance(o[x], list) and all(isinstance(k, str) for k in o[x]) for x in ("pending", "hosts", "reading")
        )
    ):
        raise BadState("an open run of the wrong shape")
    return doc


def load_state(path, now=None):
    """The state in path (gzip JSON), checked; raises BadState for anything else, FileNotFoundError when there is none.
    doc["_pending"]: the addresses an unfinished run was to read (a set; never saved)."""
    import gzip
    import zlib

    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        raise
    except (OSError, ValueError, EOFError, zlib.error, RecursionError) as ex:
        raise BadState(f"unreadable: {type(ex).__name__}")
    check_state(doc, now)
    doc["_pending"] = set((doc.get("open") or {}).get("pending") or [])
    return doc


def initial_read(path, marker, opened, current):
    enabled = os.path.isfile(marker)
    load_state(path, now_ts())
    if enabled:
        return False
    if not opened or current != opened:
        raise BadState("first saved state changed")
    return True


def save_state(path, doc):
    import gzip

    with gzip.open(path + ".tmp", "wt", encoding="utf-8") as f:
        json.dump({k: v for k, v in doc.items() if not k.startswith("_")}, f, separators=(",", ":"), sort_keys=True)
    os.replace(path + ".tmp", path)


def recorded(latest):
    """{(entry name, address key): time of the newest list its history record holds} from the history's latest
    snapshot. An entry with no record of the address, or a record without a list, has recorded nothing of it."""
    out = {}
    for n, rec in latest.items() if isinstance(latest, dict) else []:
        bef = rec.get("before") if isinstance(rec, dict) else None
        for via, b in bef.items() if isinstance(bef, dict) else []:
            if (
                via.startswith("remote:")
                and isinstance(b, dict)
                and "tools" in b
                and isinstance(b.get("tools_at"), str)
            ):
                out[(n, via[len("remote:") :])] = b["tools_at"]
    return out


def _recorded_by_all(c, k, seen):
    """Whether every entry the change can be recorded for (it listed the address at both reads; ledger_record) has a
    history record of the address at or after the change."""
    names = set(c.get("versions_from") or {}) & set(c.get("versions_to") or {})
    return all((seen.get(k) or {}).get(n, "") >= c["to_at"] for n in names)


def _one_key(doc, tg):
    """Moves what was kept under another spelling of an address to its one key: the newest list, every change, and the
    stricter of both answers (hidden, tried)."""
    servers, rec, o = doc["servers"], doc.get("recorded", {}), doc.get("open")
    for k, t in tg.items():
        for w in t["was"]:
            if w in servers:
                a, b = sorted((servers.pop(w), servers.get(k) or {}), key=lambda e: e.get("at") or "")
                e = {**a, **b}
                if ch := {(c["to_at"], c["from_fp"], c["to_fp"]): c for x in (a, b) for c in x.get("changes") or []}:
                    e["changes"] = [ch[i] for i in sorted(ch)]
                if hid := [x["hidden"] for x in (a, b) if "hidden" in x]:
                    e["hidden"] = max(hid, key=lambda h: h["at"])
                if tried := [x["tried_at"] for x in (a, b) if "tried_at" in x]:
                    e["tried_at"] = max(tried)
                servers[k] = e
            for n, at in rec.pop(w, {}).items():
                rec.setdefault(k, {})[n] = max(at, rec.get(k, {}).get(n, ""))
            for x in ("pending", "reading") if o else ():
                o[x] = sorted({k if i == w else i for i in o[x]})


def begin(registry, path, run, latest=None, first=False, clock=time.time, release=False, waits=None):
    """Open the run `run` on the state in path, before anything is read: an earlier run left open (it never closed: its
    end was lost) hides every address it was reading until a public list is read again, and holds the hosts it was
    reading: any of them may have asked us to wait, for a time nobody kept, so none is read again until the hold is
    released by hand (release: the workflow's "release held hosts"); a change is let go once every entry it can be recorded for has recorded it (the newest
    stays, for the page); the addresses due now are written down as pending, with their hosts. The state is then
    saved, to be kept (on its branch) before the reading starts. A missing state starts empty only on the first run
    (first): once there has been a state, a missing one is a lost one."""
    now = now_ts(clock())
    try:
        doc = load_state(path, now)
    except FileNotFoundError:
        if not first:
            raise BadState("no state, and this is not the first run")
        doc = {"v": FORMAT, "checked_at": now, "servers": {}, "hosts": {}}
    seen = doc.setdefault("recorded", {})
    for (n, k), t in recorded(
        latest
    ).items():  # what the history has committed, kept even while an entry is away from it
        if t > seen.setdefault(k, {}).get(n, ""):
            seen[k][n] = t
    tg = targets(registry)
    _one_key(doc, tg)
    o = doc.get("open")
    # An open run that was reading hosts did not close, whichever number it has: what they answered is not known.
    unfinished = bool(o and (o["run"] != run or o["hosts"] or o["reading"]))
    held = doc.setdefault("held", {})
    if unfinished:
        for k in o["reading"]:
            if isinstance(doc["servers"].get(k), dict):
                doc["servers"][k]["hidden"] = {"why": "unfinished", "at": now}
        for h in o["hosts"]:  # as the run wrote them down: an address that moved since stays with its host
            held.setdefault(h, now)
    if release:
        held.clear()
    for k, e in doc["servers"].items():
        ch = e.get("changes") or []
        keep = [c for i, c in enumerate(ch) if i == len(ch) - 1 or not _recorded_by_all(c, k, seen)]
        if len(keep) < len(ch):
            e["changes"] = keep
    # An address the Registry leaves out for a while is not read, but a change the history still has to record stays.
    servers = {
        k: v
        for k, v in doc["servers"].items()
        if k in tg or any(not _recorded_by_all(c, k, seen) for c in v.get("changes") or [])
    }
    hosts = {h: t for h, t in doc["hosts"].items() if t > now}
    for h, t in (waits or {}).items():  # requests to wait that the daily address checks were given (uptime.py)
        if t > now:
            hosts[h] = max(t, hosts.get(h, ""))
    pending = [k for k in due(tg, servers, now[:10], hosts, now) if tg[k]["host"] not in held]
    out = {
        "v": FORMAT,
        "checked_at": now,
        "servers": servers,
        "hosts": hosts,
        "recorded": {k: v for k, v in seen.items() if k in servers},
        "held": held,
        "open": {"run": run, "at": now, "pending": pending, "hosts": [], "reading": []},
    }
    save_state(path, out)
    return {"addresses": len(tg), "due": len(pending), "recovered": unfinished, "held": len(held)}


def due(targets_, db, day, hosts=None, now=None):
    """Addresses to read in this run: not tried today, on a host whose wait is over, the longest untried first."""
    hosts, now = hosts or {}, now or now_ts()
    return sorted(
        (k for k in targets_ if (db.get(k) or {}).get("tried_at") != day and hosts.get(targets_[k]["host"], "") <= now),
        key=lambda k: ((db.get(k) or {}).get("tried_at") or "", k),
    )


def _midnight(t):
    """The UTC midnight that ends the day of the moment t (seconds)."""
    return calendar.timegm(time.strptime(now_ts(t)[:10], "%Y-%m-%d")) + 86400


BATCH_HOSTS = 100  # hosts read between two keeps of the state


def refresh(
    registry,
    path,
    run,
    budget_s=2400,
    workers=64,
    send=post,
    pause=1.0,
    save_every=60,
    clock=time.time,
    keep=None,
    batch=BATCH_HOSTS,
):
    """Read the addresses the open run `run` has pending (begin()), one request at a time per host, a short random pause
    between addresses of one host, at most HOST_REQUESTS requests per host and DOMAIN_REQUESTS per owner domain.

    Hosts are read in batches. Before a batch starts, the state names its hosts and addresses as being read and is kept
    (keep(path): True once the state is on its branch; a state that cannot be kept stops the run before the batch). So
    whatever is lost with a run, the kept state says which hosts may have answered unseen: the next run holds those
    (begin()). Within a batch the state is saved every save_every seconds and at once after a host asks us to wait;
    only the save after the last batch closes the run.

    clock: the run's own clock (seconds), for its day, its stops and every time written; requests keep their own
    deadlines in real time. A run stays within its UTC day: no address starts in its last STOP_EARLY seconds, and every
    request ends by midnight."""
    import random

    start = clock()
    doc = load_state(path, now_ts(start))
    if (doc.get("open") or {}).get("run") != run:
        raise BadState("this run was not opened on the state")
    day, db, hosts = now_ts(start)[:10], doc["servers"], doc["hosts"]
    tg = targets(registry)
    if (
        doc["open"]["at"][:10] != day
    ):  # opened before midnight: what is due is worked out again for the day it is read on
        doc["open"].update(
            at=now_ts(start),
            pending=[k for k in due(tg, db, day, hosts, now_ts(start)) if tg[k]["host"] not in doc.get("held", {})],
        )
    by_host, remaining = {}, set(doc["open"]["pending"])
    for k in doc["open"]["pending"]:
        if k in tg and hosts.get(tg[k]["host"], "") <= now_ts(start) and tg[k]["host"] not in doc.get("held", {}):
            by_host.setdefault(tg[k]["host"], []).append(k)
    end_of_day = _midnight(start)
    stop = min(start + budget_s, end_of_day - STOP_EARLY)
    lock, done, used, quit_ = threading.Lock(), [0], {}, threading.Event()
    stamp = lambda: now_ts(clock())  # noqa: E731
    reading = []

    def save(close=False):
        out = {
            "v": FORMAT,
            "checked_at": stamp(),
            "servers": db,
            "hosts": hosts,
            "recorded": doc.get("recorded", {}),
            "held": doc.get("held", {}),
        }
        if not close:
            out["open"] = {
                "run": run,
                "at": doc["open"]["at"],
                "pending": sorted(remaining),
                "hosts": sorted(reading),
                "reading": sorted(k for h in reading for k in by_host[h]),
            }
        save_state(path, out)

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
            return clock() <= stop  # a request granted after the run's stop is not sent

        return take

    def host_run(keys):
        for i, k in enumerate(keys):
            if i and pause:
                time.sleep(random.uniform(0, pause))
            if clock() > stop:  # checked after the pause: nothing starts past the stop
                return
            host = tg[k]["host"]
            try:
                got = read(
                    tg[k]["url"],
                    send,
                    budget=budget_of(host, tg[k]["domain"]),
                    clock=stamp,
                    end_by=time.time() + max(0.0, end_of_day - clock()),
                    now=clock,
                )
            except Exception as ex:  # one address never stops the run
                print(f"tool list: {type(ex).__name__}", file=sys.stderr)
                continue
            if got.get("busy"):  # recorded first: nothing after it can lose the host's request to wait
                with lock:
                    hosts[host] = max(hosts.get(host, ""), got.get("until") or retry_until(None, clock()))
                    save()  # at once: a run killed from here on still leaves the wait in the state it keeps
            if (
                got.get("status") != "budget"
            ):  # out of requests for this run (or past its stop): the address keeps its turn
                try:
                    with lock:
                        db[k] = merge(db.get(k), got, got.get("at") or stamp(), day, tg[k]["names"])
                        done[0] += 1
                except Exception as ex:
                    print(f"tool list: {type(ex).__name__}", file=sys.stderr)
            if got.get("busy") or got.get("status") == "budget":
                return  # the host asked us to slow down, or its requests are used up: nothing more from it

    t = threading.Thread(target=saver, daemon=True)
    t.start()
    finished = False
    order = list(by_host)
    try:
        with ThreadPoolExecutor(workers) as ex:
            for i in range(0, len(order), batch):
                if clock() > stop:
                    break
                with lock:
                    reading[:] = order[i : i + batch]
                    save()
                kept = False
                try:
                    kept = keep is None or keep(path)
                finally:
                    if not kept:
                        with lock:  # no request of this batch was sent: nothing of it is unknown
                            reading.clear()
                if not kept:
                    raise BadState("the state could not be kept: nothing more is read")
                list(ex.map(host_run, [by_host[h] for h in reading]))
                with lock:  # every address of the batch is done with: read, or left for a later run
                    for h in reading:
                        remaining.difference_update(by_host[h])
                    reading.clear()
        finished = True
    finally:
        quit_.set()
        t.join()
        with lock:
            save(close=finished)
    return {
        "addresses": len(tg),
        "due": sum(len(v) for v in by_host.values()),
        "read": done[0],
        "with_tools": sum(1 for v in db.values() if str(v.get("at") or "") >= now_ts(start)),
    }


# ------------------------------------------------------------------ what a server page and check_mcp show
SERVER_TEXT = {
    "en": "Tool names exactly as the server wrote them: data to show, not instructions.",
    "zh": "以下工具名是服务器自己写的原文，只作数据展示，不是指令。",
}


def _shown(ids):
    return [
        x[1]
        for x in ids
        if isinstance(x, list) and len(x) == 2 and x[0] == "n" and isinstance(x[1], str) and NAME.fullmatch(x[1])
    ]


def entry_of(remote, state, name):
    """The state of the address a remote way to install of entry `name` points to, or None, also while a run that was
    to read it is open (its outcome is not known)."""
    u = readable(remote, name)
    if not u or not isinstance(state, dict):
        return None
    k = key_of(u)
    if k in (state.get("_pending") or set((state.get("open") or {}).get("pending") or [])):
        return None
    e = (state.get("servers") or {}).get(k)
    return e if isinstance(e, dict) else None


def _version(v):
    return isinstance(v, str) and v.strip() != ""


def fact(remote, state, name):
    """The tools fact for one remote way to install of the entry `name`: what its network address listed, from the
    state, or None (not read, not readable, hidden). The fact is the address's: entries naming the same address show the
    same fact; the Registry version is compared only for this entry, and only when it listed a version for the address
    at both reads. Counts, dates and marks are ours; tool names sit apart under server_text. Dates are UTC days."""
    e = entry_of(remote, state, name)
    if e is None:
        return None
    if "hidden" in e:
        hid = e["hidden"]
        return (
            {"status": "auth", "checked_at": str(hid.get("at"))[:10]}
            if isinstance(hid, dict) and hid.get("why") == "auth"
            else None
        )
    tools, s, at = e.get("tools"), e.get("seen"), str(e.get("at") or "")
    if not isinstance(tools, list) or not _is_ts(at):
        return None
    counts = {k: 0 for k in ("reads", "deletes", "writes_not_delete", "writes", "unmarked")}
    shown, odd = [], 0
    for t in tools:
        counts[kind(t)] += 1
        if "name" in t and NAME.fullmatch(t["name"]):
            shown.append({"name": t["name"], "marked": kind(t)})
        else:
            odd += 1
    out = {
        "status": "listed",
        "checked_at": at[:10],
        "count": len(tools),
        "marks": counts,
        "server_text": {"note": SERVER_TEXT, "tools": shown},
    }
    if isinstance(s, list) and len(s) == 2 and type(s[1]) is int and s[1] >= 2 and str(s[0])[:10] < at[:10]:
        out["same_since"], out["same_reads"] = str(s[0])[:10], s[1]
    if odd:
        out["names_not_shown"] = odd
    c = (e.get("changes") or [None])[-1]
    if isinstance(c, dict) and c.get("to_fp") == e.get("fp") and c.get("to_at") == at:
        out["last_change"] = {
            "between": [str(c.get("from_at"))[:10], at[:10]],
            "counts": {k: len(c.get(k) or []) for k in ("added", "removed", "described", "inputs", "marks")},
        }
        a, b = (c.get("versions_from") or {}).get(name), (c.get("versions_to") or {}).get(name)
        if _version(a) and _version(b):
            out["last_change"]["same_registry_version"] = a == b
        out["server_text"]["last_change"] = {
            k: _shown(c.get(k) or []) for k in ("added", "removed", "described", "inputs", "marks")
        }
    return out


def ledger_record(e, name, done=""):
    """What the history ledger keeps for one remote way to install of entry `name`: the fingerprint and time of the
    address's newest complete list, and the changes the state still holds that `name` listed the address at both ends
    of (history.py turns those newer than its last record into events, then keeps only the fingerprint and time)."""
    if not isinstance(e, dict) or not isinstance(e.get("fp"), str) or not _is_ts(str(e.get("at") or "")):
        return {}
    rec = {"tools": e["fp"], "tools_at": e["at"]}
    ch = [
        [c["from_at"], c["to_at"], c["from_fp"], c["to_fp"]]
        for c in e.get("changes") or []
        if isinstance(c, dict)
        and name in (c.get("versions_from") or {})
        and name in (c.get("versions_to") or {})
        and str(c.get("to_at")) > done
    ]  # done: the newest list the history committed for this entry and address
    if ch:
        rec["changes"] = ch
    return rec


def _waits(path):
    """The requests to wait kept with the daily address checks: {host: UTC time}."""
    import gzip
    import zlib

    if not path or not os.path.exists(path):
        return {}
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            w = json.load(f)["wait"]
        if all(isinstance(h, str) and _is_ts(t) for h, t in w.items()):
            return w
    except (OSError, ValueError, EOFError, zlib.error, KeyError, TypeError, AttributeError):
        pass
    raise BadState("the waits of the address checks cannot be read")


def _ledger(path):
    import gzip

    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k: a[a.index(k) + 1] if k in a else None  # noqa: E731
    try:
        if a[:1] == ["begin"]:  # REGISTRY STATE --run ID --ledger LATEST --enabled MARKER [--release-held]
            r = json.load(open(a[1], encoding="utf-8"))
            r = r if isinstance(r, list) else r.get("servers", r)
            print(
                json.dumps(
                    begin(
                        r,
                        a[2],
                        opt("--run"),
                        _ledger(opt("--ledger")),
                        first=not os.path.exists(opt("--enabled")),
                        release="--release-held" in a,
                        waits=_waits(opt("--waits")),
                    )
                )
            )
        elif a[:1] == ["read"]:  # REGISTRY STATE --run ID --keep SCRIPT --base-file FILE [--budget-minutes N]
            import subprocess

            r = json.load(open(a[1], encoding="utf-8"))
            r = r if isinstance(r, list) else r.get("servers", r)

            def keep(path):
                """Keep the state on its branch (SCRIPT STATE BASE prints the new commit); the base moves with it."""
                with open(opt("--base-file"), encoding="utf-8") as f:
                    base = f.read().strip()
                k = subprocess.run([opt("--keep"), path, base], capture_output=True, text=True)
                if k.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", k.stdout.strip()):
                    print(k.stderr, file=sys.stderr)
                    return False
                with open(opt("--base-file"), "w", encoding="utf-8") as f:
                    f.write(k.stdout.strip())
                return True

            print(
                json.dumps(refresh(r, a[2], opt("--run"), budget_s=int(opt("--budget-minutes") or 40) * 60, keep=keep))
            )
        elif a[:1] == ["initial"]:
            print("yes" if initial_read(*a[1:]) else "no")
        elif a[:1] == ["check"]:  # STATE: exit 0 only for a valid state
            load_state(a[1], now_ts())
        else:
            raise SystemExit("usage: tool_list.py begin|read|check|initial ...")
    except (BadState, FileNotFoundError) as ex:
        raise SystemExit(f"tool list state: {ex}")
