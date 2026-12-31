"""How to reach an agent: the contact addresses its own card lists, checked so that nothing secret is shown.

One rule (safe_url) decides whether an address may appear in any public output: profile pages and JSON,
history events, check evidence, MCP score data. It refuses what could carry a secret (a query, a fragment,
user info, percent-encoding, a long or random-looking path segment, words such as "token", or a host and path
known to be a webhook whose address is itself the secret), and what is not a plain public https address.

mcp-server/src/reach.ts holds the same rule for the live endpoints; agents/tests/reach_vectors.json holds the
shared cases.
"""

import hashlib, json
import re

import agent_card as A

PROTOCOLS = ("JSONRPC", "HTTP+JSON", "GRPC")
_PROTO = {p.lower(): p for p in PROTOCOLS}
VERSION_RE = re.compile(r"^\d+(\.\d+){0,2}$")
TENANT_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
MAX_URL = 512
MAX_ITEMS = 10

_LONG_RUN = re.compile(r"[A-Za-z0-9]{16,}")
_MIXED_RUN = re.compile(r"[A-Za-z0-9]{12,}")
# a path segment whose words (split on - _ .) include one of these is hidden
_WORDS = {
    "token",
    "tokens",
    "secret",
    "secrets",
    "key",
    "keys",
    "apikey",
    "sig",
    "signature",
    "auth",
    "jwt",
    "hook",
    "hooks",
    "webhook",
    "webhooks",
    "password",
    "passwd",
    "credential",
    "credentials",
}
# Addresses that are themselves a secret (webhooks): Slack, Microsoft Teams, Discord, Zapier.
_SECRET_HOSTS = (
    (re.compile(r"^hooks\.slack\.com$"), re.compile(r"^/")),
    (re.compile(r"(^|\.)webhook\.office\.com$"), re.compile(r"^/")),
    (
        re.compile(r"^(discord\.com|discordapp\.com|ptb\.discord\.com|canary\.discord\.com)$"),
        re.compile(r"^/api/(v\d+/)?webhooks/", re.I),
    ),
    (re.compile(r"^hooks\.zapier\.com$"), re.compile(r"^/")),
)


def _secret_words(seg):
    """A path segment that names a secret: one of _WORDS between any non-letters or digits (token=x, key:x,
    a2a;sig=x), or a parameter written into the path (";" or "=")."""
    return ";" in seg or "=" in seg or bool(_WORDS & set(re.split(r"[^a-z0-9]", _ascii_lower(seg))))


def _mixed(run):
    return any(c.isdigit() for c in run) and any(c.isalpha() for c in run)


def _ascii_lower(s):
    return re.sub(r"[A-Z]", lambda m: m.group(0).lower(), s)


def unsafe_reason(url):
    """None when the address may be shown, else "unsafe" (could carry a secret) or "invalid" (not a usable address).
    Anything that could carry a secret is looked for first, so an address that is also unusable is still hidden.
    The address is split by hand, exactly as mcp-server/src/reach.ts does, so both sides decide alike."""
    if not isinstance(url, str) or not url or _ascii_lower(url[:8]) != "https://":
        return "invalid"
    if len(url) > MAX_URL or "?" in url or "#" in url:
        return "unsafe"
    netloc, slash, tail = url[8:].partition("/")
    path = slash + tail
    if "@" in netloc or "%" in path:
        return "unsafe"
    for seg in path.split("/"):
        if not seg:
            continue
        if len(seg) > 24 or _LONG_RUN.search(seg) or _secret_words(seg):
            return "unsafe"
        if any(_mixed(m.group(0)) for m in _MIXED_RUN.finditer(seg)):
            return "unsafe"
    bare = _ascii_lower(netloc.split(":", 1)[0])
    bare = bare[:-1] if bare.endswith(".") else bare
    for h, p in _SECRET_HOSTS:
        if h.search(bare) and p.search(path or "/"):
            return "unsafe"
    if re.search(r"[\x00-\x20\x7f\\]", url) or any(ord(c) > 127 for c in url):
        return "invalid"
    m = re.fullmatch(r"([^:]*)(?::(\d*))?", netloc)
    if not m or (m.group(2) not in (None, "") and int(m.group(2)) != 443) or not _host_ascii(m.group(1)):
        return "invalid"
    return None


