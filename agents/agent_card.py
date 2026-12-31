"""A2A Agent Card parsing, canonicalization (RFC 8785) and signature checks (A2A v1.0 section 8.4).

Reads both v1.0 cards (supportedInterfaces) and older 0.x cards (url + preferredTransport).
Nothing here touches the network: callers pass in what was fetched.
"""

import base64
import hashlib
import json
import posixpath
import re
import urllib.parse


WELL_KNOWN = ("/.well-known/agent-card.json", "/.well-known/agent.json")  # v1.0, then the older name

V1_REQUIRED = (
    "name",
    "description",
    "supportedInterfaces",
    "version",
    "capabilities",
    "defaultInputModes",
    "defaultOutputModes",
    "skills",
)
V0_REQUIRED = (
    "name",
    "description",
    "url",
    "version",
    "capabilities",
    "defaultInputModes",
    "defaultOutputModes",
    "skills",
)
SKILL_REQUIRED = ("id", "name", "description", "tags")


def _no_dupes(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate key")
    return dict(pairs)


def loads(body):
    """Strict JSON: a document with a repeated object key is refused (two readers could see two cards)."""
    return json.loads(body, object_pairs_hook=_no_dupes)


def by_id(signals):
    """{id: record} with one record per profile id. Ids are unique per card URL except at a site's root and
    well-known paths, which all name the host: there agent-card.json wins, then agent.json, then the root.
    Any other shared id (never expected) drops every record that claims it."""
    rank = {WELL_KNOWN[0]: 0, WELL_KNOWN[1]: 1, "/": 2, "": 2}
    groups, failed = {}, {}

    def fail(i, k, at):
        f = failed.setdefault(i, {})
        f[k] = max(f.get(k, ""), at)

    for s in signals.values():
        if not isinstance(s, dict):
            continue
        i = agent_id(s.get("url")) if isinstance(s.get("url"), str) else None
        if i and s.get(
            "card"
        ):  # the id always comes from the card URL under the current rule, never from a stored value
            groups.setdefault(i, []).append(dict(s, id=i))
        elif not s.get("card") and s.get("attempted_at"):
            # a failed attempt with no card left: at the card it names (url, gone_url after two 404s, or an exact
            # card address as the target), or, for a host target, only at the card paths the scan actually requested
            u = next(
                (
                    x
                    for x in (s.get("url"), s.get("gone_url"), s.get("target"))
                    if isinstance(x, str) and x[:8].lower() == "https://"
                ),
                None,
            )
            j = agent_id(u) if u else None
            if j:
                fail(j, card_path(u)[1], s["attempted_at"])
            elif isinstance(s.get("target"), str) and "/" not in s["target"] and clean_host(s["target"]):
                for k in s.get("tried") or ():
                    if k in rank:
                        fail(clean_host(s["target"]), k, s["attempted_at"])
    out = {}
    # the newest reading wins; full ties are broken by the whole record, so the input order never matters
    newest = lambda s: (
        s.get("checked_at") or "",
        json.dumps(s.get("card"), sort_keys=True),
        json.dumps(s, sort_keys=True, default=str),
    )  # noqa: E731
    for i, g in groups.items():
        by_card = {}  # one card in any spelling: its newest reading, and its latest failed attempt
        tries = dict(failed.get(i, {}))
        for s in g:
            k = card_path(s.get("url"))[1]
            by_card[k] = max([s] + ([by_card[k]] if k in by_card else []), key=newest)
            if s.get("reachable") is False:
                tries[k] = max(tries.get(k, ""), s.get("attempted_at") or "")
        for k, s in list(
            by_card.items()
        ):  # an attempt at this card that failed after its newest reading: not reachable now
            if tries.get(k, "") > (s.get("attempted_at") or s.get("checked_at") or ""):
                by_card[k] = dict(s, reachable=False, attempted_at=tries[k])
        if len(by_card) == 1:
            out[i] = next(iter(by_card.values()))
        elif all(p in rank for p in by_card):  # a site's root and well-known paths: the best ranked one
            out[i] = by_card[min(by_card, key=lambda p: (rank[p], p))]
    return out


def looks_like_card(doc):
    return (
        isinstance(doc, dict)
        and isinstance(doc.get("name"), str)
        and ("supportedInterfaces" in doc or "url" in doc or "skills" in doc)
    )


TYPES = {
    "name": str,
    "description": str,
    "url": str,
    "documentationUrl": str,
    "iconUrl": str,
    "protocolVersion": str,
    "preferredTransport": str,
    "version": (str, int, float),
    "provider": dict,
    "capabilities": dict,
    "securitySchemes": dict,
    "supportedInterfaces": list,
    "additionalInterfaces": list,
    "skills": list,
    "signatures": list,
    "defaultInputModes": list,
    "defaultOutputModes": list,
    "securityRequirements": list,
    "security": list,
}
LIMITS = {"supportedInterfaces": 20, "additionalInterfaces": 20, "skills": 200, "signatures": 5}


def card_problem(doc):
    """None for a card whose fields have the types the rest of the code relies on, else a short reason.
    A card with a problem is recorded as invalid and never scored, so one bad card cannot stop a run."""
    if not looks_like_card(doc):
        return "not an agent card"
    if not 0 < len(doc["name"]) <= 200:
        return "name length"
    for k, ty in TYPES.items():
        if k in doc and doc[k] is not None and not isinstance(doc[k], ty):
            return f"{k} has the wrong type"
        if isinstance(doc.get(k), list) and len(doc[k]) > LIMITS.get(k, 50):
            return f"too many {k}"
    for k in ("supportedInterfaces", "additionalInterfaces", "skills", "signatures"):
        if any(not isinstance(x, dict) for x in doc.get(k) or []):
            return f"{k} entries must be objects"
    for i in doc.get("supportedInterfaces") or []:
        if any(
            i.get(f) is not None and not isinstance(i.get(f), str)
            for f in ("url", "protocolBinding", "protocolVersion")
        ):
            return "interface fields must be strings"
    for s in doc.get("skills") or []:
        if any(s.get(f) is not None and not isinstance(s.get(f), str) for f in ("id", "name", "description")) or (
            s.get("tags") is not None and not isinstance(s.get("tags"), list)
        ):
            return "skill fields have the wrong type"
    prov = doc.get("provider") or {}
    if any(prov.get(f) is not None and not isinstance(prov.get(f), str) for f in ("organization", "url")):
        return "provider fields must be strings"
    for s in doc.get("signatures") or []:
        if (
            not isinstance(s.get("protected"), str)
            or not isinstance(s.get("signature"), str)
            or len(s["protected"]) > 4096
        ):
            return "malformed signature entry"
    return None


HOST_RE = re.compile(
    r"^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$"
)
BAD_ESCAPES = re.compile(r"%(2f|5c|2e)", re.I)


AUTHORITY_RE = re.compile(r"^[A-Za-z0-9.-]+(:[0-9]*)?$")


def clean_host(h):
    """Lower-case ASCII (punycode) DNS name without a trailing dot, or None. IP addresses are refused."""
    try:
        h = (h or "").strip().lower()
        h = h[:-1] if h.endswith(".") else h  # one trailing dot (the DNS root) only: "x.com.." is not a name
        h = h.encode("idna").decode("ascii") if any(ord(c) > 127 for c in h) else h
    except Exception:
        return None
    return h if HOST_RE.match(h) else None


UNRESERVED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
LITERAL = UNRESERVED | set("/!$&'()*+,;=:@")


def canon_path(raw):
    """One spelling per path: %XX of an unreserved character is decoded, every other %XX keeps its encoding
    (upper-case hex), and any other character is UTF-8 percent-encoded. "a+b" and "a%2Bb" stay different, as a
    server may treat them differently. None for a malformed escape or a lone surrogate."""
    out, i = [], 0
    while i < len(raw):
        c = raw[i]
        if c == "%":
            h = raw[i + 1 : i + 3]
            if len(h) != 2 or not all(x in "0123456789abcdefABCDEF" for x in h):
                return None
            ch = chr(int(h, 16))
            out.append(ch if ch in UNRESERVED else "%" + h.upper())
            i += 3
            continue
        if c in LITERAL:
            out.append(c)
        else:
            try:
                out.append("".join("%%%02X" % b for b in c.encode("utf-8")))
            except UnicodeEncodeError:
                return None
        i += 1
    return "".join(out)


def agent_id(card_url):
    """Public profile id of the card at this URL, or None when the URL cannot name a profile.

    The path is first put in one spelling (canon_path). The host for a card at the site root or a well-known
    path. Otherwise host/path with ".json" dropped, when that is exact: the path is only A-Z a-z 0-9 . _ - and
    "/" segments and ends in ".json". Any other path gets a readable form ("-" for other characters) plus "~"
    and the first 10 hex digits of the SHA-256 of the canonical path, so two different card URLs share an id
    only if those hashes collide ("~" appears in no other id); by_id drops every record of a shared id. A card
    URL whose path may not be shown (agents/reach.py: it could carry a secret) gets host/card~<hash>, with
    nothing of its path. https only, port 443 only, ASCII host with no "%", no query, fragment,
    user info or control characters, no encoded "/" "\\" or "." in the path.
    mcp-server/src/agents.ts implements the same rule; agents/tests/id_vectors.json holds the shared cases.
    """
    c = card_path(card_url)
    if not c:
        return None
    host, raw = c
    if raw in ("", "/") or raw in WELL_KNOWN:
        return host
    import reach  # a card URL that may not be shown (reach.safe_url) gives an id without its path

    if reach.unsafe_reason("https://" + host + raw) == "unsafe":  # judged in its one spelling: /%61.json is /a.json
        return host + "/card~" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]
    path = posixpath.normpath("/" + raw.lstrip("/"))
    stem = re.sub(r"\.json$", "", re.sub(r"(%[0-9A-F]{2})+", "-", path.strip("/")))
    parts = [p for p in re.sub(r"[^A-Za-z0-9._/-]", "-", stem).split("/") if p]
    if any(p in (".", "..") for p in parts):
        return None
    if not (parts and raw == "/" + "/".join(parts) + ".json"):
        parts = parts or ["card"]
        parts[-1] += "~" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]
    return "/".join([host] + parts)


