"""A2A Agent Card parsing, canonicalization (RFC 8785) and signature checks (A2A v1.0 section 8.4).

Reads both v1.0 cards (supportedInterfaces) and older 0.x cards (url + preferredTransport).
Nothing here touches the network: callers pass in what was fetched.
"""
import base64
import hashlib
import json
import math
import posixpath
import re
import urllib.parse

WELL_KNOWN = ("/.well-known/agent-card.json", "/.well-known/agent.json")  # v1.0, then the older name

V1_REQUIRED = ("name", "description", "supportedInterfaces", "version", "capabilities",
               "defaultInputModes", "defaultOutputModes", "skills")
V0_REQUIRED = ("name", "description", "url", "version", "capabilities",
               "defaultInputModes", "defaultOutputModes", "skills")
SKILL_REQUIRED = ("id", "name", "description", "tags")


def looks_like_card(doc):
    return isinstance(doc, dict) and isinstance(doc.get("name"), str) and (
        "supportedInterfaces" in doc or "url" in doc or "skills" in doc)


def agent_id(card_url):
    """Stable public id: the host for a card at a well-known path, else host + path (no .json)."""
    u = urllib.parse.urlparse(card_url)
    host = (u.hostname or "").lower()
    if u.port and u.port != 443:
        host += f":{u.port}"
    path = u.path or "/"
    if path in WELL_KNOWN:
        return host
    path = posixpath.normpath(urllib.parse.unquote(path)) if path != "/" else path  # like a browser: decode, resolve ./..
    path = re.sub(r"\.json$", "", path.strip("/"))
    path = re.sub(r"[^A-Za-z0-9._~/-]", "-", path)
    parts = [p for p in path.split("/") if p not in ("", ".", "..")]
    return "/".join([host] + parts)


def interfaces(card):
    """[(url, binding, protocol_version)] from a v1.0 card, or from the 0.x url/additionalInterfaces fields."""
    out = []
    for i in card.get("supportedInterfaces") or []:
        if isinstance(i, dict):
            out.append((i.get("url"), i.get("protocolBinding"), i.get("protocolVersion")))
    if not out and isinstance(card.get("url"), str):
        out.append((card["url"], card.get("preferredTransport") or "JSONRPC", card.get("protocolVersion")))
        for i in card.get("additionalInterfaces") or []:
            if isinstance(i, dict) and i.get("url") != card["url"]:
                out.append((i.get("url"), i.get("transport"), card.get("protocolVersion")))
    return out


def schema(card):
    """(version, missing fields). version is "1.0", "0.x" or None when neither shape is complete."""
    def missing(req):
        m = [k for k in req if card.get(k) in (None, "", [])]
        if card.get("capabilities") is not None and not isinstance(card.get("capabilities"), dict):
            m.append("capabilities")
        for n, s in enumerate(card.get("skills") or []):
            if not isinstance(s, dict) or any(not s.get(k) and k != "tags" for k in SKILL_REQUIRED) or not isinstance(s.get("tags"), list):
                m.append(f"skills[{n}]")
        return m
    if "supportedInterfaces" in card:
        m = missing(V1_REQUIRED)
        for n, i in enumerate(card.get("supportedInterfaces") or []):
            if not isinstance(i, dict) or not all(i.get(k) for k in ("url", "protocolBinding", "protocolVersion")):
                m.append(f"supportedInterfaces[{n}]")
        return ("1.0" if not m else None), m
    m = missing(V0_REQUIRED)
    return ("0.x" if not m else None), m


# ---------------------------------------------------------------- RFC 8785 (JSON Canonicalization Scheme)
def _num(x):
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, int):
        return str(x)
    if not math.isfinite(x):
        raise ValueError("non-finite number")
    if x == int(x) and abs(x) < 1e21:
        return str(int(x))
    # ECMAScript Number::toString: shortest round-trip digits, fixed notation for 1e-7 <= |x| < 1e21
    sign, r = ("-", repr(-x)) if x < 0 else ("", repr(x))
    m, _, e = r.partition("e")
    ip, _, fp = m.partition(".")
    digits = (ip + fp).lstrip("0") or "0"
    n = len(ip.lstrip("0")) + int(e or 0) if ip.strip("0") else int(e or 0) - (len(fp) - len(fp.lstrip("0")))
    digits = digits.rstrip("0") or "0"
    k = len(digits)
    if k <= n <= 21:
        return sign + digits + "0" * (n - k)
    if 0 < n <= 21:
        return sign + digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return sign + "0." + "0" * (-n) + digits
    ex = n - 1
    mant = digits[0] + ("." + digits[1:] if k > 1 else "")
    return f"{sign}{mant}e{'+' if ex > 0 else '-'}{abs(ex)}"