_HOST_RE = A.HOST_RE


def _host_ascii(h):
    h = h.strip().lower()
    h = h[:-1] if h.endswith(".") else h
    return h if _HOST_RE.match(h) else None


def safe_url(url):
    """The address when it may be shown, else None."""
    return url if unsafe_reason(url) is None else None


def host_of(url):
    """The host of an https address, or None."""
    if not isinstance(url, str) or url[:8].lower() != "https://":
        return None
    netloc = url[8:].split("/", 1)[0].split("?", 1)[0].split("#", 1)[0].rsplit("@", 1)[-1]
    return _host_ascii(netloc.split(":", 1)[0])


def scheme_host(url):
    """ "https://<host>" (or "http://<host>"), with nothing of the path: evidence that an address uses https."""
    if not isinstance(url, str):
        return None
    m = re.match(r"(https?)://([^/?#]*)", url.strip(), re.I)
    h = host_of("https://" + m.group(2)) if m else None
    return f"{m.group(1).lower()}://{h}" if h else hide(url)


HIDDEN_RE = re.compile(r"^(?:[a-z0-9.-]+ )?\(address hidden [0-9a-f]{16}\)$")


def _hidden(url, probe):
    h = host_of(probe)
    return f"{h + ' ' if h else ''}(address hidden {digest(url)})"


def hide(url):
    """What any public output (and the history) holds for an address: itself only when it may be shown (an http
    address is judged as its https form), else "<host> (address hidden <fingerprint>)", so a change is still seen
    without keeping the address. Anything that cannot be confirmed safe is hidden: another scheme (wss://),
    leading spaces, an IP host. A value already in that form is kept as it is."""
    if not isinstance(url, str) or HIDDEN_RE.match(url):
        return url
    probe = "https://" + url[7:] if url[:7].lower() == "http://" else url
    return url if unsafe_reason(probe) is None else _hidden(url, probe)


def link_reason(url):
    """None when a published link (a website, repository or documentation page) may be shown. Links name public
    pages, so long path words are fine; hidden are a query or fragment, user info, a parameter or a secret word in
    the path, a webhook host, and anything that is not a plain https or http address."""
    if not isinstance(url, str) or HIDDEN_RE.match(url):
        return None
    probe = "https://" + url[7:] if url[:7].lower() == "http://" else url
    r = unsafe_reason(probe)
    if r is None:
        return None
    if r == "invalid" or len(probe) > MAX_URL or "?" in probe or "#" in probe:
        return r
    netloc, slash, tail = probe[8:].partition("/")
    path = slash + tail
    if "@" in netloc or "%" in path or any(_secret_words(g) for g in path.split("/") if g):
        return "unsafe"
    bare = _ascii_lower(netloc.split(":", 1)[0]).rstrip(".")
    if any(h.search(bare) and p.search(path or "/") for h, p in _SECRET_HOSTS):
        return "unsafe"
    return None  # only long path words: a public page


def hide_link(url):
    """hide() with link_reason: a published link stays readable unless it could carry a secret."""
    if not isinstance(url, str) or HIDDEN_RE.match(url):
        return url
    probe = "https://" + url[7:] if url[:7].lower() == "http://" else url
    return url if link_reason(url) is None else _hidden(url, probe)


URL_IN_TEXT = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://\S+")  # up to the next space: quotes and brackets can be in a path


def _looks_like_url(v):
    return isinstance(v, str) and "://" in v[:40]


def hide_all(v, rule=None):
    """Every address in a value, at any depth (lists, dicts, and addresses written inside text), passed through
    rule (hide by default). Values that hold no address are kept as they are."""
    rule = rule or hide
    if isinstance(v, list):
        return [hide_all(x, rule) for x in v]
    if isinstance(v, dict):
        return {k: hide_all(x, rule) for k, x in v.items()}
    if not isinstance(v, str) or "://" not in v:
        return v
    if _looks_like_url(v) and not re.search(r"\s", v.strip()):
        return rule(v)  # one address, leading spaces and all
    return URL_IN_TEXT.sub(lambda m: rule(m.group(0)), v)