def card_path(card_url):
    """(host, canonical path) of a card URL, or None when it cannot name a profile."""
    if (
        not isinstance(card_url, str)
        or not card_url[:8].lower() == "https://"
        or re.search(r"[\\\x00-\x1f\x7f?#]", card_url)
    ):
        return None
    rest = card_url[8:]
    authority, _, path = rest.partition("/")
    if not AUTHORITY_RE.match(authority):  # a plain host name and an optional port: no user info, spaces or escapes
        return None
    try:
        u = urllib.parse.urlsplit(card_url)
        port = u.port
    except ValueError:
        return None
    if u.username or u.password or port not in (None, 443) or BAD_ESCAPES.search(path):
        return None
    host = clean_host(u.hostname)
    raw = canon_path("/" + path if path or rest.endswith("/") else "")
    if not host or raw is None:
        return None
    return host, raw


def same_card(a, b):
    """True when two card URLs name the same card (same host, same canonical path)."""
    x, y = card_path(a), card_path(b)
    return bool(x and y and x == y)


def items(v):
    """A list field as a list: any other value (a stored card read under older rules) counts as empty."""
    return v if isinstance(v, list) else []


def text(v):
    """A text field as text, else None."""
    return v if isinstance(v, str) else None


def interfaces(card):
    """[(url, binding, protocol_version)] from a v1.0 card, or from the 0.x url/additionalInterfaces fields."""
    out = []
    for i in items(card.get("supportedInterfaces")):
        if isinstance(i, dict):
            out.append((i.get("url"), i.get("protocolBinding"), i.get("protocolVersion")))
    if not out and isinstance(card.get("url"), str):
        out.append((card["url"], card.get("preferredTransport") or "JSONRPC", card.get("protocolVersion")))
        for i in items(card.get("additionalInterfaces")):
            if isinstance(i, dict) and i.get("url") != card["url"]:
                out.append((i.get("url"), i.get("transport"), card.get("protocolVersion")))
    return out