def _str(s):
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch in "\b\f\n\r\t":
            out.append({"\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}[ch])
        elif o < 0x20:
            out.append(f"\\u{o:04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def jcs(v):
    """Canonical JSON text (RFC 8785): keys sorted by UTF-16 code units, no whitespace, ECMAScript numbers."""
    if v is None:
        return "null"
    if isinstance(v, (bool, int, float)):
        return _num(v)
    if isinstance(v, str):
        return _str(v)
    if isinstance(v, list):
        return "[" + ",".join(jcs(x) for x in v) + "]"
    if isinstance(v, dict):
        keys = sorted(v, key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(_str(k) + ":" + jcs(v[k]) for k in keys) + "}"
    raise TypeError(type(v))


def _strip_defaults(v):
    """Drop empty arrays, empty objects and empty strings (proto3 defaults); keep explicit false and 0."""
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            x = _strip_defaults(x)
            if x in ([], {}, ""):
                continue
            out[k] = x
        return out
    if isinstance(v, list):
        return [_strip_defaults(x) for x in v]
    return v


def payloads(card):
    """Byte strings a signer may have signed: the card without `signatures`, as served and with defaults removed."""
    body = {k: v for k, v in card.items() if k != "signatures"}
    seen, out = set(), []
    for b in (_strip_defaults(body), body):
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
    for s in card.get("signatures") or []:
        try:
            h = json.loads(b64d(s["protected"]))
            out.append(h if isinstance(h, dict) else None)
        except Exception:
            out.append(None)
    return out


def jwk_key(jwk):
    """A `cryptography` public key from a JWK (EC P-256/P-384/P-521, RSA, OKP Ed25519)."""
    from cryptography.hazmat.primitives.asymmetric import ec, rsa, ed25519
    kty = jwk.get("kty")
    if kty == "EC":
        curve = {"P-256": ec.SECP256R1(), "P-384": ec.SECP384R1(), "P-521": ec.SECP521R1()}[jwk["crv"]]
        x, y = (int.from_bytes(b64d(jwk[k]), "big") for k in ("x", "y"))
        return ec.EllipticCurvePublicNumbers(x, y, curve).public_key()
    if kty == "RSA":
        n, e = (int.from_bytes(b64d(jwk[k]), "big") for k in ("n", "e"))
        return rsa.RSAPublicNumbers(e, n).public_key()
    if kty == "OKP" and jwk.get("crv") == "Ed25519":
        return ed25519.Ed25519PublicKey.from_public_bytes(b64d(jwk["x"]))
    raise ValueError("unsupported key type")


def thumbprint(jwk):
    """RFC 7638 key thumbprint: a stable name for a public key, used to see key changes over time."""
    req = {"EC": ("crv", "kty", "x", "y"), "RSA": ("e", "kty", "n"), "OKP": ("crv", "kty", "x")}.get(jwk.get("kty"))
    if not req or any(k not in jwk for k in req):
        return None
    return b64e(hashlib.sha256(jcs({k: jwk[k] for k in req}).encode()).digest())


def verify_one(alg, key, signing_input, sig):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding, ed25519, rsa
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    h = {"256": hashes.SHA256(), "384": hashes.SHA384(), "512": hashes.SHA512()}
    try:
        if alg in ("ES256", "ES384", "ES512") and isinstance(key, ec.EllipticCurvePublicKey):
            n = len(sig) // 2
            der = encode_dss_signature(int.from_bytes(sig[:n], "big"), int.from_bytes(sig[n:], "big"))
            key.verify(der, signing_input, ec.ECDSA(h[alg[2:]]))
        elif alg in ("RS256", "RS384", "RS512") and isinstance(key, rsa.RSAPublicKey):
            key.verify(sig, signing_input, padding.PKCS1v15(), h[alg[2:]])
        elif alg in ("PS256", "PS384", "PS512") and isinstance(key, rsa.RSAPublicKey):
            key.verify(sig, signing_input, padding.PSS(padding.MGF1(h[alg[2:]]), h[alg[2:]].digest_size), h[alg[2:]])
        elif alg in ("EdDSA", "Ed25519") and isinstance(key, ed25519.Ed25519PublicKey):
            key.verify(sig, signing_input)
        else:
            return False
        return True
    except Exception:
        return False


def same_site(a, b, registrable):
    """True when two hosts share a registrable domain (eTLD+1)."""
    return bool(a and b) and registrable(a) == registrable(b)


def verify(card, card_host, jwks_by_url, registrable):
    """Check every signature. A signature counts only if its key comes from a `jku` JWKS on the card's own
    site (same registrable domain): a key the card supplies about itself, or one hosted elsewhere, proves
    nothing about who controls the card.

    Returns {"status": "verified"|"failed"|"unsigned"|"unverifiable", "keys": [thumbprints], "detail": str}.
    jwks_by_url maps a jku URL to its parsed JWKS, None (not found) or "unknown" (not reachable).
    """
    sigs = card.get("signatures") or []
    if not sigs:
        return {"status": "unsigned", "keys": [], "detail": "no signatures"}
    pls = payloads(card)
    keys, reasons, unknown = [], [], False
    for s, h in zip(sigs, headers(card)):
        if not h or not isinstance(s, dict) or not s.get("signature"):
            reasons.append("malformed signature")
            continue
        jku, kid, alg = h.get("jku"), h.get("kid"), h.get("alg")
        u = urllib.parse.urlparse(jku or "")
        if u.scheme != "https" or not same_site(u.hostname, card_host, registrable):
            reasons.append("key not published on the card's own site")
            continue
        jwks = jwks_by_url.get(jku)
        if jwks == "unknown":
            unknown = True
            continue
        cands = [k for k in ((jwks or {}).get("keys") or []) if isinstance(k, dict) and (kid is None or k.get("kid") == kid)]
        if not cands:
            reasons.append("signing key not found")
            continue
        try:
            sig = b64d(s["signature"])
        except Exception:
            reasons.append("malformed signature")
            continue
        ok = False
        for k in cands:
            try:
                key = jwk_key(k)
            except Exception:
                continue
            for p in pls:
                if verify_one(alg, key, (s["protected"] + "." + b64e(p)).encode(), sig):
                    ok = True
                    keys.append(thumbprint(k))
                    break
            if ok:
                break
        if not ok:
            reasons.append("signature does not match the card")
    if keys:
        return {"status": "verified", "keys": sorted(set(k for k in keys if k)), "detail": "verified"}
    if unknown:
        return {"status": "unverifiable", "keys": [], "detail": "key set not reachable"}
    return {"status": "failed", "keys": [], "detail": "; ".join(sorted(set(reasons))) or "not verified"}


def fingerprint(card):
    return hashlib.sha256(jcs(card).encode()).hexdigest()