def digest(v):
    """A short stable fingerprint of a raw value, for comparing without keeping it."""
    return hashlib.sha256(str(v).encode("utf-8")).hexdigest()[:16]


def interfaces(card):
    """Every (url, protocol, version, tenant) the card declares, deduplicated on the whole tuple, in card order.
    v1.0 cards: supportedInterfaces. 0.x cards: url + preferredTransport, then additionalInterfaces (an entry at
    the same address with another transport is kept)."""
    out, seen = [], set()

    def add(t):
        k = json.dumps(t, sort_keys=True, default=repr)  # card values may be lists or objects
        if k not in seen:
            seen.add(k)
            out.append(t)

    for i in A.items(card.get("supportedInterfaces")):
        if isinstance(i, dict):
            add((i.get("url"), i.get("protocolBinding"), i.get("protocolVersion"), i.get("tenant")))
    if not out and isinstance(card.get("url"), str):
        pv = card.get("protocolVersion")
        add((card["url"], card.get("preferredTransport") or "JSONRPC", pv, None))
        for i in A.items(card.get("additionalInterfaces")):
            if isinstance(i, dict):
                add((i.get("url"), i.get("transport"), pv, None))
    return out


def tracked(card):
    """The interfaces as the history keeps them: [address (hidden if it could carry a secret), protocol, version,
    tenant], sorted, text values only (anything else is null)."""
    t = lambda v: v if isinstance(v, str) else None
    rows = {(hide(t(u)) if t(u) else None, t(p), t(v), t(n)) for u, p, v, n in interfaces(card or {})}
    return [list(x) for x in sorted(rows, key=lambda x: tuple("" if y is None else y for y in x))]


def item(t, card_host, registrable):
    """(entry, None) for an interface that may be shown, else (None, "unsafe" | "invalid")."""
    url, proto, ver, tenant = t
    why = unsafe_reason(url)
    if why:
        return None, why
    p = _PROTO.get(proto.lower()) if isinstance(proto, str) else None
    if not p:
        return None, "invalid"
    if tenant is not None and not (isinstance(tenant, str) and TENANT_RE.match(tenant)):
        return None, "invalid"
    host = host_of(url)
    same = bool(card_host and A.same_site(host, card_host, registrable))
    return {
        "url": url,
        "host": host,
        "same_site": same,
        "protocol": p,
        "protocol_version": ver if isinstance(ver, str) and VERSION_RE.match(ver) else None,
        "tenant": tenant,
    }, None


ORDER = {p: n for n, p in enumerate(PROTOCOLS)}


def reach(card, card_url, registrable):
    """{"items": [...], "hidden": {"private": n, "unusable": n}} for one card. Items on the card's own site first,
    then by protocol; at most MAX_ITEMS (the rest count as "unusable": too many to list)."""
    card_host = host_of(card_url) if isinstance(card_url, str) else None
    items, hidden = [], {"private": 0, "unusable": 0}
    for t in interfaces(card or {}):
        e, why = item(t, card_host, registrable)
        if e:
            items.append(e)
        else:
            hidden["private" if why == "unsafe" else "unusable"] += 1
    items.sort(key=lambda e: (not e["same_site"], ORDER[e["protocol"]]))
    if len(items) > MAX_ITEMS:
        hidden["unusable"] += len(items) - MAX_ITEMS
        items = items[:MAX_ITEMS]
    return {"items": items, "hidden": hidden}


def lookup_code(card_url):
    """The 16-hex code a copied note carries: the first 16 hex digits of the SHA-256 of the canonical card URL
    (https://host + canonical path). None for a URL that cannot name a profile or that may not be shown."""
    c = A.card_path(card_url)
    if not c or not safe_url(card_url):
        return None
    return hashlib.sha256(canonical(card_url).encode("utf-8")).hexdigest()[:16]


def canonical(card_url):
    """https://host + canonical path of a card URL (no port, lower-case host), or None."""
    c = A.card_path(card_url)
    return f"https://{c[0]}{c[1]}" if c else None


def url_hash(card_url):
    c = canonical(card_url)
    return hashlib.sha256(c.encode("utf-8")).hexdigest() if c else None