def schema(card):
    """(version, missing fields). version is "1.0", "0.x" or None when neither shape is complete."""

    def missing(req):
        m = [k for k in req if card.get(k) in (None, "", [])]
        if card.get("capabilities") is not None and not isinstance(card.get("capabilities"), dict):
            m.append("capabilities")
        for n, s in enumerate(items(card.get("skills"))):
            if (
                not isinstance(s, dict)
                or any(not s.get(k) and k != "tags" for k in SKILL_REQUIRED)
                or not isinstance(s.get("tags"), list)
            ):
                m.append(f"skills[{n}]")
        return m

    if "supportedInterfaces" in card:
        m = missing(V1_REQUIRED)
        for n, i in enumerate(items(card.get("supportedInterfaces"))):
            if not isinstance(i, dict) or not all(i.get(k) for k in ("url", "protocolBinding", "protocolVersion")):
                m.append(f"supportedInterfaces[{n}]")
        return ("1.0" if not m else None), m
    m = missing(V0_REQUIRED)
    return ("0.x" if not m else None), m


# ---------------------------------------------------------------- RFC 8785 (JSON Canonicalization Scheme)
def _doubles(v):
    """Integers from 2**53 up as the IEEE 754 doubles every JSON reader in JavaScript sees (RFC 8785 section 3.2.2.3);
    rfc8785 itself takes only integers within +-(2**53 - 1)."""
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, int):
        return float(v) if abs(v) >= 2**53 else v
    if isinstance(v, list):
        return [_doubles(x) for x in v]
    if isinstance(v, dict):
        return {k: _doubles(x) for k, x in v.items()}
    return v


def jcs(v):
    """Canonical JSON text (RFC 8785) by the rfc8785 package. ValueError for what has no canonical form
    (lone surrogates, NaN, infinities, non-JSON types)."""
    import rfc8785  # imported here, so the address rules (reach.py) need only the standard library

    try:
        return rfc8785.dumps(_doubles(v)).decode("utf-8")
    except (rfc8785.CanonicalizationError, OverflowError) as e:  # OverflowError: an integer beyond any double
        raise ValueError(str(e)) from None


S_, L_, M_, B_ = "str", "list", "map", "bool"
SCHEMA = {  # A2A v1.0 fields with their types: an empty value of the right type is a proto3 default
    "card": {
        "name": S_,
        "description": S_,
        "supportedInterfaces": (L_, "iface"),
        "provider": (M_, "provider"),
        "version": S_,
        "documentationUrl": S_,
        "capabilities": (M_, "caps"),
        "securitySchemes": M_,
        "securityRequirements": (L_, M_),
        "defaultInputModes": (L_, S_),
        "defaultOutputModes": (L_, S_),
        "skills": (L_, "skill"),
        "iconUrl": S_,
    },
    "iface": {"url": S_, "protocolBinding": S_, "tenant": S_, "protocolVersion": S_},
    "provider": {"url": S_, "organization": S_},
    "caps": {"streaming": B_, "pushNotifications": B_, "extensions": (L_, "ext"), "extendedAgentCard": B_},
    "ext": {"uri": S_, "description": S_, "required": B_},
    "skill": {
        "id": S_,
        "name": S_,
        "description": S_,
        "tags": (L_, S_),
        "examples": (L_, S_),
        "inputModes": (L_, S_),
        "outputModes": (L_, S_),
        "securityRequirements": (L_, M_),
    },
}
_PY = {S_: str, L_: list, M_: dict, B_: bool}
_EMPTY = {S_: "", L_: [], M_: {}}


def _strip_defaults(v, kind="card"):
    """Drop A2A fields that hold the empty value of their own type ("" for strings, [] for lists, {} for
    objects); booleans are always kept. Unknown fields (extensions, params) stay exactly as served. A known
    field of the wrong type raises ValueError: such a card is only checked as served."""
    if not isinstance(v, dict):
        raise ValueError("not an object")
    out = {}
    for k, x in v.items():
        spec = SCHEMA[kind].get(k)
        if spec is None:
            out[k] = x
            continue
        typ, sub = spec if isinstance(spec, tuple) else (spec, None)
        if not isinstance(x, _PY[typ]) or (typ != B_ and isinstance(x, bool)):
            raise ValueError(f"{k} is not a {typ}")
        if typ in _EMPTY and x == _EMPTY[typ]:
            continue
        if sub in _PY:  # a list of plain values: every element must have that type
            if not all(isinstance(i, _PY[sub]) and not isinstance(i, bool) for i in x):
                raise ValueError(f"{k} holds a value that is not a {sub}")
        elif sub:
            x = [_strip_defaults(i, sub) for i in x] if typ == L_ else _strip_defaults(x, sub)
        out[k] = x
    return out


def payloads(card):
    """Byte strings a signer may have signed: the card without `signatures`, as served and with defaults removed."""
    body = {k: v for k, v in card.items() if k != "signatures"}
    seen, out = set(), []
    try:
        stripped = [_strip_defaults(body)]
    except ValueError:  # an A2A field of the wrong type has no defaults-removed form: only the card as served
        stripped = []
    for b in stripped + [body]:
        p = jcs(b).encode()
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


# ---------------------------------------------------------------- JWS
def b64d(s):
    s = s.strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def b64e(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def headers(card):
    """Decoded protected headers of every signature (bad ones as None)."""
    out = []
    for s in items(card.get("signatures")):
        try:
            h = loads(b64d(s["protected"]))
            ok = isinstance(h, dict) and all(
                isinstance(h.get(k), (str, type(None))) for k in ("alg", "kid", "jku", "typ")
            )
            out.append(h if ok else None)
        except Exception:
            out.append(None)
    return out


def thumbprint(jwk):
    """RFC 7638 key thumbprint: a stable name for a public key, used to see key changes over time."""
    try:
        from joserfc.jwk import JWKRegistry as JWK

        return JWK.import_key(jwk).thumbprint()
    except Exception:
        return None


# alg -> (key type, curve, raw signature length in bytes or None)
ALGS = {
    "ES256": ("EC", "P-256", 64),
    "ES384": ("EC", "P-384", 96),
    "ES512": ("EC", "P-521", 132),
    "RS256": ("RSA", None, None),
    "RS384": ("RSA", None, None),
    "RS512": ("RSA", None, None),
    "PS256": ("RSA", None, None),
    "PS384": ("RSA", None, None),
    "PS512": ("RSA", None, None),
    "EdDSA": ("OKP", "Ed25519", 64),
    "Ed25519": ("OKP", "Ed25519", 64),
}


def key_fits(alg, jwk):
    """The JWK may be used to verify this alg: matching type and curve, usage and declared alg allow it."""
    want = ALGS.get(alg)
    if not want or jwk.get("kty") != want[0] or (want[1] and jwk.get("crv") != want[1]):
        return False
    ops = jwk.get("key_ops")
    if jwk.get("use") not in (None, "sig") or (
        ops is not None and not (isinstance(ops, list) and all(isinstance(o, str) for o in ops) and "verify" in ops)
    ):
        return False
    if jwk.get("alg") not in (None, alg):
        return False
    if want[0] == "RSA":
        try:
            return int.from_bytes(b64d(jwk["n"]), "big").bit_length() >= 2048
        except Exception:
            return False
    return True


def verify_one(alg, jwk, protected, payload, sig):
    """One compact JWS (protected header, payload, signature) checked with joserfc for exactly this alg."""
    try:
        token = f"{protected}.{b64e(payload)}.{sig}"
        from joserfc import jws
        from joserfc.jwk import JWKRegistry as JWK

        jws.deserialize_compact(token, JWK.import_key(jwk), algorithms=[alg])
        return True
    except Exception:
        return False


def same_site(a, b, registrable):
    """True when two valid DNS names share a registrable domain (eTLD+1)."""
    a, b = clean_host(a), clean_host(b)
    if not a or not b:
        return False
    ra, rb = registrable(a), registrable(b)
    return bool(ra) and "." in ra and ra == rb


def verify(card, card_host, jwks_by_url, registrable):
    """Check every signature. A signature counts only if its key comes from a `jku` JWKS on the card's own
    site (same registrable domain): a key the card supplies about itself, or one hosted elsewhere, proves
    nothing about who controls the card.

    Returns {"status": "verified"|"failed"|"unsigned"|"unverifiable", "keys": [thumbprints], "detail": str}.
    jwks_by_url maps a jku URL to its parsed JWKS, None (not found) or "unknown" (not reachable).
    """
    sigs = items(card.get("signatures"))
    if not sigs:
        return {"status": "unsigned", "keys": [], "detail": "no signatures"}
    try:
        pls = payloads(card)
    except (ValueError, TypeError):
        return {"status": "failed", "keys": [], "detail": "card cannot be canonicalized"}
    keys, reasons, unknown = [], [], False
    for s, h in zip(sigs, headers(card)):
        if not h or not isinstance(s, dict) or not s.get("signature"):
            reasons.append("malformed signature")
            continue
        jku, kid, alg = h.get("jku"), h.get("kid"), h.get("alg")
        if alg not in ALGS or "crit" in h or "b64" in h or "jwk" in h or "x5u" in h:
            reasons.append("unsupported signature header")
            continue
        u = urllib.parse.urlparse(jku or "")
        if u.scheme != "https" or not same_site(u.hostname, card_host, registrable):
            reasons.append("key not published on the card's own site")
            continue
        jwks = jwks_by_url.get(jku)
        if jwks == "unknown":
            unknown = True
            continue
        keys_in = (jwks or {}).get("keys") if isinstance(jwks, dict) else None
        all_keys = keys_in if isinstance(keys_in, list) else []
        same_kid = [k for k in all_keys if isinstance(k, dict) and kid is not None and k.get("kid") == kid]
        if len(same_kid) > 1:
            reasons.append(
                "ambiguous signing key"
            )  # two keys in the whole set share the kid: refuse rather than pick one
            continue
        cands = [k for k in same_kid if key_fits(alg, k)] if len(all_keys) <= 100 else []
        if not cands:
            reasons.append("signing key not found")
            continue
        if len(cands) > 1:
            reasons.append("ambiguous signing key")  # two keys share the kid: refuse rather than pick one
            continue
        k = cands[0]
        if any(verify_one(alg, k, s["protected"], p, s["signature"]) for p in pls):
            keys.append(thumbprint(k))
        else:
            reasons.append("signature does not match the card")
    if keys:
        return {"status": "verified", "keys": sorted(set(k for k in keys if k)), "detail": "verified"}
    if unknown:
        return {"status": "unverifiable", "keys": [], "detail": "key set not reachable"}
    return {"status": "failed", "keys": [], "detail": "; ".join(sorted(set(reasons))) or "not verified"}


def fingerprint(card):
    try:
        body = jcs(card)
    except (ValueError, TypeError):
        body = json.dumps(card, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode()).hexdigest()
